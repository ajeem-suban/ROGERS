
import re
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any

from .models import (
    Project,
    Blueprint,
    StageData,
    TechStack,
    Architecture,
    DevelopmentTask,
)
from .providers.base import AIProvider
from .providers.resolver import get_user_ai_provider
from .ai.communication_manager import ROGERSAICommunicationManager
from .ai.context_manager import ProjectContextManager
from .events import MissionEventBus
from .storage import ProjectStorage

logger = logging.getLogger("rogers.orchestrator")

STAGE_SEQUENCE = [
    ("research", "Research & Domain Analysis"),
    ("requirements", "Requirements Engineering"),
    ("architecture", "System Architecture"),
    ("tech_stack", "Technology Stack"),
    ("development", "Development Roadmap & Tasks"),
]


class OrchestratorError(Exception):
    pass


class BlueprintOrchestrator:
    def __init__(self, provider: Optional[AIProvider] = None):
        self.provider = provider
        self.comm_manager = ROGERSAICommunicationManager(override_provider=provider)

    def initialize_project_stages(self, project: Project) -> Project:
        """Ensures all 5 stages exist in the project stage dictionary."""
        if not project.stages:
            stages_dict = {}

            for stage_name, label in STAGE_SEQUENCE:
                stages_dict[stage_name] = StageData(
                    name=stage_name,
                    label=label,
                    status="pending",
                )

            project.stages = stages_dict

            if not project.current_stage:
                project.current_stage = "research"

            ProjectStorage.save(project)

        return project

    def _build_context(
        self,
        project: Project,
        target_stage: str,
    ) -> Dict[str, Any]:
        """Gathers project idea, stage outputs, and human modifications."""
        context = {
            "project_name": project.name,
            "project_idea": project.idea,
            "previous_stages": {},
        }

        for stage_name, _ in STAGE_SEQUENCE:
            if stage_name == target_stage:
                continue

            stage_data = project.stages.get(stage_name)

            if stage_data and (
                stage_data.output or stage_data.user_modifications
            ):
                effective_output = (
                    stage_data.user_modifications or stage_data.output
                )
                context["previous_stages"][stage_name] = effective_output

        return context

    async def run_stage(
        self,
        project: Project,
        stage_name: str,
        guidance: Optional[str] = None,
        auto_approve: bool = False,
    ) -> StageData:
        """Executes an individual stage with context awareness and guidance."""
        self.initialize_project_stages(project)

        if stage_name not in project.stages:
            raise OrchestratorError(
                f"Invalid stage '{stage_name}'. "
                f"Valid stages: {[stage[0] for stage in STAGE_SEQUENCE]}"
            )

        stage = project.stages[stage_name]
        stage.status = "running"

        if guidance:
            stage.guidance = guidance

        stage.updated_at = datetime.now(timezone.utc).isoformat()
        project.current_stage = stage_name
        ProjectStorage.save(project)

        MissionEventBus.emit(
            project_id=project.id,
            event_type="stage_started",
            stage=stage_name,
            message=f"{stage.label} operation started.",
            agent="architect",
        )

        context = ProjectContextManager.build_architect_context(
            project=project,
            target_stage=stage_name,
            stage_sequence=STAGE_SEQUENCE,
            guidance=guidance,
        )

        try:
            owner_id = getattr(project, "owner_user_id", None)
            team_cfg = ROGERSAICommunicationManager.get_effective_team_config(
                project=project,
                user_id=owner_id,
            )
            if self.provider is None and team_cfg is None:
                self.comm_manager.override_provider = get_user_ai_provider(owner_id)

            logger.info(
                f"Running stage '{stage_name}' for project '{project.name}' "
                f"via ROGERSAICommunicationManager"
            )

            output = await self._synthesize_stage_output(
                project,
                stage_name,
                context,
                guidance,
                self.provider,
            )

            stage.output = output
            stage.status = (
                "approved" if auto_approve else "waiting_approval"
            )
            stage.updated_at = datetime.now(timezone.utc).isoformat()

            # Assemble the blueprint after automatic approval or development.
            if stage_name == "development" or auto_approve:
                self._sync_blueprint_from_stages(project)

            ProjectStorage.save(project)
            MissionEventBus.emit(
                project_id=project.id,
                event_type="stage_completed",
                stage=stage_name,
                message=f"{stage.label} completed.",
                agent="architect",
            )
            return stage

        except Exception as e:
            logger.error(
                f"Stage '{stage_name}' failed for project '{project.id}': {e}",
                exc_info=True,
            )

            stage.status = "failed"
            stage.updated_at = datetime.now(timezone.utc).isoformat()
            ProjectStorage.save(project)
            MissionEventBus.emit(
                project_id=project.id,
                event_type="stage_failed",
                stage=stage_name,
                message=f"{stage.label} failed: {str(e)}",
                agent="architect",
            )

            raise OrchestratorError(
                f"Stage '{stage_name}' execution failed: {str(e)}"
            ) from e

    async def approve_stage(
        self,
        project: Project,
        stage_name: str,
        advance: bool = True,
    ) -> StageData:
        """Approves a stage and optionally advances to the next stage."""
        self.initialize_project_stages(project)

        if stage_name not in project.stages:
            raise OrchestratorError(
                f"Stage '{stage_name}' not found."
            )

        stage = project.stages[stage_name]
        stage.status = "approved"
        stage.updated_at = datetime.now(timezone.utc).isoformat()

        stage_names = [stage[0] for stage in STAGE_SEQUENCE]
        idx = stage_names.index(stage_name)

        if idx < len(stage_names) - 1 and advance:
            project.current_stage = stage_names[idx + 1]

        elif idx == len(stage_names) - 1:
            project.status = "completed"
            self._sync_blueprint_from_stages(project)

        ProjectStorage.save(project)
        MissionEventBus.emit(
            project_id=project.id,
            event_type="stage_approved",
            stage=stage_name,
            message=f"{stage.label} approved by operator.",
            agent="commander",
        )
        if idx == len(stage_names) - 1:
            MissionEventBus.emit(
                project_id=project.id,
                event_type="mission_completed",
                stage="final_validation",
                message="Engineering blueprint approved and ready for implementation.",
                agent="commander",
            )
        return stage

    async def modify_stage(
        self,
        project: Project,
        stage_name: str,
        modifications: Dict[str, Any],
    ) -> StageData:
        """Stores human-in-the-loop modifications to a stage output."""
        self.initialize_project_stages(project)

        if stage_name not in project.stages:
            raise OrchestratorError(
                f"Stage '{stage_name}' not found."
            )

        stage = project.stages[stage_name]
        stage.user_modifications = modifications

        if stage.output:
            stage.output.update(modifications)
        else:
            stage.output = modifications

        stage.status = "modified"
        stage.updated_at = datetime.now(timezone.utc).isoformat()

        self._sync_blueprint_from_stages(project)
        ProjectStorage.save(project)

        return stage

    async def run_all_stages(self, project: Project) -> Project:
        """Runs all stages sequentially with automatic approvals."""
        self.initialize_project_stages(project)

        project.status = "generating"
        ProjectStorage.save(project)

        for stage_name, _ in STAGE_SEQUENCE:
            await self.run_stage(
                project,
                stage_name,
                auto_approve=True,
            )

        project.status = "completed"
        self._sync_blueprint_from_stages(project)
        ProjectStorage.save(project)

        return project

    def _sync_blueprint_from_stages(self, project: Project) -> None:
        """Assembles a unified Blueprint from individual stage outputs."""

        research_stage = project.stages.get("research")
        requirements_stage = project.stages.get("requirements")
        architecture_stage = project.stages.get("architecture")
        stack_stage = project.stages.get("tech_stack")
        development_stage = project.stages.get("development")

        research = (
            research_stage.user_modifications or research_stage.output
            if research_stage else {}
        ) or {}

        reqs = (
            requirements_stage.user_modifications or requirements_stage.output
            if requirements_stage else {}
        ) or {}

        arch = (
            architecture_stage.user_modifications or architecture_stage.output
            if architecture_stage else {}
        ) or {}

        stack = (
            stack_stage.user_modifications or stack_stage.output
            if stack_stage else {}
        ) or {}

        dev = (
            development_stage.user_modifications or development_stage.output
            if development_stage else {}
        ) or {}

        summary = (
            research.get("summary")
            or f"{project.name} technical implementation plan."
        )

        requirements_list = (
            reqs.get("functional_requirements")
            or reqs.get("requirements")
            or []
        )

        tech_stack_data = TechStack(
            frontend=stack.get(
                "frontend",
                "React + TypeScript + Vite + Tailwind",
            ),
            backend=stack.get(
                "backend",
                "FastAPI + Python",
            ),
            database=stack.get(
                "database",
                "PostgreSQL + Redis",
            ),
            ai=stack.get(
                "ai",
                "Llama 3 / Mistral",
            ),
        )

        arch_data = Architecture(
            description=arch.get(
                "description",
                "Layered service architecture.",
            ),
            components=arch.get(
                "components",
                ["Frontend", "Backend API", "Database"],
            ),
        )

        dev_tasks: List[DevelopmentTask] = []
        raw_tasks = (
            dev.get("tasks")
            or dev.get("development_tasks")
            or []
        )

        for i, task in enumerate(raw_tasks):
            if isinstance(task, dict):
                title = task.get("title", "Task")

                clean_title = re.sub(
                    r"[^a-zA-Z0-9]",
                    "_",
                    title.lower(),
                ).strip("_")[:30]

                task_id = task.get("id") or (
                    f"task_{i + 1}_{clean_title}"
                )

                dev_tasks.append(
                    DevelopmentTask(
                        id=task_id,
                        title=title,
                        description=task.get("description", "Details"),
                        priority=task.get("priority", "medium"),
                        status=task.get("status", "pending"),
                    )
                )

        next_steps = dev.get("next_steps") or [
            "Review architecture decisions and initialize project repository.",
            "Set up development environment with Docker Compose.",
            "Begin sprint 1 core entity and API implementation.",
        ]

        project.blueprint = Blueprint(
            summary=summary,
            requirements=requirements_list,
            tech_stack=tech_stack_data,
            architecture=arch_data,
            development_tasks=dev_tasks,
            next_steps=next_steps,
        )

    async def _synthesize_stage_output(
        self,
        project: Project,
        stage_name: str,
        context: Dict[str, Any],
        guidance: Optional[str],
        provider: Optional[AIProvider] = None,
    ) -> Dict[str, Any]:
        """Generates structured output for a specific project stage."""

        # Reuse the original blueprint across all project stages.
        base_bp = project.base_blueprint

        if base_bp is None:
            base_bp = await self.comm_manager.request_blueprint(
                project=project,
                project_name=project.name,
                project_idea=project.idea,
                task_id=f"stage_{stage_name}",
            )

            # Cache and persist the original blueprint immediately.
            project.base_blueprint = base_bp
            ProjectStorage.save(project)

        # Apply previous stage outputs and human modifications.
        prev = context.get("previous_stages", {})
        prev_stack = prev.get("tech_stack", {})

        if stage_name == "research":
            return {
                "summary": base_bp.summary
                + (f" Note: {guidance}" if guidance else ""),
                "domain_classification": (
                    "High-Performance Intelligent System"
                ),
                "key_challenges": [
                    "Data ingestion throughput and format normalization",
                    "Latency management under concurrent request volume",
                    "Accuracy and precision of domain-specific intelligence models",
                    "Secure role-based resource isolation",
                ],
                "recommended_approach": (
                    "Decoupled microservice/service-oriented architecture "
                    "with asynchronous task queue."
                ),
            }

        elif stage_name == "requirements":
            requirements = list(base_bp.requirements)

            if guidance:
                requirements.append(
                    f"Custom user requirement: {guidance}"
                )

            return {
                "functional_requirements": requirements,
                "non_functional_requirements": [
                    "Sub-second API response latency for 95% of standard requests",
                    "Strict input sanitization, rate limiting, and CORS governance",
                    "Containerized deployments with health checks and graceful teardown",
                    "Full audit trail logging for security compliance",
                ],
            }

        elif stage_name == "architecture":
            components = list(base_bp.architecture.components)

            db_choice = (
                prev_stack.get("database")
                or base_bp.tech_stack.database
            )

            description = base_bp.architecture.description

            if "sqlite" in db_choice.lower():
                description = (
                    description
                    .replace("pgvector", "SQLite vector extension")
                    .replace("PostgreSQL", "SQLite")
                )

            elif "mongodb" in db_choice.lower():
                description = description.replace(
                    "PostgreSQL",
                    "MongoDB",
                )

            if guidance:
                description += (
                    f" (Architectural constraint: {guidance})"
                )

            return {
                "description": description,
                "components": components,
                "communication_protocol": (
                    "REST over HTTP/2, WebSockets for streaming events"
                ),
                "caching_strategy": (
                    "Redis in-memory caching for active sessions "
                    "and frequent queries"
                ),
            }

        elif stage_name == "tech_stack":
            frontend = (
                prev_stack.get("frontend")
                or base_bp.tech_stack.frontend
            )

            backend = (
                prev_stack.get("backend")
                or base_bp.tech_stack.backend
            )

            database = (
                prev_stack.get("database")
                or base_bp.tech_stack.database
            )

            ai = (
                prev_stack.get("ai")
                or base_bp.tech_stack.ai
            )

            if guidance:
                guidance_lower = guidance.lower()

                if "go" in guidance_lower or "golang" in guidance_lower:
                    backend = "Go (Golang 1.22+) with Gin / Echo"

                if "sqlite" in guidance_lower:
                    database = "SQLite 3 with WAL mode enabled"

                if "vue" in guidance_lower:
                    frontend = "Vue 3 + Vite + Tailwind CSS"

            return {
                "frontend": frontend,
                "backend": backend,
                "database": database,
                "ai": ai,
                "rationale": (
                    "Chosen for fast developer velocity, high reliability, "
                    "and rich ecosystem support."
                ),
            }

        elif stage_name == "development":
            tasks = [
                task.model_dump()
                for task in base_bp.development_tasks
            ]

            if guidance:
                tasks.insert(
                    0,
                    {
                        "title": "Custom Milestone Implementation",
                        "description": (
                            f"Incorporate custom guidance: {guidance}"
                        ),
                        "priority": "high",
                    },
                )

            return {
                "sprints": [
                    {
                        "sprint": 1,
                        "focus": (
                            "Project foundation, database setup, "
                            "and core ingestion"
                        ),
                    },
                    {
                        "sprint": 2,
                        "focus": (
                            "Domain intelligence processing and API layer"
                        ),
                    },
                    {
                        "sprint": 3,
                        "focus": (
                            "Client UI, dashboard, and integration testing"
                        ),
                    },
                ],
                "tasks": tasks,
                "next_steps": base_bp.next_steps,
            }

        return {}

    async def generate_project_blueprint(
        self,
        project: Project,
    ) -> Blueprint:
        """Maintains backward compatibility with single-shot generation."""
        await self.run_all_stages(project)
        return project.blueprint
