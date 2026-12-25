"""Resolve an AI provider using the owning user's saved preferences and vault."""

from __future__ import annotations

import os
from typing import Optional

from .base import AIProvider
from .factory import get_ai_provider
from .builtin_provider import BuiltinProvider
from .ollama_provider import OllamaProvider
from .groq_provider import GroqProvider
from .openai_provider import OpenAIProvider
from .gemini_provider import GeminiProvider
from .anthropic_provider import AnthropicProvider
from .openrouter_provider import OpenRouterProvider
from .cloudflare_provider import CloudflareProvider
from .huggingface_provider import HuggingFaceProvider

from ..security.stores import PreferencesStore
from ..security.vault import VaultService


class ProviderConfigurationError(ValueError):
    """Raised when a user's selected inference provider is not configured."""


CLOUD_INFERENCE_PROVIDERS = {
    "openai",
    "groq",
    "gemini",
    "anthropic",
    "openrouter",
    "cloudflare",
    "huggingface",
}

ALL_INFERENCE_PROVIDERS = CLOUD_INFERENCE_PROVIDERS | {"ollama", "builtin-expert"}


def _instantiate_cloud_provider(
    provider_id: str,
    api_key: str,
    model: Optional[str] = None,
    account_id: Optional[str] = None,
) -> AIProvider:
    kwargs = {"api_key": api_key}
    if model:
        kwargs["model"] = model

    if provider_id == "groq":
        return GroqProvider(**kwargs)
    if provider_id == "openai":
        return OpenAIProvider(**kwargs)
    if provider_id == "gemini":
        return GeminiProvider(**kwargs)
    if provider_id == "anthropic":
        return AnthropicProvider(**kwargs)
    if provider_id == "openrouter":
        return OpenRouterProvider(**kwargs)
    if provider_id == "huggingface":
        return HuggingFaceProvider(**kwargs)
    if provider_id == "cloudflare":
        if not account_id:
            raise ProviderConfigurationError(
                "Cloudflare Workers AI requires an Account ID in the saved credential."
            )
        return CloudflareProvider(api_key=api_key, account_id=account_id, **({"model": model} if model else {}))

    raise ProviderConfigurationError(
        f"Provider '{provider_id}' is not supported for inference."
    )


def resolve_provider(
    provider_id: str,
    model: Optional[str] = None,
    user_id: Optional[str] = None,
    allow_env_fallback: bool = True,
    num_ctx: Optional[int] = None,
) -> AIProvider:
    """
    Resolves a specific (provider_id, model) for a user's vault or local Ollama.
    Never silently substitutes a different provider.
    """
    pid = (provider_id or "").strip().lower()
    clean_model = model.strip() if model and model.strip() and model.strip() != "default" else None

    if pid == "builtin-expert":
        return BuiltinProvider()

    if pid == "ollama":
        return OllamaProvider(model=clean_model or "qwen3:4b", num_ctx=num_ctx)

    if pid not in CLOUD_INFERENCE_PROVIDERS:
        raise ProviderConfigurationError(
            f"Provider '{pid}' is not currently supported for inference."
        )

    if user_id:
        credentials = [
            item
            for item in VaultService.list_credentials(user_id)
            if item.provider == pid
        ]
        if not credentials:
            raise ProviderConfigurationError(
                f"No saved {pid} API credential was found. "
                "Add and test a credential in Account Settings."
            )
        selected = credentials[0]
        try:
            stored_provider, api_key, account_id = (
                VaultService.decrypt_credential_details(user_id, selected.id)
            )
        except Exception as exc:
            raise ProviderConfigurationError(
                f"Could not securely retrieve the saved {pid} credential."
            ) from exc

        if stored_provider != pid or not api_key:
            raise ProviderConfigurationError(
                f"The saved {pid} credential is invalid."
            )
        inst = _instantiate_cloud_provider(pid, api_key, clean_model, account_id)
        try:
            setattr(inst, "_user_id", user_id)
        except Exception:
            pass
        return inst

    if not allow_env_fallback:
        raise ProviderConfigurationError(
            f"Authentication required to access saved {pid} credentials."
        )

    env_map = {
        "openai": os.getenv("OPENAI_API_KEY", ""),
        "groq": os.getenv("GROQ_API_KEY", ""),
        "gemini": os.getenv("GEMINI_API_KEY", ""),
        "anthropic": os.getenv("ANTHROPIC_API_KEY", ""),
        "openrouter": os.getenv("OPENROUTER_API_KEY", ""),
        "huggingface": os.getenv("HUGGINGFACE_API_KEY", ""),
        "cloudflare": os.getenv("CLOUDFLARE_API_TOKEN", ""),
    }
    api_key = env_map.get(pid, "").strip()
    if not api_key:
        raise ProviderConfigurationError(
            f"No {pid} API key configured in environment or user vault."
        )
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip() if pid == "cloudflare" else None
    return _instantiate_cloud_provider(pid, api_key, clean_model, account_id)


def get_user_ai_provider(user_id: Optional[str]) -> AIProvider:
    """
    Create an isolated provider for one user.

    Anonymous projects retain the existing environment-based provider behavior.
    Decrypted credentials are passed directly to the provider and never stored
    in environment variables or shared global state.

    If the user's preferred provider is the builtin-expert fallback but the user
    has vault-configured credentials, those credentials are used instead to
    prevent silent fallback to BuiltinProvider.
    """
    if not user_id:
        return get_ai_provider()

    preferences = PreferencesStore.get_for_user(user_id)
    provider_id = preferences.default_ai_provider.strip().lower()
    requested_model = preferences.default_model.strip()

    # If the user has explicitly selected local Ollama, honor it without falling through to cloud vault keys
    if provider_id == "ollama":
        return resolve_provider(
            provider_id="ollama",
            model=requested_model,
            user_id=user_id,
            allow_env_fallback=False,
        )

    # If the user has explicitly set a non-builtin provider in preferences, use it
    if provider_id and provider_id != "builtin-expert" and provider_id in CLOUD_INFERENCE_PROVIDERS:
        return resolve_provider(
            provider_id=provider_id,
            model=requested_model,
            user_id=user_id,
            allow_env_fallback=False,
        )

    # Preferred provider is builtin-expert or unknown; check if the user has
    # any vault-configured credentials and use the first one found.
    credentials = VaultService.list_credentials(user_id)
    if credentials:
        # Use the most recently added credential
        selected = credentials[0]
        try:
            stored_provider, api_key, account_id = VaultService.decrypt_credential_details(user_id, selected.id)
        except Exception as exc:
            raise ProviderConfigurationError(
                f"Could not securely retrieve the saved credential for provider '{selected.provider}'."
            ) from exc

        if stored_provider in CLOUD_INFERENCE_PROVIDERS:
            return resolve_provider(
                provider_id=stored_provider,
                model=requested_model or "default",
                user_id=user_id,
                allow_env_fallback=False,
            )

    # Fall back to the original behaviour: resolve from preferences or env vars
    return resolve_provider(
        provider_id=provider_id,
        model=requested_model,
        user_id=user_id,
        allow_env_fallback=False,
    )
