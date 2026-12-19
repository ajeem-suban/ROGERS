import asyncio
import os
from typing import Any, Dict, Optional

import httpx

from .ollama_provider import extract_json_object
from .structured_base import StructuredJSONProvider


class CloudflareProvider(StructuredJSONProvider):
    """Cloudflare Workers AI REST API provider."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        account_id: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 90.0,
        max_retries: int = 2,
    ):
        self.api_key = api_key if api_key is not None else os.getenv("CLOUDFLARE_API_TOKEN", "")
        self.account_id = account_id if account_id is not None else os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        self.model = model or os.getenv("CLOUDFLARE_MODEL", "@cf/meta/llama-3.1-8b-instruct")
        self.provider_name = "Cloudflare"
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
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

                if response.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    await asyncio.sleep(0.75 * (attempt + 1))
                    continue
                break

            if response is None:
                raise RuntimeError(f"Cloudflare request failed: {last_exc}")

            if response.status_code != 200:
                raise RuntimeError(
                    f"Cloudflare API error ({response.status_code}): {response.text[:1000]}"
                )

            data = response.json()
            res = data.get("result") or {}
            content = res.get("response")
            if not content and isinstance(res.get("choices"), list) and res["choices"]:
                content = res["choices"][0].get("message", {}).get("content")

            if not isinstance(content, str) or not content.strip():
                raise ValueError("Cloudflare returned empty content.")

            return extract_json_object(content)

        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise RuntimeError(f"Cloudflare request failed: {exc}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Cloudflare returned invalid JSON or response data: {exc}") from exc
