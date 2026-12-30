"""Phase 2 reliability tests: owner provider resolution, strict factory, asyncio.to_thread, and blocked test status."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.agents.orchestrator import MultiAgentOrchestrator
from backend.app.agents.roles import DevelopmentAgent
from backend.app.implementation.models import FileOperation, ImplementationProposal, ReviewResult, ValidationResult
from backend.app.implementation.service import TaskImplementationService, run_safe_tests
from backend.app.main import app
from backend.app.models import Architecture, Blueprint, DevelopmentTask, Project, TechStack
from backend.app.providers.builtin_provider import BuiltinProvider
from backend.app.providers.factory import get_ai_provider
from backend.app.storage import ProjectStorage


def _make_project(tmp_path: Path, project_id: str = "proj_p2", owner_user_id: str = "user_owner_1") -> Project:
    bp = Blueprint(
        summary="Phase 2 test project",
        requirements=["Health check endpoint"],
        tech_stack=TechStack(backend="FastAPI", frontend="React", database="SQLite", ai="Builtin"),
        architecture=Architecture(description="Modular FastAPI", components=["API"]),
        development_tasks=[
            DevelopmentTask(id="t1", title="Add endpoint", description="Add /health", priority="high", status="pending")
        ],
        next_steps=[],
    )
    proj = Project(
        id=project_id,
        name="Phase2 App",
        idea="Test app",
        owner_user_id=owner_user_id,
        blueprint=bp,
    )
    return proj


# ---------------------------------------------------------------------------
# 1. Agent owner provider resolution & non-failing get_state / get_parallel_plan
# ---------------------------------------------------------------------------

def test_get_state_and_plan_do_not_resolve_provider_or_fail_on_missing_key(monkeypatch):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    proj = _make_project(Path("."), project_id="proj_no_key")
    # Neither should raise or call get_user_ai_provider
    with patch("backend.app.agents.orchestrator.get_user_ai_provider") as mock_resolver:
        plan = MultiAgentOrchestrator.get_parallel_plan(proj)
        state = MultiAgentOrchestrator.get_state(proj)
    assert plan.is_valid is True
    assert state.status == "ready"
    mock_resolver.assert_not_called()


def test_development_agent_requires_provider_instead_of_silent_fallback():
    agent = DevelopmentAgent()
    assert agent.provider is None


@pytest.mark.asyncio
async def test_parallel_loop_resolves_owner_provider_and_fails_clearly_on_error(tmp_path, monkeypatch):
    proj = _make_project(tmp_path, project_id="proj_p2_fail", owner_user_id="owner_missing_key")
    saved = {}

    def fake_get(pid):
        return proj if pid == proj.id else None

    def fake_save(p):
        saved["project"] = p

    monkeypatch.setattr(ProjectStorage, "get_by_id", staticmethod(fake_get))
    monkeypatch.setattr(ProjectStorage, "save", staticmethod(fake_save))

    with patch(
        "backend.app.agents.orchestrator.get_user_ai_provider",
        side_effect=ValueError("Missing GROQ key for owner"),
    ) as mock_resolve:
        await MultiAgentOrchestrator._execute_parallel_loop(proj.id)

    mock_resolve.assert_called_once_with("owner_missing_key")
    state = MultiAgentOrchestrator.get_state(saved["project"])
    assert state.status == "failed"
    assert "Missing GROQ key for owner" in (state.error_message or "")


# ---------------------------------------------------------------------------
# 2. Strict provider factory & resilient /api/health
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "provider_name,required_vars",
    [
        ("groq", ["GROQ_API_KEY"]),
        ("openai", ["OPENAI_API_KEY"]),
        ("gemini", ["GEMINI_API_KEY"]),
        ("anthropic", ["ANTHROPIC_API_KEY"]),
        ("openrouter", ["OPENROUTER_API_KEY"]),
        ("huggingface", ["HUGGINGFACE_API_KEY"]),
        ("cloudflare", ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"]),
    ],
)
def test_factory_raises_for_cloud_provider_with_missing_env(monkeypatch, provider_name, required_vars):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", provider_name)
    for var in required_vars:
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(ValueError, match=provider_name):
        get_ai_provider()


def test_factory_cloudflare_missing_account_id_raises(monkeypatch):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-token-12345")
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    with pytest.raises(ValueError, match="CLOUDFLARE_ACCOUNT_ID"):
        get_ai_provider()


def test_factory_unknown_provider_raises(monkeypatch):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", "does-not-exist")
    with pytest.raises(ValueError, match="Unknown ROGERS_AI_PROVIDER"):
        get_ai_provider()


def test_factory_unset_or_builtin_returns_builtin(monkeypatch):
    for var in ("GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    monkeypatch.delenv("ROGERS_AI_PROVIDER", raising=False)
    assert isinstance(get_ai_provider(), BuiltinProvider)

    monkeypatch.setenv("ROGERS_AI_PROVIDER", "builtin-expert")
    assert isinstance(get_ai_provider(), BuiltinProvider)


@pytest.mark.asyncio
async def test_health_endpoint_reports_misconfiguration_without_500(monkeypatch):
    monkeypatch.setenv("ROGERS_AI_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "degraded"
    assert body["active_provider"] is None
    assert "GROQ_API_KEY" in body["provider_error"]


# ---------------------------------------------------------------------------
# 3. asyncio.to_thread usage in implement_task
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_implement_task_uses_asyncio_to_thread_for_validation_and_tests(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_ALLOW_CODE_EXEC", "false")
    proj = _make_project(tmp_path, project_id="proj_p2_thread")
    proj_dir = tmp_path / "proj_p2_thread"
    tests_dir = proj_dir / "backend" / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_dummy.py").write_text("def test_x(): assert True\n", encoding="utf-8")

    monkeypatch.setattr("backend.app.implementation.service.resolve_project_dir", lambda _p: proj_dir)
    monkeypatch.setattr(ProjectStorage, "save", staticmethod(lambda _p: None))

    to_thread_calls = []
    real_to_thread = asyncio.to_thread

    async def spy_to_thread(fn, *args, **kwargs):
        to_thread_calls.append(getattr(fn, "__name__", str(fn)))
        return await real_to_thread(fn, *args, **kwargs)

    service = TaskImplementationService(provider=BuiltinProvider())
    fake_proposal = ImplementationProposal(
        summary="Add health file",
        changes=[FileOperation(path="backend/app/ok.py", operation="create", content="X = 1\n")],
    )

    with (
        patch.object(service.comm_manager, "request_implementation", return_value=fake_proposal),
        patch.object(
            service.comm_manager,
            "request_review",
            return_value=ReviewResult(approved=True, summary="Looks good"),
        ),
        patch("backend.app.implementation.service.asyncio.to_thread", side_effect=spy_to_thread),
    ):
        result = await service.implement_task(proj, "t1")

    assert "run_safe_validation" in to_thread_calls
    assert "run_safe_tests" in to_thread_calls
    assert result.test_result is not None
    assert result.test_result.status == "blocked"


# ---------------------------------------------------------------------------
# 4. status="blocked" when code execution is disabled
# ---------------------------------------------------------------------------

def test_run_safe_tests_returns_blocked_when_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_ALLOW_CODE_EXEC", "false")
    tests_dir = tmp_path / "backend" / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_sample.py").write_text("def test_x(): assert True\n", encoding="utf-8")

    res = run_safe_tests(tmp_path)
    assert res.status == "blocked"
    assert res.tests_total == 0


@pytest.mark.asyncio
async def test_implement_task_handles_blocked_status_without_repair(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_ALLOW_CODE_EXEC", "false")
    proj = _make_project(tmp_path, project_id="proj_p2_blocked")
    proj_dir = tmp_path / "proj_p2_blocked"
    tests_dir = proj_dir / "backend" / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_sample.py").write_text("def test_x(): assert True\n", encoding="utf-8")

    monkeypatch.setattr("backend.app.implementation.service.resolve_project_dir", lambda _p: proj_dir)
    monkeypatch.setattr(ProjectStorage, "save", staticmethod(lambda _p: None))

    service = TaskImplementationService(provider=BuiltinProvider())
    fake_proposal = ImplementationProposal(
        summary="Add ok.py",
        changes=[FileOperation(path="backend/app/ok.py", operation="create", content="VAL = 42\n")],
    )

    with (
        patch.object(service.comm_manager, "request_implementation", return_value=fake_proposal),
        patch.object(
            service.comm_manager,
            "request_review",
            return_value=ReviewResult(approved=True, summary="Approved"),
        ),
        patch.object(service.comm_manager, "request_repair") as mock_repair,
    ):
        result = await service.implement_task(proj, "t1")

    mock_repair.assert_not_called()
    assert result.verified is False
    assert result.status == "success"
    assert proj.blueprint.development_tasks[0].status == "completed"
    assert result.test_result is not None
    assert result.test_result.status == "blocked"
    assert any("disabled" in entry.message.lower() for entry in result.mission_logs)


@pytest.mark.asyncio
async def test_implement_task_blocked_with_failed_validation_marks_task_failed(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_ALLOW_CODE_EXEC", "false")
    proj = _make_project(tmp_path, project_id="proj_p2_blocked_fail")
    proj_dir = tmp_path / "proj_p2_blocked_fail"
    tests_dir = proj_dir / "backend" / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_sample.py").write_text("def test_x(): assert True\n", encoding="utf-8")

    monkeypatch.setattr("backend.app.implementation.service.resolve_project_dir", lambda _p: proj_dir)
    monkeypatch.setattr(ProjectStorage, "save", staticmethod(lambda _p: None))

    service = TaskImplementationService(provider=BuiltinProvider())
    bad_proposal = ImplementationProposal(
        summary="Add broken.py",
        changes=[FileOperation(path="backend/app/broken.py", operation="create", content="def broken(:\n")],
    )

    with (
        patch.object(service.comm_manager, "request_implementation", return_value=bad_proposal),
        patch.object(
            service.comm_manager,
            "request_review",
            return_value=ReviewResult(approved=True, summary="Approved"),
        ),
        patch.object(service.comm_manager, "request_repair") as mock_repair,
    ):
        result = await service.implement_task(proj, "t1")

    mock_repair.assert_not_called()
    assert result.verified is False
    assert result.status == "failed"
    assert proj.blueprint.development_tasks[0].status == "failed"
    assert result.test_result is not None
    assert result.test_result.status == "blocked"
