import os
from typing import Optional

from .openai_compatible import OpenAICompatibleProvider


class OpenAIProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ):
        key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        url = (
            base_url
            or os.getenv("OPENAI_BASE_URL")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        selected_model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        super().__init__(
            api_key=key,
            model=selected_model,
            endpoint=f"{url}/chat/completions",
            provider_name="OpenAI",
        )
