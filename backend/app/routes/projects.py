import asyncio
from contextlib import asynccontextmanager
import ipaddress
import os
import uuid
from typing import List, Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse, StreamingResponse

from ..models import (
    Project, 
    ProjectCreate, 
    BlueprintResponse, 
    StageData, 
    StageActionPayload,
    ScaffoldResponse
)
from ..implementation.models import TaskImplementationResult
from ..implementation.service import (
    TaskImplementationService, 
    PathSecurityError, 
    TaskImplementationError, 
    restore_snapshot,
    run_safe_validation,
    run_safe_tests,
)
from ..events import MissionEventBus, MissionEvent, RedSirenStore, RedSirenIssue
from ..scaffolder import resolve_project_dir
from ..delivery.models import DeliveryPackageMetadata, MissionReport
from ..delivery.service import (
    create_delivery_package, 
    generate_mission_report, 
    PackagingError
)
from ..git.models import (
    GitStatusResponse,
    GitDiffResponse,
    GitInitRequest,
    GitCommitRequest,
    GitCommitResponse,
    GitRemoteAddRequest,
    GitPushRequest,
    GitPushResponse,
    PublishingHistoryEntry,
    RemoteConfig,
)
from ..git.service import GitService, GitSecurityError, GitExecutionError
from ..mission.models import (
    ExecutionPlan,
    MissionState,
    MissionExecutionReport,
    MissionActionRequest
)
from ..mission.service import MissionOrchestrator, MissionOrchestratorError
from ..agents.models import (
    ParallelExecutionPlan,
    ParallelMissionState,
    ParallelMissionReport,
    ParallelMissionActionRequest
)
from ..agents.orchestrator import MultiAgentOrchestrator, MultiAgentOrchestratorError
from ..deployment.models import (
    ProjectStackDetection,
    DeploymentReadinessReport,
    DeploymentPlan,
    DeploymentRecord,
    DeploymentState,
    DeploymentPlanRequest,
    ApprovePlanRequest,
    DeployActionRequest,
    RollbackRequest
)
from ..deployment.service import DeploymentService, DeploymentExecutionError
from ..ai.communication_manager import ROGERSAICommunicationManager
from ..ai.models import AITeamConfig
from ..storage import ProjectStorage
from ..security.audit import log_security_event
from ..security.dependencies import _is_auth_required_for_projects, get_optional_user, verify_optional_csrf
from ..security.models import UserProfile
from ..orchestrator import BlueprintOrchestrator, OrchestratorError
from ..scaffolder import ProjectScaffolder, GENERATED_BASE_DIR, resolve_project_dir, slugify


_PROJECT_OP_LOCKS: dict[str, asyncio.Lock] = {}


@asynccontextmanager
async def _project_op_guard(project_id: str):
    """Per-project mutual exclusion guard returning HTTP 409 when another op is active."""
    lock = _PROJECT_OP_LOCKS.setdefault(project_id, asyncio.Lock())
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Another operation is already running on project '{project_id}'.",
        )
    await lock.acquire()
    try:
        yield
    finally:
        lock.release()


def _is_loopback_client(request: Request) -> bool:
    """Checks the direct socket peer IP only (never trusts X-Forwarded-For)."""
    host = (request.client.host if request.client else "").strip()
    if not host:
        return False
    host_no_zone = host.split("%", 1)[0]
    try:
        return ipaddress.ip_address(host_no_zone).is_loopback
    except ValueError:
        return False


def enforce_project_isolation(
    request: Request,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
) -> None:
    """Enforces loopback-only anonymous access, per-user ownership, and CSRF on /api/projects."""
    if not _is_auth_required_for_projects() and not _is_loopback_client(request):
        log_security_event(
            "non_loopback_anon_denied",
            user_id=user.id if user else None,
            outcome="blocked",
            detail=f"Rejected non-loopback request while ROGERS_REQUIRE_AUTH=false on {request.url.path}",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authentication is disabled; /api/projects is restricted to loopback clients only.",
        )

    project_id = request.path_params.get("project_id")
    if not project_id:
        return
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        return
    if user is not None:
        if project.owner_user_id != user.id:
            log_security_event(
                "project_access_denied",
                user_id=user.id,
                outcome="blocked",
                detail=f"Attempted access to project '{project_id}' owned by another user.",
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Project '{project_id}' not found.",
            )
    elif project.owner_user_id is not None:
        log_security_event(
            "project_access_denied",
            outcome="blocked",
            detail=f"Unauthenticated access attempt to private project '{project_id}'.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )


router = APIRouter(
    prefix="/api/projects",
    tags=["projects"],
    dependencies=[Depends(enforce_project_isolation)],
)


@router.post("", response_model=Project, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    user: Optional[UserProfile] = Depends(get_optional_user),
):
    name = payload.name.strip()
    idea = payload.idea.strip()

    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Project name cannot be empty.")
    if not idea:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Project idea cannot be empty.")

    project = Project(
        id=str(uuid.uuid4()),
        owner_user_id=user.id if user else None,
        name=name,
        idea=idea,
        status="created"
    )
    # Initialize default 5 stages
    orchestrator = BlueprintOrchestrator()
    orchestrator.initialize_project_stages(project)
    ProjectStorage.save(project)
    return project


@router.get("", response_model=List[Project])
async def list_projects(user: Optional[UserProfile] = Depends(get_optional_user)):
    owner_id = user.id if user else None
    return [p for p in ProjectStorage.get_all() if p.owner_user_id == owner_id]


@router.get("/{project_id}", response_model=Project)
async def get_project(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return project


# Slice 1 compatibility endpoint
@router.post("/{project_id}/blueprint", response_model=BlueprintResponse)
async def generate_blueprint(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    orchestrator = BlueprintOrchestrator()
    try:
        blueprint = await orchestrator.generate_project_blueprint(project)
        return BlueprintResponse(
            project_id=project.id,
            status=project.status,
            blueprint=blueprint
        )
    except OrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


# Slice 2 Multi-Stage Endpoints
@router.post("/{project_id}/stages/{stage_name}/run", response_model=StageData)
async def run_stage(project_id: str, stage_name: str, payload: Optional[StageActionPayload] = None):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    guidance = payload.guidance if payload else None
    orchestrator = BlueprintOrchestrator()
    try:
        stage = await orchestrator.run_stage(project, stage_name, guidance=guidance, auto_approve=False)
        return stage
    except OrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{project_id}/stages/{stage_name}/approve", response_model=StageData)
async def approve_stage(project_id: str, stage_name: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    orchestrator = BlueprintOrchestrator()
    try:
        stage = await orchestrator.approve_stage(project, stage_name, advance=True)
        return stage
    except OrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{project_id}/stages/{stage_name}/modify", response_model=StageData)
async def modify_stage(project_id: str, stage_name: str, payload: StageActionPayload):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    if not payload.modifications:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Modifications payload is required.")

    orchestrator = BlueprintOrchestrator()
    try:
        stage = await orchestrator.modify_stage(project, stage_name, payload.modifications)
        return stage
    except OrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{project_id}/run-all", response_model=Project)
async def run_all_stages(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    orchestrator = BlueprintOrchestrator()
    try:
        updated_project = await orchestrator.run_all_stages(project)
        return updated_project
    except OrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{project_id}/scaffold", response_model=ScaffoldResponse)
async def scaffold_project(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    if not project.blueprint:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Project must have an approved blueprint before scaffolding can be generated."
        )

    try:
        project_dir, files = ProjectScaffolder.scaffold(project)
        return ScaffoldResponse(
            project_id=project.id,
            project_dir=project_dir,
            files_created=files,
            message=f"Successfully generated {len(files)} files in {project_dir}"
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: str):
    async with _project_op_guard(project_id):
        deleted = ProjectStorage.delete(project_id)
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
        return None


@router.post("/{project_id}/tasks/{task_id}/implement", response_model=TaskImplementationResult)
async def implement_task(project_id: str, task_id: str):
    from ..ai.checkpointing import TaskExecutionGuard

    async with _project_op_guard(project_id):
        project = ProjectStorage.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

        if not TaskExecutionGuard.acquire(project.id, task_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Task '{task_id}' is already executing.",
            )
        service = TaskImplementationService()
        try:
            result = await service.implement_task(project, task_id)
            return result
        except PathSecurityError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        except TaskImplementationError as e:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
        finally:
            TaskExecutionGuard.release(project.id, task_id)


def _find_project_task(project: Project, task_id: str):
    if project.blueprint and project.blueprint.development_tasks:
        for t in project.blueprint.development_tasks:
            if t.id == task_id or t.title.lower() == task_id.lower():
                return t
    return None


@router.get("/{project_id}/tasks/{task_id}/checkpoint")
async def get_task_checkpoint(project_id: str, task_id: str):
    """Returns persisted task checkpoint, state, and sanitized execution history."""
    from ..ai.checkpointing import TaskExecutionGuard

    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    task = _find_project_task(project, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Task '{task_id}' not found.")
    return {
        "project_id": project.id,
        "task_id": task.id,
        "status": task.status,
        "is_running": TaskExecutionGuard.is_running(project.id, task.id or task_id),
        "checkpoint": task.checkpoint,
        "execution_history": task.execution_history[-50:],
        "last_error": (
            (task.checkpoint or {}).get("last_sanitized_error")
            or (
                task.implementation_result.validation.error
                if task.implementation_result and task.implementation_result.validation
                else None
            )
        ),
    }


@router.post("/{project_id}/tasks/{task_id}/resume", response_model=TaskImplementationResult)
async def resume_task(project_id: str, task_id: str):
    """Resumes an interrupted or failed task from its last safe checkpoint without deleting completed files."""
    from datetime import datetime, timezone
    from ..ai.checkpointing import (
        TaskExecutionGuard,
        compute_file_checksums,
        validate_state_transition,
        InvalidStateTransitionError,
    )

    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    task = _find_project_task(project, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Task '{task_id}' not found.")

    if not TaskExecutionGuard.acquire(project.id, task.id or task_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Task '{task_id}' is already executing.")

    now = datetime.now(timezone.utc).isoformat()
    try:
        try:
            task.status = validate_state_transition(task.status, "recovering")
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

        project_dir = resolve_project_dir(project)
        existing_files = list((task.checkpoint or {}).get("generated_files") or [])
        if task.implementation_result and task.implementation_result.files_changed:
            existing_files = list(dict.fromkeys(existing_files + task.implementation_result.files_changed))
        checksums = compute_file_checksums(project_dir, existing_files)

        cp = dict(task.checkpoint or {})
        cp.update(
            {
                "mission_id": project.id,
                "task_id": task.id,
                "execution_id": uuid.uuid4().hex[:12],
                "status": "recovering",
                "current_step": "resuming_from_checkpoint",
                "generated_files": existing_files,
                "file_checksums": checksums,
                "retry_count": int(cp.get("retry_count", 0)) + 1,
                "updated_at": now,
            }
        )
        task.checkpoint = cp
        task.execution_history.append(
            {
                "timestamp": now,
                "event": "task_resumed",
                "status": "recovering",
                "message": f"Resuming from checkpoint with {len(existing_files)} preserved file(s).",
            }
        )
        ProjectStorage.save(project)

        service = TaskImplementationService()
        result = await service.implement_task(project, task.id or task_id)
        return result
    except PathSecurityError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except TaskImplementationError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
    finally:
        TaskExecutionGuard.release(project.id, task.id or task_id)


@router.post("/{project_id}/tasks/{task_id}/retry-step", response_model=TaskImplementationResult)
async def retry_task_step(project_id: str, task_id: str):
    """Retries only the failed step of a task while preserving earlier completed artifacts."""
    return await resume_task(project_id, task_id)


@router.post("/{project_id}/tasks/{task_id}/restart")
async def restart_task(project_id: str, task_id: str, payload: Optional[dict] = None):
    """Resets a task for a fresh run. Requires explicit confirmation (`confirm: true`)."""
    from datetime import datetime, timezone
    from ..ai.checkpointing import TaskExecutionGuard

    if not payload or payload.get("confirm") is not True:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm: true) is required to restart a task.",
        )

    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    task = _find_project_task(project, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Task '{task_id}' not found.")
    if TaskExecutionGuard.is_running(project.id, task.id or task_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot restart a task while it is running.")

    retain_files = bool(payload.get("retain_files", True))
    now = datetime.now(timezone.utc).isoformat()
    task.status = "pending"
    task.checkpoint = {
        "mission_id": project.id,
        "task_id": task.id,
        "execution_id": uuid.uuid4().hex[:12],
        "status": "pending",
        "current_step": "restarted",
        "completed_subtasks": [],
        "pending_subtasks": [],
        "generated_files": (
            list(task.implementation_result.files_changed)
            if retain_files and task.implementation_result
            else []
        ),
        "file_checksums": {},
        "retry_count": 0,
        "last_sanitized_error": None,
        "updated_at": now,
    }
    task.execution_history.append(
        {
            "timestamp": now,
            "event": "task_restarted",
            "status": "pending",
            "message": f"Task restarted by user (retain_files={retain_files}). No project files were deleted.",
        }
    )
    ProjectStorage.save(project)
    return {
        "project_id": project.id,
        "task_id": task.id,
        "status": "pending",
        "retain_files": retain_files,
        "message": "Task reset to pending. Existing project files were preserved.",
    }


@router.post("/{project_id}/tasks/{task_id}/restore")
async def restore_task(project_id: str, task_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    target_task = None
    if project.blueprint and project.blueprint.development_tasks:
        for t in project.blueprint.development_tasks:
            if t.id == task_id or t.title.lower() == task_id.lower():
                target_task = t
                break

    if not target_task or not target_task.implementation_result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No implementation result or snapshot found for this task.")

    snapshot_id = target_task.implementation_result.snapshot_id
    if not snapshot_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No snapshot ID available for restore.")

    project_dir = resolve_project_dir(project)
    success = restore_snapshot(project_dir, snapshot_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to restore snapshot backup.")

    target_task.status = "pending"
    target_task.implementation_result = None
    ProjectStorage.save(project)
    return {"message": "Files successfully restored from snapshot backup.", "status": "restored"}


@router.post("/{project_id}/package", response_model=DeliveryPackageMetadata)
async def package_project(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    try:
        metadata = create_delivery_package(project)
        project.package_metadata = metadata
        ProjectStorage.save(project)
        return metadata
    except PackagingError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to create delivery package: {str(e)}")


@router.get("/{project_id}/package/download")
async def download_package(project_id: str, version: Optional[str] = None):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    selected_meta = project.package_metadata
    if version:
        matched = next((v.package_metadata for v in project.package_versions if v.version == version), None)
        if not matched:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Version '{version}' not found.")
        selected_meta = matched

    if not selected_meta or not selected_meta.package_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="No delivery package exists for this project. Please generate a package first."
        )

    from ..delivery import service as delivery_service

    dist_root = delivery_service.DIST_PACKAGES_DIR.resolve()
    pkg_path = Path(selected_meta.package_path).resolve()
    if not pkg_path.is_relative_to(dist_root):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid delivery package path."
        )
    if not pkg_path.exists() or not pkg_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The delivery package archive file was not found on the server. Please regenerate."
        )

    return FileResponse(
        path=str(pkg_path),
        filename=selected_meta.package_filename,
        media_type="application/zip"
    )


@router.get("/{project_id}/delivery/install-guide")
async def get_project_install_guide(project_id: str, version: Optional[str] = None):
    """Returns the manifest-derived 7-step installation guide for a delivered project."""
    from ..delivery.install_guide import build_installation_guide

    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    resolved_ver = version or (project.package_metadata.version if project.package_metadata else "v1.0.0")
    return build_installation_guide(project, version=resolved_ver)


@router.get("/{project_id}/delivery/versions")
async def list_delivery_versions(project_id: str):
    """Returns versioned delivery history for the project."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return {"project_id": project.id, "versions": [v.model_dump() for v in project.package_versions]}


@router.get("/{project_id}/mission-report", response_model=MissionReport)
async def get_mission_report(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    return generate_mission_report(project, project.package_metadata)


# --- Slice 6: Git & GitHub Integration Endpoints ---

@router.get("/{project_id}/git/status", response_model=GitStatusResponse)
async def get_git_status(project_id: str):
    async with _project_op_guard(project_id):
        project = ProjectStorage.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
        return await asyncio.to_thread(GitService.get_status, project)


@router.post("/{project_id}/git/init", response_model=GitStatusResponse)
async def init_git_repo(project_id: str, payload: Optional[GitInitRequest] = None):
    async with _project_op_guard(project_id):
        project = ProjectStorage.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
        default_branch = payload.default_branch if payload else "main"
        try:
            status_res = await asyncio.to_thread(GitService.init_repo, project, default_branch=default_branch)
            ProjectStorage.update(project_id, lambda latest: setattr(latest, "publishing_history", project.publishing_history))
            return status_res
        except (GitSecurityError, GitExecutionError) as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{project_id}/git/diff", response_model=GitDiffResponse)
async def get_git_diff(project_id: str):
    async with _project_op_guard(project_id):
        project = ProjectStorage.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
        try:
            return await asyncio.to_thread(GitService.get_diff, project)
        except (GitSecurityError, GitExecutionError) as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/git/commit", response_model=GitCommitResponse)
async def commit_git_changes(project_id: str, payload: GitCommitRequest):
    async with _project_op_guard(project_id):
        project = ProjectStorage.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
        try:
            commit_res = await asyncio.to_thread(
                GitService.commit_approved_changes, project, payload.message, payload.approved_files
            )
            ProjectStorage.update(project_id, lambda latest: setattr(latest, "publishing_history", project.publishing_history))
            return commit_res
        except (GitSecurityError, GitExecutionError) as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/git/remote", response_model=RemoteConfig)
async def add_git_remote(project_id: str, payload: GitRemoteAddRequest):
    async with _project_op_guard(project_id):
        project = ProjectStorage.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
        try:
            rem_res = await asyncio.to_thread(GitService.add_remote, project, payload.name, payload.url)
            ProjectStorage.update(project_id, lambda latest: setattr(latest, "publishing_history", project.publishing_history))
            return rem_res
        except (GitSecurityError, GitExecutionError) as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/git/push", response_model=GitPushResponse)
async def push_git_commit(project_id: str, payload: Optional[GitPushRequest] = None):
    if (
        os.getenv("ROGERS_ALLOW_GIT_PUSH", "").lower() != "true"
        or os.getenv("ROGERS_ENV", "").lower() == "production"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Git push is disabled on this server (requires ROGERS_ALLOW_GIT_PUSH=true outside production).",
        )
    async with _project_op_guard(project_id):
        project = ProjectStorage.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
        remote_name = payload.remote_name if payload else "origin"
        branch_name = payload.branch_name if payload else None
        auto_pub = payload.auto_publish if payload else False
        try:
            push_res = await asyncio.to_thread(
                GitService.push_to_remote,
                project,
                remote_name=remote_name,
                branch_name=branch_name,
                auto_publish=auto_pub,
            )
            ProjectStorage.update(project_id, lambda latest: setattr(latest, "publishing_history", project.publishing_history))
            return push_res
        except (GitSecurityError, GitExecutionError) as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{project_id}/git/publishing-history", response_model=List[PublishingHistoryEntry])
async def get_publishing_history(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return project.publishing_history


# --- Slice 7: Autonomous Multi-Task Mission Endpoints ---

@router.get("/{project_id}/mission/plan", response_model=ExecutionPlan)
async def get_mission_plan(project_id: str):
    """Previews and validates the dependency graph and proposed execution plan."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return MissionOrchestrator.get_execution_plan(project)


@router.get("/{project_id}/mission/status", response_model=MissionState)
async def get_mission_status(project_id: str):
    """Retrieves live or persisted mission execution state and progress."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return MissionOrchestrator.get_mission_state(project)


@router.post("/{project_id}/mission/start", response_model=MissionState)
async def start_mission(project_id: str):
    """Starts autonomous multi-task execution following approved plan."""
    try:
        return await MissionOrchestrator.start_mission(project_id)
    except MissionOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/mission/pause", response_model=MissionState)
async def pause_mission(project_id: str):
    """Pauses active mission execution safely at task boundary."""
    try:
        return await MissionOrchestrator.pause_mission(project_id)
    except MissionOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/mission/resume", response_model=MissionState)
async def resume_mission(project_id: str):
    """Resumes paused or blocked mission from its last completed checkpoint."""
    try:
        return await MissionOrchestrator.resume_mission(project_id)
    except MissionOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/mission/cancel", response_model=MissionState)
async def cancel_mission(project_id: str):
    """Cancels active mission execution."""
    try:
        return await MissionOrchestrator.cancel_mission(project_id)
    except MissionOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{project_id}/mission/report", response_model=MissionExecutionReport)
async def get_mission_report(project_id: str):
    """Generates comprehensive mission execution report."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return MissionOrchestrator.get_mission_report(project)


# --- Slice 8: Multi-Agent Parallel Execution Endpoints ---

@router.get("/{project_id}/parallel/plan", response_model=ParallelExecutionPlan)
async def get_parallel_plan(project_id: str):
    """Previews DAG parallel batches and agent task distribution."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return MultiAgentOrchestrator.get_parallel_plan(project)


@router.get("/{project_id}/parallel/status", response_model=ParallelMissionState)
async def get_parallel_status(project_id: str):
    """Retrieves live parallel execution state, active agents, and locked files."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return MultiAgentOrchestrator.get_state(project)


@router.post("/{project_id}/parallel/start", response_model=ParallelMissionState)
async def start_parallel_mission(project_id: str, payload: Optional[ParallelMissionActionRequest] = None):
    """Starts multi-agent parallel mission execution with configurable concurrency."""
    max_agents = payload.max_concurrent_agents if payload and payload.max_concurrent_agents else 3
    try:
        return await MultiAgentOrchestrator.start_parallel_mission(project_id, max_concurrent_agents=max_agents)
    except MultiAgentOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/parallel/pause", response_model=ParallelMissionState)
async def pause_parallel_mission(project_id: str):
    """Safely pauses parallel agents at task boundaries."""
    try:
        return await MultiAgentOrchestrator.pause_parallel_mission(project_id)
    except MultiAgentOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/parallel/resume", response_model=ParallelMissionState)
async def resume_parallel_mission(project_id: str):
    """Resumes paused parallel multi-agent mission."""
    try:
        return await MultiAgentOrchestrator.resume_parallel_mission(project_id)
    except MultiAgentOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/parallel/cancel", response_model=ParallelMissionState)
async def cancel_parallel_mission(project_id: str):
    """Cancels active parallel mission."""
    try:
        return await MultiAgentOrchestrator.cancel_parallel_mission(project_id)
    except MultiAgentOrchestratorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{project_id}/parallel/report", response_model=ParallelMissionReport)
async def get_parallel_report(project_id: str):
    """Generates comprehensive multi-agent parallel mission execution report."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return MultiAgentOrchestrator.get_report(project)


# ==============================================================================
# SLICE 9: INTELLIGENT DEPLOYMENT AUTOMATION ENDPOINTS
# ==============================================================================

@router.get("/{project_id}/deployment/detect", response_model=ProjectStackDetection)
async def detect_deployment_stack(project_id: str):
    """Inspects project structure and returns detected stack and entrypoints."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return DeploymentService.detect_stack(project)


@router.get("/{project_id}/deployment/readiness", response_model=DeploymentReadinessReport)
async def assess_deployment_readiness(project_id: str):
    """Evaluates security secrets, directory integrity, tests, and configuration readiness."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return DeploymentService.assess_readiness(project)


@router.post("/{project_id}/deployment/plan", response_model=DeploymentPlan)
async def generate_deployment_plan(project_id: str, payload: Optional[DeploymentPlanRequest] = None):
    """Generates a complete deployment plan with platform configurations."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    platform = payload.platform if payload and payload.platform else "docker"
    port = payload.target_port if payload else None
    health_path = payload.health_check_path if payload else None
    env_vars = payload.env_vars if payload else None
    try:
        return DeploymentService.generate_plan(
            project=project,
            platform=platform,
            target_port=port,
            health_check_path=health_path,
            env_vars=env_vars
        )
    except DeploymentExecutionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/deployment/plan/approve", response_model=DeploymentPlan)
async def approve_deployment_plan(project_id: str, payload: Optional[ApprovePlanRequest] = None):
    """Mandatory human approval gate for deployment plan."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    approved_by = payload.approved_by if payload and payload.approved_by else "Commander"
    notes = payload.notes if payload else None
    try:
        return DeploymentService.approve_plan(project, approved_by=approved_by, notes=notes)
    except DeploymentExecutionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/deployment/deploy", response_model=DeploymentRecord)
async def execute_deployment(project_id: str, payload: Optional[DeployActionRequest] = None):
    """Executes verified deployment with health checks, logging, and snapshot protection."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    simulate = payload.simulate_only if payload else False
    try:
        return DeploymentService.execute_deployment(project, simulate_only=simulate)
    except DeploymentExecutionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{project_id}/deployment/status", response_model=DeploymentState)
async def get_deployment_status(project_id: str):
    """Retrieves full deployment state including active deployment, current plan, and readiness."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return DeploymentService.get_state(project)


@router.post("/{project_id}/deployment/rollback", response_model=DeploymentRecord)
async def rollback_deployment(project_id: str, payload: Optional[RollbackRequest] = None):
    """Rolls back project files and configuration to prior deployment snapshot."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    target_id = payload.target_deployment_id if payload else None
    try:
        return DeploymentService.rollback(project, target_deployment_id=target_id)
    except DeploymentExecutionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{project_id}/deployment/history", response_model=List[DeploymentRecord])
async def get_deployment_history(project_id: str):
    """Returns chronological audit trail of all deployments for this project."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    state = DeploymentService.get_state(project)
    return state.history


@router.get("/{project_id}/ai/communications")
async def get_project_ai_communications(project_id: str):
    """Returns structured AI-to-AI communication history for this project."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return {
        "project_id": project.id,
        "ai_team_config": project.ai_team_config,
        "communications": project.ai_communications,
    }


@router.put("/{project_id}/ai/team")
async def set_project_ai_team(project_id: str, payload: AITeamConfig):
    """Configures and validates the AI team and operating mode for this specific project."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    validation = ROGERSAICommunicationManager.validate_team_config(payload, require_verified=False)
    if not validation.valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "Invalid AI team configuration.", "errors": validation.errors},
        )
    project.ai_team_config = payload.model_dump()
    ProjectStorage.save(project)
    return {
        "project_id": project.id,
        "ai_team_config": project.ai_team_config,
        "validation": validation.model_dump(),
    }


@router.get("/{project_id}/events")
async def stream_project_events(project_id: str, request: Request):
    """Server-Sent Events stream of real-time mission progress for a project."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    last_event_id = request.headers.get("last-event-id")
    return StreamingResponse(
        MissionEventBus.subscribe(project_id, last_event_id=last_event_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{project_id}/events/poll", response_model=List[MissionEvent])
async def poll_project_events(project_id: str, after_seq: int = 0):
    """Polling fallback for mission progress events."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return MissionEventBus.get_events(project_id, after_seq=after_seq)


@router.get("/{project_id}/issues", response_model=List[RedSirenIssue])
async def list_project_issues(project_id: str):
    """Returns all Red Siren bug and vulnerability issues for a project."""
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return RedSirenStore.list_issues(project_id)


@router.post("/{project_id}/test-run")
async def run_project_tests(project_id: str):
    """Runs static validation and automated pytest suite on the generated project."""
    async with _project_op_guard(project_id):
        return await _run_project_tests_locked(project_id)


async def _run_project_tests_locked(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    project_dir = resolve_project_dir(project)
    if not project_dir.is_dir():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project has not been scaffolded on disk yet. Scaffold the project first.",
        )

    MissionEventBus.emit(
        project_id=project.id,
        event_type="test_started",
        stage="testing",
        message="Running static validation and automated test suite...",
        agent="tester",
    )
    validation = await asyncio.to_thread(run_safe_validation, project_dir)
    test_result = await asyncio.to_thread(run_safe_tests, project_dir)

    if validation.status == "failed":
        MissionEventBus.emit(
            project_id=project.id,
            event_type="validation_failed",
            stage="testing",
            message=f"Static validation failed: {validation.error or 'Syntax error'}",
            agent="tester",
        )
        RedSirenStore.record_issue(
            project_id=project.id,
            title="Static validation failure",
            description=validation.error or validation.output or "Static compilation failed.",
            severity="HIGH",
            affected_component="project_source",
            detection_source="static_validation",
        )
    elif test_result.status in ("failed", "timeout", "error"):
        MissionEventBus.emit(
            project_id=project.id,
            event_type="test_failed",
            stage="testing",
            message=f"Test suite failed ({test_result.tests_failed}/{test_result.tests_total} failed).",
            agent="tester",
            metadata={"tests_failed": test_result.tests_failed, "tests_total": test_result.tests_total},
        )
        RedSirenStore.record_issue(
            project_id=project.id,
            title="Automated test suite failure",
            description=test_result.failure_summary or test_result.stderr or "Test assertions failed.",
            severity="HIGH",
            affected_component="test_suite",
            detection_source="pytest",
        )
    elif test_result.status == "passed":
        MissionEventBus.emit(
            project_id=project.id,
            event_type="test_passed",
            stage="testing",
            message=f"All tests passed ({test_result.tests_passed}/{test_result.tests_total}).",
            agent="tester",
            metadata={"tests_passed": test_result.tests_passed, "tests_total": test_result.tests_total},
        )
        # Clear any active pytest/static_validation issues that are now verified passing
        for issue in RedSirenStore.list_issues(project.id):
            if issue.status != "RESOLVED" and issue.detection_source in ("pytest", "static_validation"):
                RedSirenStore.update_issue(
                    project.id,
                    issue.id,
                    status="RESOLVED",
                    validation_result="passed",
                    validation_passed=True,
                )
                MissionEventBus.emit(
                    project_id=project.id,
                    event_type="siren_resolved",
                    stage="final_validation",
                    message=f"Red Siren cleared after passing validation: {issue.title}",
                    agent="tester",
                    metadata={"issue_id": issue.id},
                )

    return {
        "project_id": project.id,
        "validation": validation.model_dump(),
        "test_result": test_result.model_dump(),
        "issues": [i.model_dump() for i in RedSirenStore.list_issues(project.id)],
    }


@router.post("/{project_id}/issues/{issue_id}/repair")
async def repair_project_issue(project_id: str, issue_id: str):
    """Triggers HULK SMASH repair workflow for a specific Red Siren issue and validates the fix."""
    async with _project_op_guard(project_id):
        return await _repair_project_issue_locked(project_id, issue_id)


async def _repair_project_issue_locked(project_id: str, issue_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    issues = RedSirenStore.list_issues(project_id)
    target_issue = next((i for i in issues if i.id == issue_id), None)
    if not target_issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Issue '{issue_id}' not found.")

    RedSirenStore.update_issue(
        project_id,
        issue_id,
        status="UNDER_REPAIR",
        repair_info="HULK SMASH! Developer repair operation initiated.",
    )
    MissionEventBus.emit(
        project_id=project_id,
        event_type="siren_repair_started",
        stage="repair",
        message=f"HULK SMASH! Repair initiated for '{target_issue.title}'.",
        agent="repair",
        metadata={"issue_id": issue_id},
    )

    task_result = None
    if target_issue.task_id and project.blueprint:
        service = TaskImplementationService()
        try:
            task_result = await service.implement_task(project, target_issue.task_id)
        except Exception as exc:
            RedSirenStore.update_issue(
                project_id,
                issue_id,
                status="DETECTED",
                repair_info=f"Repair operation failed: {str(exc)}",
                validation_result="failed",
                validation_passed=False,
            )
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))

    # Re-validate on disk
    RedSirenStore.update_issue(project_id, issue_id, status="VALIDATING")
    MissionEventBus.emit(
        project_id=project_id,
        event_type="siren_validation_started",
        stage="final_validation",
        message=f"Validating fix for '{target_issue.title}'...",
        agent="tester",
        metadata={"issue_id": issue_id},
    )

    project_dir = resolve_project_dir(project)
    validation = await asyncio.to_thread(run_safe_validation, project_dir) if project_dir.is_dir() else None
    test_result = await asyncio.to_thread(run_safe_tests, project_dir) if project_dir.is_dir() else None

    passed = (
        validation is not None
        and validation.status == "passed"
        and test_result is not None
        and test_result.status in ("passed", "no_tests")
    )

    if passed:
        updated = RedSirenStore.update_issue(
            project_id,
            issue_id,
            status="RESOLVED",
            repair_info="Fix applied and verified by automated validation.",
            validation_result="passed",
            validation_passed=True,
        )
        MissionEventBus.emit(
            project_id=project_id,
            event_type="siren_resolved",
            stage="final_validation",
            message=f"Red Siren cleared: '{target_issue.title}' validated and resolved.",
            agent="tester",
            metadata={"issue_id": issue_id},
        )
    else:
        summary = (
            (test_result.failure_summary if test_result else None)
            or (validation.error if validation else None)
            or "Validation did not pass."
        )
        updated = RedSirenStore.update_issue(
            project_id,
            issue_id,
            status="DETECTED",
            repair_info=f"Validation failed after repair: {summary}",
            validation_result="failed",
            validation_passed=False,
        )

    return {
        "issue": updated.model_dump() if updated else None,
        "validation": validation.model_dump() if validation else None,
        "test_result": test_result.model_dump() if test_result else None,
        "task_result": task_result.model_dump() if task_result else None,
    }





