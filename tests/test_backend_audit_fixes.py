"""Regression tests for backend architecture audit fixes."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.ai.models import AITeamConfig, RoleAssignment
from backend.app.ai.rate_limits import ProviderRateLimitManager
from backend.app.avengers.provider_bridge import resolve_avenger_provider
from backend.app.implementation.service import TaskImplementationService
from backend.app.models import Architecture, Blueprint, DevelopmentTask, Project, TechStack
from backend.app.providers.groq_provider import GroqProvider
from backend.app.security.models import UserPreferences


def test_avenger_provider_bridge_enforces_online_and_local_mode_boundaries():
    online_team_with_ollama = AITeamConfig(
        operating_mode="online",
        roles={
            "architect": RoleAssignment(role="architect", provider_id="ollama", model_id="qwen3:4b"),
        },
    )
    proj = Project(id="p-mode-1", name="Test", idea="Test idea")
    with patch(
        "backend.app.avengers.provider_bridge.ROGERSAICommunicationManager.get_effective_team_config",
        return_value=online_team_with_ollama,
    ):
        prov, pid, _, err = resolve_avenger_provider("tony_stark", project=proj)
        assert prov is None
        assert pid == "ollama"
        assert err is not None and "ONLINE mode requires cloud providers" in err

    online_team_missing_role = AITeamConfig(operating_mode="online", roles={})
    with patch(
        "backend.app.avengers.provider_bridge.ROGERSAICommunicationManager.get_effective_team_config",
        return_value=online_team_missing_role,
    ):
        prov, _, _, err = resolve_avenger_provider("bruce_banner", project=proj)
        assert prov is None
        assert err is not None and "ONLINE mode requires a configured cloud provider" in err

    local_team_with_cloud = AITeamConfig(
        operating_mode="local",
        roles={
            "developer": RoleAssignment(role="developer", provider_id="groq", model_id="openai/gpt-oss-20b"),
        },
    )
    with patch(
        "backend.app.avengers.provider_bridge.ROGERSAICommunicationManager.get_effective_team_config",
        return_value=local_team_with_cloud,
    ):
        prov, pid, _, err = resolve_avenger_provider("bruce_banner", project=proj)
        assert prov is None
        assert pid == "groq"
        assert err is not None and "LOCAL mode forbids cloud provider" in err


@pytest.mark.asyncio
async def test_provider_adapter_scopes_rate_limit_headers_by_user_id(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.ai.rate_limits.RATE_LIMIT_STATE_FILE", tmp_path / "limits.json")

    class FakeResp:
        status_code = 200
        headers = {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "6500"}
        text = '{"choices":[{"message":{"content":"{\\"ok\\": true}"}}],"usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":15}}'

        def json(self):
            return json.loads(self.text)

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **kw):
            return FakeResp()

    groq = GroqProvider(api_key="gsk_fake_0001", model="openai/gpt-oss-20b")
    setattr(groq, "_user_id", "tenant-user-a")
    with patch("backend.app.providers.openai_compatible.httpx.AsyncClient", FakeClient):
        data = await groq._chat_json("sys", "user")
    assert data == {"ok": True}

    rec_a = ProviderRateLimitManager.get_record("groq", "openai/gpt-oss-20b", user_id="tenant-user-a")
    rec_b = ProviderRateLimitManager.get_record("groq", "openai/gpt-oss-20b", user_id="tenant-user-b")
    assert rec_a.current_remaining_tokens == 6500
    assert rec_a.confidence_level == "verified"
    assert rec_b.current_remaining_tokens is None


@pytest.mark.asyncio
async def test_task_implementation_persists_sanitized_checkpoint_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.implementation.service.ProjectStorage.save", lambda p: p)
    monkeypatch.setattr("backend.app.implementation.service.resolve_project_dir", lambda p: tmp_path)
    monkeypatch.setattr("backend.app.implementation.service.MissionEventBus.emit", lambda **kw: None)

    proj = Project(
        id="p-cp-fail",
        name="CP Fail Test",
        idea="Test checkpoint on failure",
        blueprint=Blueprint(
            summary="s",
            requirements=["r"],
            tech_stack=TechStack(frontend="React", backend="FastAPI", database="SQLite", ai="Cloud"),
            architecture=Architecture(description="d", components=["API"]),
            development_tasks=[
                DevelopmentTask(id="task_1", title="Build API", description="CRUD", status="pending")
            ],
        ),
    )

    failing_provider = AsyncMock()
    failing_provider.provider_id = "groq"
    failing_provider.model_id = "openai/gpt-oss-20b"
    failing_provider.is_local = False
    failing_provider.generate_task_implementation = AsyncMock(
        side_effect=RuntimeError("Groq 429 error with gsk_supersecretkeyvalue999")
    )

    svc = TaskImplementationService(provider=failing_provider)
    with pytest.raises(Exception):
        await svc.implement_task(proj, "task_1")

    task = proj.blueprint.development_tasks[0]
    assert task.status == "failed"
    assert task.checkpoint is not None
    assert task.checkpoint["current_step"] == "aborted"
    assert "gsk_supersecretkeyvalue999" not in (task.checkpoint["last_sanitized_error"] or "")
    assert "[REDACTED]" in (task.checkpoint["last_sanitized_error"] or "")
    assert len(task.execution_history) >= 1
    assert task.execution_history[-1]["event"] == "task_failed"
