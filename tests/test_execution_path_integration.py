"""End-to-end execution-path integration tests for ROGERS 2.0.

Tests the REAL ROGERSAICommunicationManager.dispatch_role_task() and
OpenAICompatibleProvider._chat_json() code paths using mocked HTTP responses.
Zero live API keys or paid quota calls are made.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.ai.communication_manager import (
    AICommunicationError,
    ROGERSAICommunicationManager,
)
from backend.app.ai.models import AITeamConfig, RoleAssignment
from backend.app.ai.rate_limits import ProviderRateLimitManager
from backend.app.ai.token_budget import ContextBudgetManager
from backend.app.providers.groq_provider import GroqProvider


class _FakeHttpResponse:
    def __init__(self, status_code: int, body: dict, headers: dict):
        self.status_code = status_code
        self.text = json.dumps(body)
        self._body = body
        self.headers = headers

    def json(self):
        return self._body


class _FakeAsyncClient:
    def __init__(self, responses, counter):
        self._responses = responses
        self._counter = counter

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, *args, **kwargs):
        idx = min(self._counter["n"], len(self._responses) - 1)
        self._counter["n"] += 1
        return self._responses[idx]


@pytest.mark.asyncio
async def test_oversized_request_blocked_before_http_dispatch(tmp_path, monkeypatch):
    """Proves ContextBudgetManager blocks an oversized Groq request BEFORE calling the provider."""
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "limits.json")
    ProviderRateLimitManager.update_from_headers(
        "groq",
        "openai/gpt-oss-120b",
        {
            "x-ratelimit-limit-tokens": "8000",
            "x-ratelimit-remaining-tokens": "4214",  # 8000 - 3786 used
        },
        mark_success=True,
    )

    fake_provider = AsyncMock()
    fake_provider.provider_id = "groq"
    fake_provider.model_id = "openai/gpt-oss-120b"
    fake_provider.is_local = False

    invoke_called = {"flag": False}

    async def invoke_fn(provider, ctx):
        invoke_called["flag"] = True
        return {"ok": True}

    mgr = ROGERSAICommunicationManager(override_provider=fake_provider)
    with pytest.raises(AICommunicationError) as exc_info:
        await mgr.dispatch_role_task(
            project=None,
            role="developer",
            task_id="t1",
            instructions="Implement module",
            required_output_format="ImplementationProposal",
            relevant_context={"huge": "x" * 26000},  # ~8,125+ tokens > 4,214 remaining
            invoke_fn=invoke_fn,
        )

    assert invoke_called["flag"] is False
    assert "Request blocked before dispatch" in str(exc_info.value)


@pytest.mark.asyncio
async def test_compaction_fits_within_remaining_budget_and_preserves_requirements(tmp_path, monkeypatch):
    """Proves ContextBudgetManager compacts non-priority files so request fits and dispatches."""
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "limits.json")
    ProviderRateLimitManager.update_from_headers(
        "groq",
        "openai/gpt-oss-120b",
        {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "7000"},
        mark_success=True,
    )

    fake_provider = AsyncMock()
    fake_provider.provider_id = "groq"
    fake_provider.model_id = "openai/gpt-oss-120b"
    fake_provider.is_local = False
    fake_provider.last_usage = {"prompt_tokens": 500, "completion_tokens": 200}

    seen_ctx = {}

    async def invoke_fn(provider, ctx):
        seen_ctx.update(ctx)
        return {"ok": True}

    mgr = ROGERSAICommunicationManager(override_provider=fake_provider)
    result, resp = await mgr.dispatch_role_task(
        project=None,
        role="developer",
        task_id="t2",
        instructions="Implement API",
        required_output_format="ImplementationProposal",
        input_refs=["backend/app/main.py"],
        relevant_context={
            "requirements": ["Keep auth intact", "Validate input"],
            "relevant_files": {
                "backend/app/main.py": "def app(): pass\n",
                "backend/app/unused_big.py": "a = 1\n" * 5000,  # exceeds budget
            },
        },
        invoke_fn=invoke_fn,
    )
    assert result == {"ok": True}
    assert resp.execution_status == "completed"
    assert seen_ctx["requirements"] == ["Keep auth intact", "Validate input"]
    assert "backend/app/main.py" in seen_ctx["relevant_files"]
    assert "backend/app/unused_big.py" not in seen_ctx["relevant_files"]


@pytest.mark.asyncio
async def test_dynamic_model_router_called_in_mission_execution(tmp_path, monkeypatch):
    """Proves DynamicModelRouter is actually invoked inside _resolve_role_provider."""
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "limits.json")
    team = AITeamConfig(
        operating_mode="online",
        roles={
            "architect": RoleAssignment(role="architect", provider_id="openrouter", model_id="openai/gpt-4o-mini", verified=True),
            "developer": RoleAssignment(
                role="developer",
                provider_id="groq",
                model_id="openai/gpt-oss-120b",
                verified=True,
                fallback_provider_id="openrouter",
                fallback_model_id="openai/gpt-4o-mini",
            ),
            "reviewer": RoleAssignment(role="reviewer", provider_id="gemini", model_id="gemini-3-flash-preview", verified=True),
        },
    )
    # Put primary Groq model into cooldown
    from backend.app.ai.rate_limits import classify_provider_error
    err = classify_provider_error(provider_id="groq", status_code=429, headers={"retry-after": "25"})
    ProviderRateLimitManager.record_error("groq", "openai/gpt-oss-120b", err)

    fake_or = AsyncMock()
    fake_or.provider_id = "openrouter"
    fake_or.model_id = "openai/gpt-4o-mini"
    fake_or.is_local = False

    with patch("backend.app.ai.communication_manager.resolve_provider", return_value=fake_or) as mock_res:
        mgr = ROGERSAICommunicationManager(team_config=team)
        provider, mode, _ = mgr._resolve_role_provider(
            "developer", None, team, user_id=None, estimated_input_tokens=400
        )
    assert mode == "online"
    assert provider is fake_or
    mock_res.assert_called_once()
    assert mock_res.call_args.kwargs["provider_id"] == "openrouter"


@pytest.mark.asyncio
async def test_groq_adapter_captures_headers_and_stops_retry_on_tpm_429(tmp_path, monkeypatch):
    """Proves OpenAICompatibleProvider feeds headers to ProviderRateLimitManager and never loops on TPM 429."""
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "limits.json")
    counter = {"n": 0}
    responses = [
        _FakeHttpResponse(
            429,
            {
                "error": {
                    "message": "Rate limit reached on tokens per minute (TPM): Limit 8000, Used 3786, Requested 7553. Please try again in 25s.",
                    "type": "tokens",
                    "code": "rate_limit_exceeded",
                }
            },
            {
                "retry-after": "25",
                "x-ratelimit-limit-tokens": "8000",
                "x-ratelimit-remaining-tokens": "4214",
            },
        )
    ]

    groq = GroqProvider(api_key="gsk_fake_test_key_0000", model="openai/gpt-oss-120b")
    with patch(
        "backend.app.providers.openai_compatible.httpx.AsyncClient",
        lambda *a, **kw: _FakeAsyncClient(responses, counter),
    ):
        with pytest.raises(RuntimeError) as exc_info:
            await groq._chat_json("sys", "user")

    # Must NOT retry the unchanged oversized TPM 429 request
    assert counter["n"] == 1
    assert "gsk_fake_test_key_0000" not in str(exc_info.value)

    rec = ProviderRateLimitManager.get_record("groq", "openai/gpt-oss-120b")
    assert rec.tokens_per_minute == 8000
    assert rec.current_remaining_tokens == 4214
    assert rec.confidence_level == "verified"
    in_cd, secs = ProviderRateLimitManager.is_in_cooldown("groq", "openai/gpt-oss-120b")
    assert in_cd is True
    assert secs is not None and secs > 0
