import os
from typing import Optional

from .openai_compatible import OpenAICompatibleProvider


class HuggingFaceProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ):
        key = api_key if api_key is not None else os.getenv("HUGGINGFACE_API_KEY", "")
        selected_model = model or os.getenv("HUGGINGFACE_MODEL", "Qwen/Qwen2.5-Coder-32B-Instruct")
        super().__init__(
            api_key=key,
            model=selected_model,
            endpoint="https://router.huggingface.co/v1/chat/completions",
            provider_name="HuggingFace",
            supports_response_format=False,
            canonical_provider_id="huggingface",
        )
