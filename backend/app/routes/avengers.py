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
from ..delivery.support import BugReportRequest, handle_post_delivery_bug
from ..security.audit import log_security_event
from ..security.dependencies import get_optional_user, verify_optional_csrf
from ..security.models import UserProfile
from ..storage import ProjectStorage

router = APIRouter(tags=["Avengers Multi-Agent System"])


def _get_owned_project(project_id: str, user: Optional[UserProfile]):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if user is not None:
        if project.owner_user_id != user.id:
            log_security_event(
                "project_access_denied",
                user_id=user.id,
                outcome="blocked",
                detail=f"Attempted Avengers access to project '{project_id}' owned by another user.",
            )
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    elif project.owner_user_id is not None:
        log_security_event(
            "project_access_denied",
            outcome="blocked",
            detail=f"Unauthenticated Avengers access attempt to private project '{project_id}'.",
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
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


@router.get("/api/projects/{project_id}/support/bugs")
async def list_bug_reports(
    project_id: str,
    user: Optional[UserProfile] = Depends(get_optional_user),
):
    """Lists sanitized post-delivery bug reports for a project."""
    project = _get_owned_project(project_id, user)
    return {"project_id": project.id, "bug_reports": project.bug_reports}


@router.post("/api/projects/{project_id}/support/bugs")
async def submit_bug_report(
    project_id: str,
    payload: BugReportRequest,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
):
    """Submits a post-delivery bug report, triages with Steve, and produces a versioned repair ZIP."""
    project = _get_owned_project(project_id, user)
    record = await handle_post_delivery_bug(project, payload)
    return record
