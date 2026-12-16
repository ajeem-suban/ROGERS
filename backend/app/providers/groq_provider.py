import os
from typing import Optional

from .openai_compatible import OpenAICompatibleProvider


class GroqProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "llama-3.3-70b-versatile",
    ):
        key = api_key if api_key is not None else os.getenv("GROQ_API_KEY", "")

        super().__init__(
            api_key=key,
            model=model,
            endpoint="https://api.groq.com/openai/v1/chat/completions",
            provider_name="Groq",
        )
