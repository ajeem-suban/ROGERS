import asyncio
import os
import re
from typing import Any, Dict, Optional

import httpx

from .ollama_provider import extract_json_object
from .structured_base import StructuredJSONProvider
from ..ai.rate_limits import ProviderRateLimitManager, classify_provider_error
from ..ai.token_budget import ContextBudgetManager


class CloudflareProvider(StructuredJSONProvider):
    """Cloudflare Workers AI REST API provider."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        account_id: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 90.0,
        max_retries: int = 2,
        max_tokens: int = 2048,
        max_json_retries: int = 1,
    ):
        self.api_key = api_key if api_key is not None else os.getenv("CLOUDFLARE_API_TOKEN", "")
        self.account_id = account_id if account_id is not None else os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        self.model = model or os.getenv("CLOUDFLARE_MODEL", "@cf/meta/llama-3.1-8b-instruct")
        self.provider_name = "Cloudflare"
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.max_tokens = max(256, int(max_tokens))
        self.max_json_retries = max(0, int(max_json_retries))
        self.last_usage: Optional[Dict[str, int]] = None

    @property
    def name(self) -> str:
        return f"Cloudflare ({self.model})"

    @property
    def provider_id(self) -> str:
        return "cloudflare"

    @property
    def model_id(self) -> str:
        return self.model

    def _redact(self, text: str) -> str:
        cleaned = str(text or "")
        if self.api_key and len(self.api_key) >= 4:
            cleaned = cleaned.replace(self.api_key, "[REDACTED]")
        if self.account_id and len(self.account_id) >= 4:
            cleaned = cleaned.replace(self.account_id, "[REDACTED]")
        cleaned = re.sub(
            r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._\-+/=]+",
            r"\1[REDACTED]",
            cleaned,
        )
        return cleaned

    def _extract_result_json(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("success") is False:
            errors = data.get("errors") or []
            raise ValueError(f"Cloudflare API reported failure: {self._redact(str(errors))[:400]}")

        res = data.get("result")
        if not isinstance(res, dict):
            raise ValueError("Cloudflare returned a missing or invalid result object.")

        usage = res.get("usage")
        if isinstance(usage, dict):
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
            self.last_usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": int(usage.get("total_tokens") or (prompt_tokens + completion_tokens)),
            }

        raw_response = res.get("response")
        if isinstance(raw_response, dict):
            if not raw_response:
                raise ValueError("Cloudflare returned an empty JSON response object.")
            return raw_response

        content: Any = raw_response
        if (content is None or (isinstance(content, str) and not content.strip())) and (
            isinstance(res.get("choices"), list) and res["choices"]
        ):
            first_choice = res["choices"][0]
            if isinstance(first_choice, dict):
                msg = first_choice.get("message")
                if isinstance(msg, dict):
                    content = msg.get("content")

        if isinstance(content, dict):
            if not content:
                raise ValueError("Cloudflare returned an empty JSON message object.")
            return content

        if not isinstance(content, str) or not content.strip():
            raise ValueError("Cloudflare returned empty or unsupported response content.")

        return extract_json_object(content)

    async def _chat_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if not self.api_key:
            raise ValueError("Cloudflare API token is not configured.")
        if not self.account_id:
            raise ValueError("Cloudflare Account ID is not configured.")

        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": self.max_tokens,
        }

        last_json_err: Optional[Exception] = None

        for json_attempt in range(self.max_json_retries + 1):
            response: Optional[httpx.Response] = None
            last_exc: Optional[Exception] = None

            try:
                for attempt in range(self.max_retries + 1):
                    try:
                        async with httpx.AsyncClient(timeout=self.timeout) as client:
                            response = await client.post(url, headers=headers, json=payload)
                    except (httpx.TimeoutException, httpx.RequestError) as exc:
                        last_exc = exc
                        if attempt < self.max_retries:
                            await asyncio.sleep(0.5 * (attempt + 1))
                            continue
                        raise

                    resp_headers = dict(getattr(response, "headers", None) or {})
                    scope_uid = getattr(self, "_user_id", None)
                    ProviderRateLimitManager.update_from_headers(
                        self.provider_id,
                        self.model,
                        resp_headers,
                        user_id=scope_uid,
                        mark_success=(response.status_code == 200),
                    )
                    if response.status_code in (429, 500, 502, 503, 504):
                        classified = classify_provider_error(
                            provider_id=self.provider_id,
                            status_code=response.status_code,
                            body_text=response.text[:1000],
                            headers=resp_headers,
                            secrets=[self.api_key, self.account_id],
                        )
                        ProviderRateLimitManager.record_error(
                            self.provider_id, self.model, classified, user_id=scope_uid
                        )
                        if response.status_code == 429 and (
                            not classified.retryable or classified.should_reduce_context
                        ):
                            break
                        if attempt < self.max_retries:
                            delay = (
                                min(classified.retry_after_seconds, 5.0)
                                if classified.retry_after_seconds is not None
                                else 0.75 * (attempt + 1)
                            )
                            await asyncio.sleep(max(0.1, delay))
                            continue
                    break

                if response is None:
                    raise RuntimeError(f"Cloudflare request failed: {self._redact(str(last_exc))}")

                if response.status_code != 200:
                    classified = classify_provider_error(
                        provider_id=self.provider_id,
                        status_code=response.status_code,
                        body_text=response.text[:1000],
                        headers=dict(getattr(response, "headers", None) or {}),
                        secrets=[self.api_key, self.account_id],
                    )
                    ProviderRateLimitManager.record_error(
                        self.provider_id, self.model, classified, user_id=getattr(self, "_user_id", None)
                    )
                    raise RuntimeError(
                        f"Cloudflare API error ({response.status_code}): {classified.sanitized_message}"
                    )

                try:
                    data = response.json()
                except ValueError as exc:
                    raise ValueError(f"Invalid HTTP JSON body from Cloudflare: {exc}") from exc

                if not isinstance(data, dict):
                    raise ValueError("Cloudflare returned a non-object HTTP JSON payload.")

                return self._extract_result_json(data)

            except (httpx.TimeoutException, httpx.RequestError) as exc:
                raise RuntimeError(f"Cloudflare request failed: {self._redact(str(exc))}") from exc
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                last_json_err = exc
                # Retry bounded times only on malformed/incomplete model JSON output
                if json_attempt < self.max_json_retries and "API reported failure" not in str(exc):
                    payload["messages"] = [
                        {
                            "role": "system",
                            "content": system_prompt
                            + "\n\nCRITICAL: Return ONLY a single complete, strictly valid JSON object with no commentary or markdown.",
                        },
                        {"role": "user", "content": user_prompt},
                    ]
                    continue
                raise RuntimeError(
                    f"Cloudflare returned invalid JSON or response data: {self._redact(str(exc))}"
                ) from exc

        raise RuntimeError(
            f"Cloudflare returned invalid JSON or response data: {self._redact(str(last_json_err))}"
        )
