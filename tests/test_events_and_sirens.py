from __future__ import annotations

import pytest
from httpx import AsyncClient, ASGITransport

from backend.app.main import app
from backend.app.events import MissionEventBus, RedSirenStore
from backend.app.models import Project
from backend.app.storage import ProjectStorage


def test_red_siren_cannot_resolve_without_validation(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.events.SIRENS_DIR", tmp_path / "sirens")
    issue = RedSirenStore.record_issue(
        project_id="proj-siren-1",
        title="SQL injection risk",
        description="Unsanitized query parameter",
        severity="CRITICAL",
        affected_component="app/db.py",
    )
    assert issue.status == "DETECTED"

    with pytest.raises(ValueError, match="without passing validation"):
        RedSirenStore.update_issue("proj-siren-1", issue.id, status="RESOLVED", validation_passed=False)

    resolved = RedSirenStore.update_issue(
        "proj-siren-1",
        issue.id,
        status="RESOLVED",
        validation_result="passed",
        validation_passed=True,
    )
    assert resolved is not None
    assert resolved.status == "RESOLVED"
    assert resolved.resolved_at is not None


@pytest.mark.asyncio
async def test_events_poll_and_issues_routes(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.events.SIRENS_DIR", tmp_path / "sirens")
    monkeypatch.setattr("backend.app.storage.PROJECTS_FILE", tmp_path / "projects.json")

    project = Project(id="proj-sse-1", name="Test Mission", idea="Build a test app")
    ProjectStorage.save(project)

    MissionEventBus.clear_project(project.id)
    MissionEventBus.emit(project.id, "stage_started", "Research started.", stage="research")
    RedSirenStore.record_issue(
        project_id=project.id,
        title="Failing unit test",
        description="AssertionError in test_auth",
        severity="HIGH",
        affected_component="tests/test_auth.py",
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        ev_res = await client.get(f"/api/projects/{project.id}/events/poll?after_seq=0")
        assert ev_res.status_code == 200
        events = ev_res.json()
        assert len(events) >= 2
        assert events[0]["event_type"] == "stage_started"

        iss_res = await client.get(f"/api/projects/{project.id}/issues")
        assert iss_res.status_code == 200
        issues = iss_res.json()
        assert len(issues) == 1
        assert issues[0]["status"] == "DETECTED"
        assert issues[0]["severity"] == "HIGH"


def test_events_persist_to_disk_across_memory_reload(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.events.EVENTS_DIR", tmp_path / "events")
    project_id = "proj-durable-events"
    MissionEventBus.clear_project(project_id)

    ev1 = MissionEventBus.emit(project_id, "stage_started", "Stage 1 started", stage="research")
    ev2 = MissionEventBus.emit(project_id, "stage_completed", "Stage 1 done", stage="research")
    assert ev1.seq == 1
    assert ev2.seq == 2

    # Simulate process restart by clearing in-memory cache without deleting disk file
    MissionEventBus._events.pop(project_id, None)
    MissionEventBus._seq.pop(project_id, None)

    reloaded = MissionEventBus.get_events(project_id, after_seq=0)
    assert len(reloaded) == 2
    assert reloaded[0].message == "Stage 1 started"
    assert reloaded[1].seq == 2

    # Next emitted event continues sequence monotonically
    ev3 = MissionEventBus.emit(project_id, "stage_started", "Stage 2 started", stage="requirements")
    assert ev3.seq == 3
