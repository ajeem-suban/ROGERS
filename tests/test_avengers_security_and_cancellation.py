"""Phase 1 regression tests: Avengers ownership/auth isolation and authoritative cancellation."""

import asyncio
from typing import Any, Dict, Optional
import pytest
from fastapi.testclient import TestClient

from backend.app.avengers.contracts import AvengersRunRequest
from backend.app.avengers.orchestrator import SteveRogersOrchestrator
from backend.app.implementation.models import FailureAnalysis, ImplementationProposal
from backend.app.main import app
from backend.app.models import Architecture, Blueprint, Project, TechStack
from backend.app.providers.base import AIProvider
from backend.app.security.models import UserProfile
from backend.app.security.stores import SessionStore, UserStore
from backend.app.storage import ProjectStorage


def _create_user_and_cookies(email: str, name: str):
    user = UserStore.upsert_google_user(google_sub=f"sub-{name}", email=email, display_name=name, picture_url=None)
    raw_session, raw_csrf, _ = SessionStore.create_session(user.id)
    return user, {"rogers_session": raw_session}, {"x-csrf-token": raw_csrf}


def test_avengers_routes_enforce_ownership_and_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")

    owner, owner_cookies, owner_csrf = _create_user_and_cookies("owner@example.com", "owner")
    other, other_cookies, other_csrf = _create_user_and_cookies("other@example.com", "other")

    private_proj = Project(
        id="priv-av-1",
        owner_user_id=owner.id,
        name="PrivateProj",
        idea="Private app",
    )
    public_proj = Project(
        id="pub-av-1",
        owner_user_id=None,
        name="PublicProj",
        idea="Public app",
    )
    ProjectStorage.save(private_proj)
    ProjectStorage.save(public_proj)

    client = TestClient(app, client=("127.0.0.1", 50000))

    # 1. Unauthenticated access to private project MUST return 401 across all Avengers endpoints
    assert client.get(f"/api/projects/{private_proj.id}/avengers/status").status_code == 401
    assert client.post(f"/api/projects/{private_proj.id}/avengers/run", json={}).status_code == 401
    assert client.post(
        f"/api/projects/{private_proj.id}/avengers/approve",
        json={"step_id": "s1", "approved": True},
    ).status_code == 401
    assert client.post(f"/api/projects/{private_proj.id}/avengers/cancel").status_code == 401
    assert client.get(f"/api/projects/{private_proj.id}/events").status_code == 401

    # 2. Cross-user access MUST be rejected (404 per ROGERS isolation convention)
    assert client.get(f"/api/projects/{private_proj.id}/avengers/status", cookies=other_cookies).status_code == 404
    assert (
        client.post(
            f"/api/projects/{private_proj.id}/avengers/cancel",
            cookies=other_cookies,
            headers=other_csrf,
        ).status_code
        == 404
    )

    # 3. Owner without CSRF fails on mutating endpoint, succeeds with CSRF
    assert client.post(f"/api/projects/{private_proj.id}/avengers/cancel", cookies=owner_cookies).status_code == 403
    assert client.get(f"/api/projects/{private_proj.id}/avengers/status", cookies=owner_cookies).status_code == 200
    assert (
        client.post(
            f"/api/projects/{private_proj.id}/avengers/cancel",
            cookies=owner_cookies,
            headers=owner_csrf,
        ).status_code
        == 200
    )

    # 4. Non-private project allowed when auth is optional
    assert client.get(f"/api/projects/{public_proj.id}/avengers/status").status_code == 200
    assert client.get("/api/avengers/roster").status_code == 200


class SlowCancellingProvider(AIProvider):
    def __init__(self, project_to_cancel: Project):
        self.project_to_cancel = project_to_cancel
        self.impl_called = False

    @property
    def name(self) -> str:
        return "SlowCancellingProvider"

    async def generate_blueprint(self, project_name: str, project_idea: str) -> Blueprint:
        await asyncio.sleep(0.05)
        # Trigger cancellation while Tony is running
        SteveRogersOrchestrator.cancel_workflow(self.project_to_cancel)
        return Blueprint(
            summary="Slow",
            requirements=["r1"],
            tech_stack=TechStack(frontend="React", backend="FastAPI", database="SQLite", ai="Mock"),
            architecture=Architecture(description="Desc", components=["api"]),
            development_tasks=[],
            next_steps=[],
        )

    async def generate_task_implementation(self, *args, **kwargs) -> ImplementationProposal:
        self.impl_called = True
        return ImplementationProposal(summary="Should not run", changes=[])

    async def analyze_failure(self, *args, **kwargs) -> FailureAnalysis:
        raise NotImplementedError

    async def generate_repair(self, *args, **kwargs) -> ImplementationProposal:
        raise NotImplementedError


@pytest.mark.asyncio
async def test_active_cancellation_interrupts_workflow_and_isolates_projects(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    proj_a = Project(id="cancel-a", name="CancelA", idea="Build app A")
    proj_b = Project(id="cancel-b", name="CancelB", idea="Build app B")
    ProjectStorage.save(proj_a)
    ProjectStorage.save(proj_b)

    provider = SlowCancellingProvider(proj_a)
    orch = SteveRogersOrchestrator(override_provider=provider)
    state_a = await orch.run_workflow(proj_a, AvengersRunRequest(task_type="full_lifecycle"))

    assert state_a.cancelled is True
    assert state_a.status == "BLOCKED"
    assert provider.impl_called is False  # Bruce was never scheduled after cancellation
    assert "cancel-a" not in SteveRogersOrchestrator._active_cancellations

    # Repeated cancellation is idempotent
    state_a_2 = SteveRogersOrchestrator.cancel_workflow(proj_a)
    assert state_a_2.cancelled is True
    assert state_a_2.status == "BLOCKED"

    # Project B is completely unaffected
    state_b = SteveRogersOrchestrator.get_state(proj_b)
    assert state_b.cancelled is False
