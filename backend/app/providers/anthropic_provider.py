import asyncio
import os
from typing import Any, Dict, Optional

import httpx

from .ollama_provider import extract_json_object
from .structured_base import StructuredJSONProvider


class AnthropicProvider(StructuredJSONProvider):
    """Anthropic Messages API provider."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 90.0,
        max_retries: int = 2,
    ):
        self.api_key = api_key if api_key is not None else os.getenv("ANTHROPIC_API_KEY", "")
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
        self.provider_name = "Anthropic"
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.last_usage: Optional[Dict[str, int]] = None

    @property
    def name(self) -> str:
        return f"Anthropic ({self.model})"

    @property
    def provider_id(self) -> str:
        return "anthropic"

    @property
    def model_id(self) -> str:
        return self.model

    async def _chat_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if not self.api_key:
            raise ValueError("Anthropic API key is not configured.")

        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 4096,
            "temperature": 0.1,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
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

                if response.status_code in (429, 500, 502, 503, 504, 529) and attempt < self.max_retries:
                    await asyncio.sleep(0.75 * (attempt + 1))
                    continue
                break

            if response is None:
                raise RuntimeError(f"Anthropic request failed: {last_exc}")

            if response.status_code != 200:
                raise RuntimeError(
                    f"Anthropic API error ({response.status_code}): {response.text[:1000]}"
                )

            result = response.json()
            usage = result.get("usage")
            if isinstance(usage, dict):
                inp = int(usage.get("input_tokens") or 0)
                out = int(usage.get("output_tokens") or 0)
                self.last_usage = {
                    "prompt_tokens": inp,
                    "completion_tokens": out,
                    "total_tokens": inp + out,
                }

            blocks = result.get("content") or []
            text_parts = [
                b.get("text", "")
                for b in blocks
                if isinstance(b, dict) and b.get("type") == "text"
            ]
            content = "".join(text_parts)
            if not content.strip():
                raise ValueError("Anthropic returned empty content.")

            return extract_json_object(content)

        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise RuntimeError(f"Anthropic request failed: {exc}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Anthropic returned invalid JSON or response data: {exc}") from exc
