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


class ProviderConfigurationError(ValueError):
    """Raised when an AI provider is misconfigured or missing required credentials."""


_CLOUD_PROVIDER_FACTORIES = {
    "groq": (GroqProvider, ("GROQ_API_KEY",)),
    "openai": (OpenAIProvider, ("OPENAI_API_KEY",)),
    "gemini": (GeminiProvider, ("GEMINI_API_KEY",)),
    "anthropic": (AnthropicProvider, ("ANTHROPIC_API_KEY",)),
    "openrouter": (OpenRouterProvider, ("OPENROUTER_API_KEY",)),
    "huggingface": (HuggingFaceProvider, ("HUGGINGFACE_API_KEY",)),
    "cloudflare": (CloudflareProvider, ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID")),
}


def get_ai_provider() -> AIProvider:
    """
    Resolves the appropriate AI provider based on configuration or environment.
    Defaults to BuiltinProvider when ROGERS_AI_PROVIDER is unset or 'builtin-expert'.
    Raises ValueError if a cloud provider is explicitly named with missing credentials
    or if ROGERS_AI_PROVIDER is unknown.
    """
    provider_pref = os.getenv("ROGERS_AI_PROVIDER", "").lower().strip()

    if provider_pref in ("", "builtin-expert"):
        if not provider_pref:
            if os.getenv("GROQ_API_KEY"):
                return GroqProvider()
            if os.getenv("OPENAI_API_KEY"):
                return OpenAIProvider()
        return BuiltinProvider()

    if provider_pref == "ollama":
        return OllamaProvider()

    if provider_pref in _CLOUD_PROVIDER_FACTORIES:
        factory_cls, required_vars = _CLOUD_PROVIDER_FACTORIES[provider_pref]
        missing = [var for var in required_vars if not os.getenv(var, "").strip()]
        if missing:
            raise ProviderConfigurationError(
                f"AI provider '{provider_pref}' is configured, but missing required "
                f"environment variable(s): {', '.join(missing)}."
            )
        return factory_cls()

    supported = ", ".join(["builtin-expert", "ollama", *sorted(_CLOUD_PROVIDER_FACTORIES.keys())])
    raise ProviderConfigurationError(
        f"Unknown ROGERS_AI_PROVIDER '{provider_pref}'. Supported values: {supported}."
    )
