import uuid
from typing import List, Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse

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
    restore_snapshot
)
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
from ..storage import ProjectStorage
from ..security.audit import log_security_event
from ..security.dependencies import get_optional_user, verify_optional_csrf
from ..security.models import UserProfile
from ..orchestrator import BlueprintOrchestrator, OrchestratorError
from ..scaffolder import ProjectScaffolder, GENERATED_BASE_DIR, resolve_project_dir, slugify


def enforce_project_isolation(
    request: Request,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
) -> None:
    """Enforces per-user project ownership and CSRF across all /api/projects routes."""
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
    deleted = ProjectStorage.delete(project_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return None


@router.post("/{project_id}/tasks/{task_id}/implement", response_model=TaskImplementationResult)
async def implement_task(project_id: str, task_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    service = TaskImplementationService()
    try:
        result = await service.implement_task(project, task_id)
        return result
    except PathSecurityError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except TaskImplementationError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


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
async def download_package(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    if not project.package_metadata or not project.package_metadata.package_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="No delivery package exists for this project. Please generate a package first."
        )

    dist_root = (Path(__file__).resolve().parent.parent.parent.parent / "dist_packages").resolve()
    pkg_path = Path(project.package_metadata.package_path).resolve()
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
        filename=project.package_metadata.package_filename,
        media_type="application/zip"
    )


@router.get("/{project_id}/mission-report", response_model=MissionReport)
async def get_mission_report(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")

    return generate_mission_report(project, project.package_metadata)


# --- Slice 6: Git & GitHub Integration Endpoints ---

@router.get("/{project_id}/git/status", response_model=GitStatusResponse)
async def get_git_status(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    return GitService.get_status(project)


@router.post("/{project_id}/git/init", response_model=GitStatusResponse)
async def init_git_repo(project_id: str, payload: Optional[GitInitRequest] = None):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    default_branch = payload.default_branch if payload else "main"
    try:
        status_res = GitService.init_repo(project, default_branch=default_branch)
        ProjectStorage.save(project)
        return status_res
    except (GitSecurityError, GitExecutionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{project_id}/git/diff", response_model=GitDiffResponse)
async def get_git_diff(project_id: str):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    try:
        return GitService.get_diff(project)
    except (GitSecurityError, GitExecutionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/git/commit", response_model=GitCommitResponse)
async def commit_git_changes(project_id: str, payload: GitCommitRequest):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    try:
        commit_res = GitService.commit_approved_changes(project, payload.message, payload.approved_files)
        ProjectStorage.save(project)
        return commit_res
    except (GitSecurityError, GitExecutionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/git/remote", response_model=RemoteConfig)
async def add_git_remote(project_id: str, payload: GitRemoteAddRequest):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    try:
        rem_res = GitService.add_remote(project, payload.name, payload.url)
        ProjectStorage.save(project)
        return rem_res
    except (GitSecurityError, GitExecutionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{project_id}/git/push", response_model=GitPushResponse)
async def push_git_commit(project_id: str, payload: Optional[GitPushRequest] = None):
    project = ProjectStorage.get_by_id(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    remote_name = payload.remote_name if payload else "origin"
    branch_name = payload.branch_name if payload else None
    auto_pub = payload.auto_publish if payload else False
    try:
        push_res = GitService.push_to_remote(project, remote_name=remote_name, branch_name=branch_name, auto_publish=auto_pub)
        ProjectStorage.save(project)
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





