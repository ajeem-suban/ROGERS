"""Regression tests for ROGERS 2.0 token budgeting, rate-limit intelligence,
dynamic model routing, task checkpointing/recovery, and SSRF hardening.

All tests are offline/mocked; no real API keys are used.
"""

from __future__ import annotations

import pytest

from backend.app.ai.checkpointing import (
    InvalidStateTransitionError,
    TaskExecutionGuard,
    compute_file_checksums,
    validate_state_transition,
)
from backend.app.ai.model_router import DynamicModelRouter, ModelCandidate
from backend.app.ai.rate_limits import (
    ProviderRateLimitManager,
    classify_provider_error,
    compute_backoff_seconds,
    parse_duration_seconds,
)
from backend.app.ai.token_budget import ContextBudgetManager, estimate_tokens
from backend.app.security.url_validation import UnsafeEndpointError, validate_external_https_url


def test_token_budget_within_and_exceeding_limits():
    within = ContextBudgetManager.evaluate_request(
        system_prompt="Return JSON.",
        user_prompt="Build endpoint",
        tokens_per_minute=8000,
        reserved_output_tokens=1500,
    )
    assert within.allowed is True
    assert within.token_count_source == "estimated"
    assert within.limit_source == "tokens_per_minute"

    # Simulate oversized Groq HTTP 413-style prompt (~9,600+ tokens)
    huge_prompt = "x" * 31000
    over = ContextBudgetManager.evaluate_request(
        system_prompt="System instructions",
        user_prompt=huge_prompt,
        tokens_per_minute=8000,
        reserved_output_tokens=1500,
    )
    assert over.allowed is False
    assert over.needs_compaction is True
    assert over.needs_task_split is True


def test_token_budget_unknown_limits_safe():
    res = ContextBudgetManager.evaluate_request(
        system_prompt="sys",
        user_prompt="hello",
    )
    assert res.allowed is True
    assert res.effective_budget_tokens == ContextBudgetManager.COLD_START_DEFAULT_BUDGET_TOKENS
    assert res.limit_source == "conservative_cold_start"
    assert res.token_count_source == "estimated"


def test_context_compaction_preserves_requirements_and_splits():
    ctx = {
        "requirements": ["Must authenticate users", "Must encrypt API keys"],
        "file_structure": [f"file_{i}.py" for i in range(60)],
        "repair_history": [{"attempt": 1}, {"attempt": 2}, {"attempt": 3}],
    }
    files = {
        "backend/app/main.py": "a" * 8000,
        "backend/app/extra.py": "b" * 16000,
    }
    compacted_ctx, compacted_files, report = ContextBudgetManager.compact_developer_context(
        ctx,
        files,
        max_total_tokens=3000,
        priority_paths=["backend/app/main.py"],
    )
    assert report["compacted"] is True
    assert compacted_ctx["requirements"] == ctx["requirements"]
    assert "backend/app/main.py" in compacted_files
    assert "backend/app/extra.py" not in compacted_files

    chunks = ContextBudgetManager.split_oversized_task("Big Task", "Do work", {f"f{i}.py": "code" for i in range(7)}, max_files_per_chunk=3)
    assert len(chunks) == 3
    assert chunks[0]["subtask_total"] == 3


def test_token_usage_recording_tracks_actual_and_estimated():
    ContextBudgetManager.record_usage(
        request_id="req-1",
        project_id="proj-budget-test",
        provider_id="groq",
        model_id="openai/gpt-oss-20b",
        input_tokens=400,
        output_tokens=150,
        source="actual",
    )
    summary = ContextBudgetManager.get_usage_summary(project_id="proj-budget-test")
    assert summary["requests"] >= 1
    assert summary["input_tokens"] >= 400
    assert summary["output_tokens"] >= 150
    assert summary["actual_records"] >= 1


def test_error_classifier_covers_all_required_statuses_and_redacts():
    # Groq 429 TPM
    e429 = classify_provider_error(
        provider_id="groq",
        status_code=429,
        body_text="Rate limit reached on tokens per minute (TPM): Limit 8000, Used 4691, Requested 7770. Please try again in 33.46s. gsk_secret1234567890",
        headers={"retry-after": "33.46"},
    )
    assert e429.category == "rate_limited"
    assert e429.retryable is True
    assert e429.should_reduce_context is True
    assert e429.retry_after_seconds == pytest.approx(33.46)
    assert "gsk_secret1234567890" not in e429.sanitized_message

    # Groq 413 payload too large
    e413 = classify_provider_error(
        provider_id="groq",
        status_code=413,
        body_text="Request too large for tokens per minute (TPM): Limit 8000, Requested 9677",
    )
    assert e413.category == "payload_too_large"
    assert e413.retryable is False
    assert e413.should_reduce_context is True

    # OpenRouter 402 vs 403 vs 429
    e402 = classify_provider_error(provider_id="openrouter", status_code=402, body_text="insufficient_credits")
    assert e402.category == "payment_required"
    assert e402.should_switch_provider is True

    e403 = classify_provider_error(provider_id="openrouter", status_code=403, body_text="key budget exceeded")
    assert e403.category == "forbidden"
    assert e403.retryable is False

    # Auth / 400 / 404 / 503
    assert classify_provider_error(provider_id="gemini", status_code=401, body_text="invalid_api_key").category == "auth_failed"
    assert classify_provider_error(provider_id="gemini", status_code=400, body_text="bad param").category == "bad_request"
    assert classify_provider_error(provider_id="gemini", status_code=404, body_text="model_not_found").category == "not_found"
    assert classify_provider_error(provider_id="cloudflare", status_code=503, body_text="unavailable").category == "server_error"
    assert classify_provider_error(provider_id="gemini", status_code=None, body_text="Request timed out").category == "timeout"

    assert parse_duration_seconds("1m20s") == pytest.approx(80.0)
    assert compute_backoff_seconds(0, retry_after=10.0) >= 10.0


def test_rate_limit_manager_headers_cooldown_and_unknown_display(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "provider_limits.json")
    rec = ProviderRateLimitManager.update_from_headers(
        "groq",
        "openai/gpt-oss-20b",
        {
            "x-ratelimit-limit-requests": "30",
            "x-ratelimit-remaining-requests": "28",
            "x-ratelimit-limit-tokens": "8000",
            "x-ratelimit-remaining-tokens": "3309",
        },
        mark_success=True,
    )
    assert rec.confidence_level == "verified"
    assert rec.current_remaining_tokens == 3309

    # Unknown provider displays "Not reported by provider"
    unknown_rec = ProviderRateLimitManager.get_record("openrouter", "openai/gpt-4o-mini")
    disp = ProviderRateLimitManager.format_display(unknown_rec)
    assert disp["tokens_per_minute"] == "Not reported by provider"
    assert disp["requests_per_minute"] == "Not reported by provider"

    # Cooldown tracking
    err = classify_provider_error(provider_id="groq", status_code=429, headers={"retry-after": "30"})
    ProviderRateLimitManager.record_error("groq", "openai/gpt-oss-20b", err)
    in_cd, secs = ProviderRateLimitManager.is_in_cooldown("groq", "openai/gpt-oss-20b")
    assert in_cd is True
    assert secs is not None and secs > 0


def test_dynamic_model_router_respects_modes_and_cooldowns(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "provider_limits.json")
    err = classify_provider_error(provider_id="groq", status_code=429, headers={"retry-after": "45"})
    ProviderRateLimitManager.record_error("groq", "openai/gpt-oss-20b", err)

    candidates = [
        ModelCandidate(provider_id="groq", model_id="openai/gpt-oss-20b", is_local=False, verified=True),
        ModelCandidate(provider_id="openrouter", model_id="openai/gpt-4o-mini", is_local=False, verified=True),
        ModelCandidate(provider_id="ollama", model_id="qwen3:4b", is_local=True, verified=True),
    ]
    decision = DynamicModelRouter.select_model(
        mode="online",
        candidates=candidates,
        estimated_input_tokens=500,
        task_label="code implementation",
    )
    assert decision.selected is not None
    assert decision.selected.provider_id == "openrouter"
    assert "temporarily unavailable" in decision.reason
    assert any("blocked by ONLINE" in r for r in decision.rejected_candidates)

    local_only = DynamicModelRouter.select_model(
        mode="local",
        candidates=candidates,
        estimated_input_tokens=500,
    )
    assert local_only.selected is not None
    assert local_only.selected.provider_id == "ollama"


def test_checkpoint_state_machine_guard_and_checksums(tmp_path):
    assert validate_state_transition("failed", "recovering") == "recovering"
    assert validate_state_transition("recovering", "completed") == "completed"
    assert validate_state_transition("completed", "verified") == "verified"
    with pytest.raises(InvalidStateTransitionError):
        validate_state_transition("verified", "in_progress")

    assert TaskExecutionGuard.acquire("proj1", "task1") is True
    assert TaskExecutionGuard.acquire("proj1", "task1") is False
    TaskExecutionGuard.release("proj1", "task1")
    assert TaskExecutionGuard.acquire("proj1", "task1") is True
    TaskExecutionGuard.release("proj1", "task1")

    f = tmp_path / "hello.py"
    f.write_text("print('ok')", encoding="utf-8")
    sums = compute_file_checksums(tmp_path, ["hello.py", "../escape.py"])
    assert "hello.py" in sums
    assert "../escape.py" not in sums


def test_ssrf_url_validation():
    assert validate_external_https_url("https://api.openai.com/v1") == "https://api.openai.com/v1"
    for bad in (
        "http://api.openai.com/v1",
        "https://localhost/admin",
        "https://127.0.0.1/secret",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.5/internal",
        "https://metadata.google.internal/computeMetadata/v1",
    ):
        with pytest.raises(UnsafeEndpointError):
            validate_external_https_url(bad)
