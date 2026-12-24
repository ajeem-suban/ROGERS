from types import SimpleNamespace

import pytest

from backend.app.providers import factory, resolver


def set_preferences(monkeypatch, provider, model="default"):
    prefs = SimpleNamespace(
        default_ai_provider=provider,
        default_model=model,
    )
    monkeypatch.setattr(
        resolver.PreferencesStore,
        "get_for_user",
        staticmethod(lambda user_id: prefs),
    )


def set_empty_vault(monkeypatch):
    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(lambda user_id: []),
    )


def test_anonymous_user_uses_environment_factory(monkeypatch):
    expected = object()
    monkeypatch.setattr(resolver, "get_ai_provider", lambda: expected)

    assert resolver.get_user_ai_provider(None) is expected
    assert resolver.get_user_ai_provider("") is expected


def test_builtin_provider_selection(monkeypatch):
    set_preferences(monkeypatch, "builtin-expert")
    set_empty_vault(monkeypatch)
    provider = resolver.get_user_ai_provider("user-a")

    assert isinstance(provider, resolver.BuiltinProvider)


def test_ollama_provider_uses_custom_model(monkeypatch):
    set_preferences(monkeypatch, "ollama", "qwen3:8b")

    provider = resolver.get_user_ai_provider("user-a")

    assert isinstance(provider, resolver.OllamaProvider)
    assert provider.model == "qwen3:8b"


def test_ollama_provider_uses_default_model(monkeypatch):
    set_preferences(monkeypatch, "ollama")

    provider = resolver.get_user_ai_provider("user-a")

    assert isinstance(provider, resolver.OllamaProvider)
    assert provider.model == "qwen3:4b"


def test_groq_uses_newest_matching_credential(monkeypatch):
    set_preferences(monkeypatch, "groq", "custom-groq-model")

    credentials = [
        SimpleNamespace(id="newest", provider="groq"),
        SimpleNamespace(id="older", provider="groq"),
        SimpleNamespace(id="other", provider="openai"),
    ]

    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(lambda uid: credentials),
    )

    decrypted = []

    def decrypt(uid, credential_id):
        decrypted.append((uid, credential_id))
        return "groq", "new-groq-secret", None

    monkeypatch.setattr(
        resolver.VaultService,
        "decrypt_credential_details",
        staticmethod(decrypt),
    )

    provider = resolver.get_user_ai_provider("user-a")

    assert isinstance(provider, resolver.GroqProvider)
    assert provider.api_key == "new-groq-secret"
    assert provider.model == "custom-groq-model"
    assert decrypted == [("user-a", "newest")]


def test_openai_uses_saved_credential_and_model(monkeypatch):
    set_preferences(monkeypatch, "openai", "custom-openai-model")

    credential = SimpleNamespace(id="openai-1", provider="openai")

    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(lambda uid: [credential]),
    )
    monkeypatch.setattr(
        resolver.VaultService,
        "decrypt_credential_details",
        staticmethod(
            lambda uid, cid: ("openai", "openai-secret", None)
        ),
    )

    provider = resolver.get_user_ai_provider("user-a")

    assert isinstance(provider, resolver.OpenAIProvider)
    assert provider.api_key == "openai-secret"
    assert provider.model == "custom-openai-model"


def test_missing_credential_raises_configuration_error(monkeypatch):
    set_preferences(monkeypatch, "groq")
    set_empty_vault(monkeypatch)

    with pytest.raises(
        resolver.ProviderConfigurationError,
        match="No saved groq API credential",
    ):
        resolver.get_user_ai_provider("user-a")


def test_decryption_failure_is_handled_safely(monkeypatch):
    set_preferences(monkeypatch, "groq")

    credential = SimpleNamespace(id="broken", provider="groq")

    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(lambda uid: [credential]),
    )

    def fail_decryption(uid, cid):
        raise RuntimeError("sensitive internal error")

    monkeypatch.setattr(
        resolver.VaultService,
        "decrypt_credential_details",
        staticmethod(fail_decryption),
    )

    with pytest.raises(
        resolver.ProviderConfigurationError,
        match="Could not securely retrieve",
    ) as exc:
        resolver.get_user_ai_provider("user-a")

    assert "sensitive internal error" not in str(exc.value)


def test_decrypted_provider_mismatch_is_rejected(monkeypatch):
    set_preferences(monkeypatch, "groq")

    credential = SimpleNamespace(id="wrong-provider", provider="groq")

    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(lambda uid: [credential]),
    )
    monkeypatch.setattr(
        resolver.VaultService,
        "decrypt_credential_details",
        staticmethod(
            lambda uid, cid: ("openai", "some-secret", None)
        ),
    )

    with pytest.raises(
        resolver.ProviderConfigurationError,
        match="credential is invalid",
    ):
        resolver.get_user_ai_provider("user-a")


def test_empty_decrypted_key_is_rejected(monkeypatch):
    set_preferences(monkeypatch, "groq")

    credential = SimpleNamespace(id="empty-key", provider="groq")

    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(lambda uid: [credential]),
    )
    monkeypatch.setattr(
        resolver.VaultService,
        "decrypt_credential_details",
        staticmethod(lambda uid, cid: ("groq", "", None)),
    )

    with pytest.raises(resolver.ProviderConfigurationError):
        resolver.get_user_ai_provider("user-a")


def test_unsupported_inference_provider_is_rejected(monkeypatch):
    set_preferences(monkeypatch, "other")
    set_empty_vault(monkeypatch)

    with pytest.raises(
        resolver.ProviderConfigurationError,
        match="not currently supported for inference",
    ):
        resolver.get_user_ai_provider("user-a")


def test_user_credentials_are_isolated(monkeypatch):
    preferences = {
        "user-a": SimpleNamespace(
            default_ai_provider="groq",
            default_model="default",
        ),
        "user-b": SimpleNamespace(
            default_ai_provider="groq",
            default_model="default",
        ),
    }

    monkeypatch.setattr(
        resolver.PreferencesStore,
        "get_for_user",
        staticmethod(lambda uid: preferences[uid]),
    )

    credentials = {
        "user-a": [SimpleNamespace(id="credential-a", provider="groq")],
        "user-b": [SimpleNamespace(id="credential-b", provider="groq")],
    }

    list_calls = []
    decrypt_calls = []

    def list_credentials(uid):
        list_calls.append(uid)
        return credentials[uid]

    def decrypt(uid, cid):
        decrypt_calls.append((uid, cid))
        return "groq", f"secret-for-{uid}", None

    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(list_credentials),
    )
    monkeypatch.setattr(
        resolver.VaultService,
        "decrypt_credential_details",
        staticmethod(decrypt),
    )

    provider_a = resolver.get_user_ai_provider("user-a")
    provider_b = resolver.get_user_ai_provider("user-b")

    assert provider_a.api_key == "secret-for-user-a"
    assert provider_b.api_key == "secret-for-user-b"
    assert provider_a.api_key != provider_b.api_key

    assert list_calls == ["user-a", "user-b"]
    assert decrypt_calls == [
        ("user-a", "credential-a"),
        ("user-b", "credential-b"),
    ]


def test_factory_defaults_to_builtin(monkeypatch):
    monkeypatch.delenv("ROGERS_AI_PROVIDER", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    assert isinstance(factory.get_ai_provider(), factory.BuiltinProvider)


def test_factory_selects_groq_from_environment(monkeypatch):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    assert isinstance(factory.get_ai_provider(), factory.GroqProvider)


def test_factory_selects_openai_from_environment(monkeypatch):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")

    assert isinstance(factory.get_ai_provider(), factory.OpenAIProvider)


def test_factory_selects_ollama_from_environment(monkeypatch):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", "ollama")

    assert isinstance(factory.get_ai_provider(), factory.OllamaProvider)
