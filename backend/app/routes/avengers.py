"""API routes for ROGERS 2.0 Avengers Multi-Agent Engineering System."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from ..avengers.contracts import (
    AVENGERS_ROSTER,
    AvengersApprovalRequest,
    AvengersRunRequest,
)
from ..avengers.orchestrator import SteveRogersOrchestrator
from ..security.dependencies import get_optional_user, verify_optional_csrf
from ..security.models import UserProfile
from ..storage import ProjectStorage

router = APIRouter(tags=["Avengers Multi-Agent System"])


def _get_owned_project(project_id: str, user: Optional[UserProfile]):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if user and project.owner_user_id and project.owner_user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this project.")
    return project


@router.get("/api/avengers/roster")
async def get_avengers_roster():
    """Returns the six Avengers engineering agent specifications, roles, colors, and permissions."""
    return {
        "agents": [spec.model_dump() for spec in AVENGERS_ROSTER.values()],
    }


@router.get("/api/projects/{project_id}/avengers/status")
async def get_avengers_status(
    project_id: str,
    user: Optional[UserProfile] = Depends(get_optional_user),
):
    """Returns the live ROGERS 2.0 Avengers orchestration state for a project."""
    project = _get_owned_project(project_id, user)
    state = SteveRogersOrchestrator.get_state(project)
    return state.model_dump()


@router.post("/api/projects/{project_id}/avengers/run")
async def run_avengers_workflow(
    project_id: str,
    payload: AvengersRunRequest,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
):
    """Executes the dependency-aware six-agent Avengers engineering workflow."""
    project = _get_owned_project(project_id, user)
    orchestrator = SteveRogersOrchestrator()
    state = await orchestrator.run_workflow(project, payload)
    return state.model_dump()


@router.post("/api/projects/{project_id}/avengers/approve")
async def approve_avengers_step(
    project_id: str,
    payload: AvengersApprovalRequest,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
):
    """Processes a human approval or rejection for a gated Avengers step."""
    project = _get_owned_project(project_id, user)
    state = SteveRogersOrchestrator.process_approval(project, payload)
    return state.model_dump()


@router.post("/api/projects/{project_id}/avengers/cancel")
async def cancel_avengers_workflow(
    project_id: str,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
):
    """Cancels an active Avengers workflow for a project."""
    project = _get_owned_project(project_id, user)
    state = SteveRogersOrchestrator.cancel_workflow(project)
    return state.model_dump()
