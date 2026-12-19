import asyncio
import os
from typing import Any, Dict, Optional

import httpx

from .ollama_provider import extract_json_object
from .structured_base import StructuredJSONProvider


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

                if response.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    await asyncio.sleep(0.75 * (attempt + 1))
                    continue
                break

            if response is None:
                raise RuntimeError(f"Gemini request failed: {last_exc}")

            if response.status_code != 200:
                raise RuntimeError(
                    f"Gemini API error ({response.status_code}): {response.text[:1000]}"
                )

            result = response.json()
            usage = result.get("usageMetadata")
            if isinstance(usage, dict):
                self.last_usage = {
                    "prompt_tokens": int(usage.get("promptTokenCount") or 0),
                    "completion_tokens": int(usage.get("candidatesTokenCount") or 0),
                    "total_tokens": int(usage.get("totalTokenCount") or 0),
                }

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
