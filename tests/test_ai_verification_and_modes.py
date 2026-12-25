"""Tests for extended existing vault verification, diagnostics, and Operating Mode rules."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.ai.communication_manager import ROGERSAICommunicationManager
from backend.app.ai.models import AITeamConfig, RoleAssignment
from backend.app.security.provider_tester import (
    _sanitize_diagnostic,
    verify_provider_model_response,
)
from backend.app.security.vault import VaultService


def test_vault_optional_provider_fields_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.security.vault.VAULTS_DIR", tmp_path / "vaults")
    monkeypatch.setattr("backend.app.security.vault.SECURITY_DATA_DIR", tmp_path)
    mk = b"\x01" * 32
    uid = "user-verify-1234"

    meta = VaultService.add_credential(
        uid,
        "openai",
        "Primary OpenAI",
        "sk-test-secret-key-1234567890",
        provider_fields={"organization_id": "org_12345", "base_url": "https://api.openai.com/v1"},
        master_key=mk,
    )
    assert meta.provider_field_keys == ["base_url", "organization_id"]

    # Record verification result into the SAME vault file (no duplicate storage)
    VaultService.record_test_timestamp(
        uid,
        meta.id,
        "2026-12-25T00:00:00+00:00",
        verification_status="accepted",
        diagnostic_code="model_response_successful",
        check_type="model",
        model_id="gpt-4o-mini",
        response_time_ms=142,
        message="OpenAI model 'gpt-4o-mini' returned a valid response (142 ms).",
    )

    listed = VaultService.list_credentials(uid)
    assert len(listed) == 1
    item = listed[0]
    assert item.last_verification_status == "accepted"
    assert item.last_diagnostic_code == "model_response_successful"
    assert item.last_verified_model == "gpt-4o-mini"
    assert item.last_response_time_ms == 142
    assert len(item.verification_history) == 1
    # Never expose raw API key in metadata or history
    assert "sk-test-secret-key-1234567890" not in item.model_dump_json()

    # Decryption still returns the exact stored key
    provider, key, _ = VaultService.decrypt_credential_details(uid, meta.id, master_key=mk)
    assert provider == "openai"
    assert key == "sk-test-secret-key-1234567890"


def test_sanitize_diagnostic_redacts_secrets():
    raw = "Error using sk-abc1234567890XYZ and customkeyvalue999"
    cleaned = _sanitize_diagnostic(raw, api_key="customkeyvalue999")
    assert "sk-abc1234567890XYZ" not in cleaned
    assert "customkeyvalue999" not in cleaned
    assert "[REDACTED]" in cleaned


@pytest.mark.asyncio
async def test_verify_provider_model_response_classifications():
    class FakeAdapter:
        def __init__(self, result):
            self._result = result

        async def check_capability(self):
            return self._result

    with patch("backend.app.providers.resolver._instantiate_cloud_provider") as mock_factory:
        mock_factory.return_value = FakeAdapter({"ok": True})
        res = await verify_provider_model_response("openai", "sk-dummy12345678", model="gpt-4o-mini")
        assert res.status == "accepted"
        assert res.diagnostic_code == "model_response_successful"
        assert res.check_type == "model"
        assert res.model_id == "gpt-4o-mini"
        assert isinstance(res.response_time_ms, int)

        mock_factory.return_value = FakeAdapter({"ok": False, "error": "401 Unauthorized: invalid api key sk-dummy12345678"})
        res = await verify_provider_model_response("openai", "sk-dummy12345678", model="gpt-4o-mini")
        assert res.status == "rejected"
        assert res.diagnostic_code == "invalid_credentials"
        assert "sk-dummy12345678" not in res.message

        mock_factory.return_value = FakeAdapter({"ok": False, "error": "HTTP 429 insufficient_quota"})
        res = await verify_provider_model_response("openai", "sk-dummy12345678", model="gpt-4o-mini")
        assert res.status == "unknown"
        assert res.diagnostic_code == "quota_exceeded"

        mock_factory.return_value = FakeAdapter({"ok": False, "error": "HTTP 404 model_not_found"})
        res = await verify_provider_model_response("openai", "sk-dummy12345678", model="bad-model")
        assert res.status == "unknown"
        assert res.diagnostic_code == "model_unavailable"

        mock_factory.return_value = FakeAdapter({"ok": False, "error": "Request timed out contacting provider"})
        res = await verify_provider_model_response("openai", "sk-dummy12345678", model="gpt-4o-mini")
        assert res.status == "unknown"
        assert res.diagnostic_code == "network_failure"


def test_online_mode_rejects_ollama_model_tag_on_cloud_provider():
    team = AITeamConfig(
        operating_mode="online",
        roles={
            "architect": RoleAssignment(role="architect", provider_id="openai", model_id="qwen3:4b"),
            "developer": RoleAssignment(role="developer", provider_id="gemini", model_id="gemini-2.5-flash"),
            "reviewer": RoleAssignment(role="reviewer", provider_id="anthropic", model_id="claude-3-5-haiku-latest"),
        },
    )
    res = ROGERSAICommunicationManager.validate_team_config(team)
    assert not res.valid
    assert any("qwen3:4b" in e for e in res.errors)
    assert res.cloud_models_count == 3
    assert res.local_models_count == 0


@pytest.mark.asyncio
async def test_online_mode_verifies_without_contacting_ollama():
    team = AITeamConfig(
        operating_mode="online",
        roles={
            "architect": RoleAssignment(role="architect", provider_id="openai", model_id="gpt-4o-mini"),
            "developer": RoleAssignment(role="developer", provider_id="gemini", model_id="gemini-2.5-flash"),
            "reviewer": RoleAssignment(role="reviewer", provider_id="anthropic", model_id="claude-3-5-haiku-latest"),
        },
    )

    fake_provider = AsyncMock()
    fake_provider.is_local = False
    fake_provider.check_capability = AsyncMock(return_value={"ok": True})

    with patch("backend.app.ai.communication_manager.resolve_provider", return_value=fake_provider) as mock_resolve, \
         patch("backend.app.providers.ollama_provider.OllamaProvider.list_models", side_effect=RuntimeError("Ollama is stopped")):
        updated, val = await ROGERSAICommunicationManager.verify_team_capabilities(team, allow_env_fallback=True)
        assert val.valid
        assert val.cloud_models_count == 3
        assert val.local_models_count == 0
        assert mock_resolve.call_count == 3
        for r in ("architect", "developer", "reviewer"):
            assert updated.roles[r].verified is True


def test_local_mode_requires_ollama_only():
    team = AITeamConfig(
        operating_mode="local",
        roles={
            "architect": RoleAssignment(role="architect", provider_id="openai", model_id="gpt-4o-mini"),
            "developer": RoleAssignment(role="developer", provider_id="ollama", model_id="qwen2.5-coder:7b"),
            "reviewer": RoleAssignment(role="reviewer", provider_id="ollama", model_id="llama3.2:3b"),
        },
    )
    res = ROGERSAICommunicationManager.validate_team_config(team)
    assert not res.valid
    assert res.local_models_count == 2
    assert res.cloud_models_count == 1
    assert any("LOCAL mode forbids cloud provider" in e for e in res.errors)
