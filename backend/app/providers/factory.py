import os
from .base import AIProvider
from .builtin_provider import BuiltinProvider
from .groq_provider import GroqProvider
from .openai_provider import OpenAIProvider
from .ollama_provider import OllamaProvider
from .gemini_provider import GeminiProvider
from .anthropic_provider import AnthropicProvider
from .openrouter_provider import OpenRouterProvider
from .cloudflare_provider import CloudflareProvider
from .huggingface_provider import HuggingFaceProvider


def get_ai_provider() -> AIProvider:
    """
    Resolves the appropriate AI provider based on configuration or environment.
    Defaults to the explicit BuiltinProvider for zero-cost, instant demonstration/fallback.
    """
    provider_pref = os.getenv("ROGERS_AI_PROVIDER", "").lower().strip()

    if provider_pref == "groq" or (not provider_pref and os.getenv("GROQ_API_KEY")):
        if os.getenv("GROQ_API_KEY"):
            return GroqProvider()

    if provider_pref == "openai" or (not provider_pref and os.getenv("OPENAI_API_KEY")):
        if os.getenv("OPENAI_API_KEY"):
            return OpenAIProvider()

    if provider_pref == "gemini" and os.getenv("GEMINI_API_KEY"):
        return GeminiProvider()

    if provider_pref == "anthropic" and os.getenv("ANTHROPIC_API_KEY"):
        return AnthropicProvider()

    if provider_pref == "openrouter" and os.getenv("OPENROUTER_API_KEY"):
        return OpenRouterProvider()

    if provider_pref == "huggingface" and os.getenv("HUGGINGFACE_API_KEY"):
        return HuggingFaceProvider()

    if provider_pref == "cloudflare" and os.getenv("CLOUDFLARE_API_TOKEN") and os.getenv("CLOUDFLARE_ACCOUNT_ID"):
        return CloudflareProvider()

    if provider_pref == "ollama":
        return OllamaProvider()

    # Default to built-in expert provider
    return BuiltinProvider()
