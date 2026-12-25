import asyncio
import os
from typing import Any, Dict, List, Optional

import httpx

from .ollama_provider import extract_json_object
from .structured_base import StructuredJSONProvider
from ..ai.rate_limits import ProviderRateLimitManager, classify_provider_error
from ..ai.token_budget import ContextBudgetManager


class GeminiProvider(StructuredJSONProvider):
    """Google Gemini API provider using generateContent."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 90.0,
        max_retries: int = 2,
    ):
        self.api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")
        self.model = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.provider_name = "Gemini"
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.last_usage: Optional[Dict[str, int]] = None

    @property
    def name(self) -> str:
        return f"Gemini ({self.model})"

    @property
    def provider_id(self) -> str:
        return "gemini"

    @property
    def model_id(self) -> str:
        return self.model

    async def _chat_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if not self.api_key:
            raise ValueError("Gemini API key is not configured.")

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }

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
                        secrets=[self.api_key],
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
                raise RuntimeError(f"Gemini request failed: {last_exc}")

            if response.status_code != 200:
                classified = classify_provider_error(
                    provider_id=self.provider_id,
                    status_code=response.status_code,
                    body_text=response.text[:1000],
                    headers=dict(getattr(response, "headers", None) or {}),
                    secrets=[self.api_key],
                )
                ProviderRateLimitManager.record_error(
                    self.provider_id, self.model, classified, user_id=getattr(self, "_user_id", None)
                )
                raise RuntimeError(
                    f"Gemini API error ({response.status_code}): {classified.sanitized_message}"
                )

            result = response.json()
            usage = result.get("usageMetadata")
            if isinstance(usage, dict):
                self.last_usage = {
                    "prompt_tokens": int(usage.get("promptTokenCount") or 0),
                    "completion_tokens": int(usage.get("candidatesTokenCount") or 0),
                    "total_tokens": int(usage.get("totalTokenCount") or 0),
                }
                ContextBudgetManager.record_usage(
                    request_id="gemini",
                    project_id=None,
                    provider_id=self.provider_id,
                    model_id=self.model,
                    input_tokens=self.last_usage["prompt_tokens"],
                    output_tokens=self.last_usage["completion_tokens"],
                    source="actual",
                )

            candidates = result.get("candidates") or []
            parts = candidates[0]["content"]["parts"]
            content = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
            if not content.strip():
                raise ValueError("Gemini returned empty content.")

            return extract_json_object(content)

        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise RuntimeError(f"Gemini request failed: {exc}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Gemini returned invalid JSON or response data: {exc}") from exc

    async def list_models(
        self,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> List[str]:
        """Lists Gemini models supporting generateContent for the configured API key."""
        if not self.api_key:
            raise ValueError("Gemini API key is not configured.")

        client_kwargs: dict = {"timeout": 15.0}
        if transport is not None:
            client_kwargs["transport"] = transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": self.api_key},
            )
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini model discovery error ({resp.status_code}): {resp.text[:500]}")

        data = resp.json()
        raw_items = data.get("models") if isinstance(data, dict) else []
        models: List[str] = []
        for item in raw_items or []:
            if not isinstance(item, dict):
                continue
            methods = item.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            name = item.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            clean = name.strip()
            if clean.startswith("models/"):
                clean = clean[len("models/"):]
            if clean:
                models.append(clean)
        return sorted(set(models))
