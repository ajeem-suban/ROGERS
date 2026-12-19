import os
from typing import Optional

from .openai_compatible import OpenAICompatibleProvider


class OpenRouterProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ):
        key = api_key if api_key is not None else os.getenv("OPENROUTER_API_KEY", "")
        selected_model = model or os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
        super().__init__(
            api_key=key,
            model=selected_model,
            endpoint="https://openrouter.ai/api/v1/chat/completions",
            provider_name="OpenRouter",
            extra_headers={
                "HTTP-Referer": "https://rogers.local",
                "X-Title": "ROGERS Multi-AI Orchestrator",
            },
            canonical_provider_id="openrouter",
        )
