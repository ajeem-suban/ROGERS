import os
from typing import List, Optional

import httpx

from .openai_compatible import OpenAICompatibleProvider

_NON_CHAT_SUBSTRINGS = ("whisper", "orpheus", "prompt-guard", "tts")


class GroqProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ):
        key = api_key if api_key is not None else os.getenv("GROQ_API_KEY", "")

        super().__init__(
            api_key=key,
            model=model or os.getenv("ROGERS_GROQ_MODEL", "openai/gpt-oss-120b"),
            endpoint="https://api.groq.com/openai/v1/chat/completions",
            provider_name="Groq",
        )

    async def list_models(
        self,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        include_non_chat: bool = False,
    ) -> List[str]:
        """Lists models accessible to the configured Groq account."""
        if not self.api_key:
            raise ValueError("Groq API key is not configured.")

        client_kwargs: dict = {"timeout": 15.0}
        if transport is not None:
            client_kwargs["transport"] = transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.get(
                "https://api.groq.com/openai/v1/models",
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
        if resp.status_code != 200:
            raise RuntimeError(f"Groq model discovery error ({resp.status_code}): {resp.text[:500]}")

        data = resp.json()
        raw_items = data.get("data") if isinstance(data, dict) else []
        models: List[str] = []
        for item in raw_items or []:
            if not isinstance(item, dict):
                continue
            mid = item.get("id")
            if not isinstance(mid, str) or not mid.strip():
                continue
            clean = mid.strip()
            if not include_non_chat and any(tok in clean.lower() for tok in _NON_CHAT_SUBSTRINGS):
                continue
            models.append(clean)
        return sorted(set(models))
