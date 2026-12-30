"""Phase 3 security regression tests (one or more tests per finding)."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import app
from backend.app.models import Project
from backend.app.scaffolder import resolve_project_dir


def test_f3_anonymous_same_name_projects_use_distinct_directories():
    p1 = Project(id="11111111-1111-1111-1111-111111111111", name="My App", idea="a", owner_user_id=None)
    p2 = Project(id="22222222-2222-2222-2222-222222222222", name="My App", idea="b", owner_user_id=None)

    d1 = resolve_project_dir(p1)
    d2 = resolve_project_dir(p2)

    assert d1 != d2
    assert d1.name == "my-app-11111111-1111-1111-1111-111111111111"
    assert d2.name == "my-app-22222222-2222-2222-2222-222222222222"


@pytest.mark.asyncio
async def test_f1_non_loopback_rejected_when_auth_disabled_ignoring_xff(monkeypatch):
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")
    transport = ASGITransport(app=app, client=("203.0.113.10", 54321))
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/projects", headers={"X-Forwarded-For": "127.0.0.1"})
        assert res.status_code == 403
        res_post = await ac.post(
            "/api/projects",
            headers={"X-Forwarded-For": "127.0.0.1"},
            json={"name": "External", "idea": "Should be blocked"},
        )
        assert res_post.status_code == 403


@pytest.mark.asyncio
async def test_f1_loopback_allowed_when_auth_disabled(monkeypatch):
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")
    transport = ASGITransport(app=app, client=("127.0.0.1", 54321))
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/projects")
        assert res.status_code == 200


def test_f2_unused_vercel_provider_removed():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    vp_path = root / "backend" / "app" / "deployment" / "providers" / "vercel_provider.py"
    reg_text = (root / "backend" / "app" / "deployment" / "registry.py").read_text(encoding="utf-8")
    assert not vp_path.exists()
    assert "VercelProvider" not in reg_text
    assert "vercel_provider" not in reg_text


@pytest.mark.asyncio
async def test_f6_provider_configuration_error_returns_503_safe_message(monkeypatch):
    from backend.app.providers.factory import ProviderConfigurationError, get_ai_provider
    from backend.app.providers.resolver import ProviderConfigurationError as ResolverPCE

    assert ResolverPCE is ProviderConfigurationError

    monkeypatch.setenv("ROGERS_AI_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ProviderConfigurationError, match="GROQ_API_KEY"):
        get_ai_provider()

    fake_secret = "gsk_supersecret1234567890"
    from unittest.mock import patch

    transport = ASGITransport(app=app, client=("127.0.0.1", 54321))
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        with patch(
            "backend.app.routes.projects.ProjectStorage.get_all",
            side_effect=ProviderConfigurationError(f"Missing key for provider; token={fake_secret}"),
        ):
            res = await ac.get("/api/projects")
    assert res.status_code == 503
    assert fake_secret not in res.text
    assert "Missing key for provider" in res.json()["detail"]


def test_f8_delivery_zip_blocks_secret_content_without_leaking_value(tmp_path, monkeypatch):
    from backend.app.delivery import service as delivery_service
    from backend.app.models import Architecture, Blueprint, DevelopmentTask, TechStack

    fake_token = "ghp_" + "A" * 36
    proj_dir = tmp_path / "gen" / "zip-sec-proj"
    (proj_dir / "backend").mkdir(parents=True)
    (proj_dir / "backend" / "config.py").write_text(f'TOKEN = "{fake_token}"\n', encoding="utf-8")

    bp = Blueprint(
        summary="Test",
        requirements=["R1"],
        tech_stack=TechStack(backend="FastAPI", frontend="React", database="SQLite", ai="Builtin"),
        architecture=Architecture(description="Arch", components=["API"]),
        development_tasks=[
            DevelopmentTask(id="t1", title="T1", description="D1", priority="high", status="verified")
        ],
        next_steps=[],
    )
    proj = Project(id="proj-zip-sec", name="Zip Sec", idea="test", blueprint=bp)
    monkeypatch.setattr(delivery_service, "resolve_project_dir", lambda _p: proj_dir)
    monkeypatch.setattr(delivery_service, "GENERATED_BASE_DIR", tmp_path / "gen")
    monkeypatch.setattr(delivery_service, "DIST_PACKAGES_DIR", tmp_path / "dist")

    with pytest.raises(delivery_service.PackagingError) as exc_info:
        delivery_service.create_delivery_package(proj)

    msg = str(exc_info.value)
    assert "backend/config.py" in msg
    assert fake_token not in msg
    # Partial ZIP must be deleted
    assert list((tmp_path / "dist").rglob("*.zip")) == []


def test_f5_delivery_security_audit_defaults_false_without_evidence():
    from backend.app.delivery.service import _derive_security_audit

    proj = Project(id="proj-no-evidence", name="No Evidence", idea="test")
    audit = _derive_security_audit(proj)["checks"]
    assert audit["project_root_locked"] is False
    assert audit["path_traversal_blocked"] is False
    assert audit["git_access_blocked"] is False
    assert audit["snapshot_protection_active"] is False
    assert audit["shell_execution_blocked"] is False
    assert audit["write_target_validated"] is False


def test_f7_run_safe_validation_passes_sanitized_env(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import patch
    from backend.app.implementation.service import run_safe_validation

    monkeypatch.setenv("ROGERS_MASTER_KEY", "fake-secret-for-f7")
    monkeypatch.setenv("UNLISTED_SECRET_VAR", "fake-unlisted-for-f7")
    backend_dir = tmp_path / "backend"
    backend_dir.mkdir(parents=True)

    captured = {}

    def fake_run(cmd, **kwargs):
        captured["env"] = kwargs.get("env")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with patch("backend.app.implementation.service.subprocess.run", side_effect=fake_run):
        res = run_safe_validation(tmp_path)

    assert res.status == "passed"
    assert captured["env"] is not None
    assert "ROGERS_MASTER_KEY" not in captured["env"]
    assert "UNLISTED_SECRET_VAR" not in captured["env"]


@pytest.mark.asyncio
async def test_f4_project_op_guard_returns_409_when_busy():
    from fastapi import HTTPException
    from backend.app.routes.projects import _project_op_guard

    pid = "proj-f4-busy"
    async with _project_op_guard(pid):
        with pytest.raises(HTTPException) as exc_info:
            async with _project_op_guard(pid):
                pass
    assert exc_info.value.status_code == 409


def test_f4_storage_update_preserves_newer_concurrent_changes(tmp_path, monkeypatch):
    from backend.app import storage as st

    monkeypatch.setattr(st, "DATA_DIR", tmp_path)
    monkeypatch.setattr(st, "PROJECTS_FILE", tmp_path / "projects.json")

    orig = Project(id="proj-f4-upd", name="Original", idea="idea1")
    st.ProjectStorage.save(orig)

    # Simulate another request updating name before our update runs
    newer = st.ProjectStorage.get_by_id("proj-f4-upd")
    assert newer is not None
    newer.name = "Updated By Other Request"
    st.ProjectStorage.save(newer)

    # Our targeted update should preserve the newer name while updating status
    updated = st.ProjectStorage.update("proj-f4-upd", lambda p: setattr(p, "status", "completed"))
    assert updated is not None
    assert updated.name == "Updated By Other Request"
    assert updated.status == "completed"


@pytest.mark.asyncio
async def test_git_push_disabled_by_default_returns_403_before_git(monkeypatch):
    from unittest.mock import patch

    monkeypatch.delenv("ROGERS_ALLOW_GIT_PUSH", raising=False)
    monkeypatch.setenv("ROGERS_ENV", "development")
    transport = ASGITransport(app=app, client=("127.0.0.1", 54321))
    with patch("backend.app.routes.projects.GitService.push_to_remote") as mock_push:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post("/api/projects/any-id/git/push")
    assert res.status_code == 403
    assert "ROGERS_ALLOW_GIT_PUSH" in res.json()["detail"]
    mock_push.assert_not_called()


@pytest.mark.asyncio
async def test_git_push_disabled_in_production_returns_403(monkeypatch):
    from unittest.mock import patch

    monkeypatch.setenv("ROGERS_ALLOW_GIT_PUSH", "true")
    monkeypatch.setenv("ROGERS_ENV", "production")
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")
    transport = ASGITransport(app=app, client=("127.0.0.1", 54321))
    with patch("backend.app.routes.projects.GitService.push_to_remote") as mock_push:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post("/api/projects/any-id/git/push")
    assert res.status_code == 403
    mock_push.assert_not_called()


def test_run_git_command_sets_git_terminal_prompt_zero(tmp_path):
    from types import SimpleNamespace
    from unittest.mock import patch
    from backend.app.git.service import run_git_command

    captured = {}

    def fake_run(cmd, **kwargs):
        captured["env"] = kwargs.get("env")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with (
        patch("backend.app.git.service.is_git_installed", return_value=True),
        patch("backend.app.git.service.subprocess.run", side_effect=fake_run),
    ):
        run_git_command(tmp_path, ["status"])

    assert captured["env"] is not None
    assert captured["env"]["GIT_TERMINAL_PROMPT"] == "0"


def test_detector_uses_real_techstack_fields(tmp_path):
    from backend.app.deployment.detector import StackDetector
    from backend.app.models import Architecture, Blueprint, TechStack

    bp_py = Blueprint(
        summary="Py app",
        requirements=[],
        tech_stack=TechStack(backend="FastAPI", frontend="React", database="SQLite", ai="Builtin"),
        architecture=Architecture(description="Arch", components=["API"]),
        development_tasks=[],
        next_steps=[],
    )
    det_py = StackDetector.detect(tmp_path, bp_py)
    assert det_py.language == "python"
    assert det_py.framework == "fastapi"

    bp_node = Blueprint(
        summary="Node app",
        requirements=[],
        tech_stack=TechStack(backend="Node.js Express (TypeScript)", frontend="React", database="Postgres", ai="None"),
        architecture=Architecture(description="Arch", components=["Web"]),
        development_tasks=[],
        next_steps=[],
    )
    det_node = StackDetector.detect(tmp_path, bp_node)
    assert det_node.language == "typescript"
    assert det_node.framework == "react"
