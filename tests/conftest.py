"""Shared pytest fixtures ensuring tests never write to real repo data/generated_projects."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.app import events, scaffolder, storage
from backend.app.agents import orchestrator as agents_orchestrator
from backend.app.delivery import service as delivery_service
from backend.app.deployment import service as deployment_service
from backend.app.git import service as git_service
from backend.app.implementation import service as implementation_service
from backend.app.mission import service as mission_service
from backend.app.routes import health as health_route
from backend.app.routes import privacy as privacy_route
from backend.app.routes import projects as projects_route


@pytest.fixture(autouse=True)
def isolate_filesystem_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Redirects generated projects, project storage, delivery packages, and events to tmp_path."""
    gen_dir = tmp_path / "generated_projects"
    data_dir = tmp_path / "data"
    dist_dir = tmp_path / "dist_packages"
    gen_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    dist_dir.mkdir(parents=True, exist_ok=True)

    for mod in (
        scaffolder,
        agents_orchestrator,
        delivery_service,
        deployment_service,
        git_service,
        implementation_service,
        mission_service,
        privacy_route,
        projects_route,
    ):
        monkeypatch.setattr(mod, "GENERATED_BASE_DIR", gen_dir)

    monkeypatch.setattr(storage, "DATA_DIR", data_dir)
    monkeypatch.setattr(storage, "PROJECTS_FILE", data_dir / "projects.json")
    monkeypatch.setattr(health_route, "DATA_DIR", data_dir)
    monkeypatch.setattr(health_route, "PROJECTS_FILE", data_dir / "projects.json")

    monkeypatch.setattr(delivery_service, "DIST_PACKAGES_DIR", dist_dir)
    monkeypatch.setattr(privacy_route, "DIST_PACKAGES_DIR", dist_dir)

    monkeypatch.setattr(events, "SIRENS_DIR", data_dir / "sirens")
    monkeypatch.setattr(events, "EVENTS_DIR", data_dir / "events")
    monkeypatch.setenv("ROGERS_DATA_DIR", str(data_dir))
    yield
