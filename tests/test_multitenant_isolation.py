"""Two-user multi-tenant isolation & cold-start budgeting tests (zero live API calls)."""

from __future__ import annotations

import pytest

from backend.app.ai.model_router import DynamicModelRouter, ModelCandidate
from backend.app.ai.rate_limits import ProviderRateLimitManager, classify_provider_error
from backend.app.ai.token_budget import ContextBudgetManager
from backend.app.security.vault import VaultNotFoundError, VaultService


def test_two_users_rate_limit_and_cooldown_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "limits.json")
    user_a = "user-alpha-0001"
    user_b = "user-beta-0002"

    err = classify_provider_error(provider_id="groq", status_code=429, headers={"retry-after": "30"})
    ProviderRateLimitManager.record_error("groq", "openai/gpt-oss-120b", err, user_id=user_a)
    ProviderRateLimitManager.update_from_headers(
        "groq",
        "openai/gpt-oss-120b",
        {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "100"},
        user_id=user_a,
    )

    # User A is in cooldown with low remaining tokens
    in_cd_a, _ = ProviderRateLimitManager.is_in_cooldown("groq", "openai/gpt-oss-120b", user_id=user_a)
    assert in_cd_a is True
    assert ProviderRateLimitManager.get_record("groq", "openai/gpt-oss-120b", user_id=user_a).current_remaining_tokens == 100

    # User B is completely unaffected
    in_cd_b, _ = ProviderRateLimitManager.is_in_cooldown("groq", "openai/gpt-oss-120b", user_id=user_b)
    assert in_cd_b is False
    assert ProviderRateLimitManager.get_record("groq", "openai/gpt-oss-120b", user_id=user_b).current_remaining_tokens is None

    # list_records strictly scoped per user
    assert len(ProviderRateLimitManager.list_records(user_id=user_a)) == 1
    assert len(ProviderRateLimitManager.list_records(user_id=user_b)) == 0

    # Router blocks User A on Groq but allows User B on Groq
    cands = [
        ModelCandidate(provider_id="groq", model_id="openai/gpt-oss-120b", is_local=False, verified=True),
        ModelCandidate(provider_id="openrouter", model_id="openai/gpt-4o-mini", is_local=False, verified=True),
    ]
    dec_a = DynamicModelRouter.select_model(mode="online", candidates=cands, estimated_input_tokens=300, user_id=user_a)
    dec_b = DynamicModelRouter.select_model(mode="online", candidates=cands, estimated_input_tokens=300, user_id=user_b)
    assert dec_a.selected is not None and dec_a.selected.provider_id == "openrouter"
    assert dec_b.selected is not None and dec_b.selected.provider_id == "groq"


def test_two_users_encrypted_vault_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.security.vault.VAULTS_DIR", tmp_path / "vaults")
    monkeypatch.setattr("backend.app.security.vault.SECURITY_DATA_DIR", tmp_path)
    mk = b"\x02" * 32
    user_a = "user-alpha-0001"
    user_b = "user-beta-0002"

    cred_a = VaultService.add_credential(user_a, "groq", "A Key", "gsk_user_a_secret_1234", master_key=mk)
    cred_b = VaultService.add_credential(user_b, "openrouter", "B Key", "sk-or-user-b-secret-5678", master_key=mk)

    assert [c.id for c in VaultService.list_credentials(user_a)] == [cred_a.id]
    assert [c.id for c in VaultService.list_credentials(user_b)] == [cred_b.id]

    with pytest.raises(VaultNotFoundError):
        VaultService.decrypt_credential_details(user_b, cred_a.id, master_key=mk)
    with pytest.raises(VaultNotFoundError):
        VaultService.decrypt_credential_details(user_a, cred_b.id, master_key=mk)


def test_cold_start_unknown_limits_not_treated_as_unlimited():
    # Small prompt fits conservative cold-start budget
    small = ContextBudgetManager.evaluate_request(system_prompt="sys", user_prompt="small task")
    assert small.allowed is True
    assert small.limit_source == "conservative_cold_start"
    assert small.token_count_source == "estimated"
    assert small.effective_budget_tokens == ContextBudgetManager.COLD_START_DEFAULT_BUDGET_TOKENS

    # Huge prompt rejected even on cold start when limits are unknown
    huge = ContextBudgetManager.evaluate_request(system_prompt="sys", user_prompt="x" * 50000)
    assert huge.allowed is False
    assert huge.needs_compaction is True
    assert huge.needs_task_split is True
