"""Resolve an AI provider using the owning user's saved preferences and vault."""

from __future__ import annotations

from typing import Optional

from .base import AIProvider
from .factory import get_ai_provider
from .builtin_provider import BuiltinProvider
from .ollama_provider import OllamaProvider
from .groq_provider import GroqProvider
from .openai_provider import OpenAIProvider

from ..security.stores import PreferencesStore
from ..security.vault import VaultService


class ProviderConfigurationError(ValueError):
    """Raised when a user's selected inference provider is not configured."""


def get_user_ai_provider(user_id: Optional[str]) -> AIProvider:
    """
    Create an isolated provider for one user.

    Anonymous projects retain the existing environment-based provider behavior.
    Decrypted credentials are passed directly to the provider and never stored
    in environment variables or shared global state.
    """
    if not user_id:
        return get_ai_provider()

    preferences = PreferencesStore.get_for_user(user_id)
    provider_id = preferences.default_ai_provider.strip().lower()
    requested_model = preferences.default_model.strip()

    model = requested_model if requested_model and requested_model != "default" else None

    if provider_id == "builtin-expert":
        return BuiltinProvider()

    if provider_id == "ollama":
        return OllamaProvider(model=model or "qwen3:4b")

    if provider_id not in ("groq", "openai"):
        raise ProviderConfigurationError(
            f"Provider '{provider_id}' is not currently supported for inference."
        )

    credentials = [
        item
        for item in VaultService.list_credentials(user_id)
        if item.provider == provider_id
    ]

    if not credentials:
        raise ProviderConfigurationError(
            f"No saved {provider_id} API credential was found. "
            "Add and test a credential in Account Settings."
        )

    # list_credentials() returns newest first.
    selected = credentials[0]

    try:
        stored_provider, api_key, _account_id = (
            VaultService.decrypt_credential_details(user_id, selected.id)
        )
    except Exception as exc:
        raise ProviderConfigurationError(
            f"Could not securely retrieve the saved {provider_id} credential."
        ) from exc

    if stored_provider != provider_id or not api_key:
        raise ProviderConfigurationError(
            f"The saved {provider_id} credential is invalid."
        )

    if provider_id == "groq":
        return GroqProvider(
            api_key=api_key,
            **({"model": model} if model else {})
        )

    return OpenAIProvider(
        api_key=api_key,
        **({"model": model} if model else {})
    )
