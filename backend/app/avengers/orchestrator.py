"""Steve Rogers (Captain America) — Central AI Commander & Dependency-Aware Orchestrator."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..events import MissionEventBus
from ..models import Project
from ..providers.base import AIProvider
from ..storage import ProjectStorage
from .contracts import (
    AVENGERS_ROSTER,
    AgentId,
    AgentTaskInput,
    AgentTaskOutput,
    AvengersAgentRuntimeState,
    AvengersApprovalRequest,
    AvengersRunRequest,
    AvengersStepRecord,
    AvengersWorkflowState,
)
from .permissions import PermissionChecker
from .provider_bridge import resolve_avenger_provider
from .specialists import (
    BruceBannerAgent,
    ClintBartonAgent,
    NatashaRomanoffAgent,
    ThorAgent,
    TonyStarkAgent,
)

logger = logging.getLogger("rogers.avengers.orchestrator")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SteveRogersOrchestrator:
    """
    Central coordinator for the six Avengers engineering agents.
    Plans dependency-aware workflows, validates specialist deliverables,
    manages repair loops without infinite retries, and enforces approval gates.
    """

    _active_cancellations: Dict[str, asyncio.Event] = {}
    _active_workflows: Dict[str, str] = {}

    @classmethod
    def is_cancelled(cls, project_id: str) -> bool:
        ev = cls._active_cancellations.get(project_id)
        if ev is not None and ev.is_set():
            return True
        latest = ProjectStorage.get_by_id(project_id)
        if latest and latest.mission_state:
            raw = latest.mission_state.get("avengers_v2")
            if isinstance(raw, dict) and raw.get("cancelled"):
                return True
        return False

    def __init__(self, override_provider: Optional[AIProvider] = None):
        self.override_provider = override_provider
        self.tony = TonyStarkAgent(override_provider=override_provider)
        self.bruce = BruceBannerAgent(override_provider=override_provider)
        self.natasha = NatashaRomanoffAgent(override_provider=override_provider)
        self.clint = ClintBartonAgent(override_provider=override_provider)
        self.thor = ThorAgent(override_provider=override_provider)

    @staticmethod
    def get_state(project: Project) -> AvengersWorkflowState:
        raw = (project.mission_state or {}).get("avengers_v2")
        if raw:
            try:
                return AvengersWorkflowState.model_validate(raw)
            except Exception as exc:
                logger.warning(f"Invalid avengers_v2 state reset: {exc}")

        agents_map: Dict[str, AvengersAgentRuntimeState] = {}
        for aid in AVENGERS_ROSTER:
            _, pid, mid, _ = resolve_avenger_provider(aid, project=project)
            agents_map[aid] = AvengersAgentRuntimeState(
                agent_id=aid,
                status="PENDING",
                assigned_provider=pid,
                assigned_model=mid,
            )

        return AvengersWorkflowState(
            project_id=project.id,
            workflow_id=f"avengers-{uuid.uuid4().hex[:8]}",
            status="PENDING",
            agents=agents_map,
        )

    @staticmethod
    def _save_state(project: Project, state: AvengersWorkflowState) -> None:
        state.updated_at = _utc_now()
        ms = project.mission_state or {}
        ms["avengers_v2"] = state.model_dump()
        project.mission_state = ms
        ProjectStorage.save(project)

    @staticmethod
    def plan_agents_for_task(task_type: str, idea: str = "") -> tuple[List[AgentId], Dict[str, str]]:
        """
        Determines which specialist agents are required based on task type & project context.
        Mandatory security and release gates (Natasha & Steve) are never bypassed when code changes.
        """
        lower_idea = (idea or "").lower()
        selected: List[AgentId] = ["steve_rogers"]
        skipped: Dict[str, str] = {}

        if task_type == "documentation":
            selected.extend(["bruce_banner", "natasha_romanoff", "clint_barton"])
            skipped["tony_stark"] = "Documentation-only change does not alter system architecture."
            skipped["thor"] = "Documentation-only change does not affect infrastructure."
        elif task_type == "architecture":
            selected.extend(["tony_stark", "clint_barton"])
            skipped["bruce_banner"] = "Architecture-only review does not modify code."
            skipped["natasha_romanoff"] = "No code changes to execute tests against."
            skipped["thor"] = "No infrastructure deployment or runtime change."
        elif task_type == "security":
            selected.extend(["bruce_banner", "natasha_romanoff", "clint_barton"])
            skipped["tony_stark"] = "Security audit targets existing code."
            skipped["thor"] = "No infrastructure change requested."
        elif task_type == "calculation":
            selected.extend(["tony_stark", "bruce_banner", "natasha_romanoff", "clint_barton"])
            skipped["thor"] = "Calculation feature does not modify infrastructure."
        elif task_type == "repair":
            selected.extend(["bruce_banner", "natasha_romanoff", "clint_barton"])
            if any(k in lower_idea for k in ("server", "infra", "docker", "deploy", "health")):
                selected.append("thor")
            else:
                skipped["thor"] = "Repair scoped to application code."
            skipped["tony_stark"] = "Repair scoped to existing architecture unless escalated."
        elif task_type == "infrastructure":
            selected.extend(["tony_stark", "bruce_banner", "natasha_romanoff", "clint_barton", "thor"])
        else:
            # full_lifecycle or feature
            selected.extend(["tony_stark", "bruce_banner", "natasha_romanoff", "clint_barton", "thor"])

        return selected, skipped

    @staticmethod
    def _validate_deliverable(agent_id: AgentId, output: AgentTaskOutput) -> Optional[str]:
        """Steve Rogers validates that specialist deliverables are actually present."""
        if output.execution_status in ("FAILED", "BLOCKED"):
            return f"{AVENGERS_ROSTER[agent_id].character_name} returned {output.execution_status}."
        if agent_id == "tony_stark" and "architecture_overview" not in output.evidence:
            return "Tony Stark deliverable missing 'architecture_overview' in evidence."
        if agent_id == "natasha_romanoff" and "executed_test_results" not in output.evidence:
            return "Natasha Romanoff deliverable missing 'executed_test_results' in evidence."
        if agent_id == "clint_barton" and "verification_verdict" not in output.evidence:
            return "Clint Barton deliverable missing 'verification_verdict' in evidence."
        if agent_id == "thor" and "operational_risk_assessment" not in output.evidence:
            return "Thor deliverable missing 'operational_risk_assessment' in evidence."
        return None

    def _emit_agent_event(
        self,
        project_id: str,
        event_type: str,
        agent_id: AgentId,
        message: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        spec = AVENGERS_ROSTER[agent_id]
        MissionEventBus.emit(
            project_id=project_id,
            event_type=event_type,
            stage="avengers_v2",
            message=f"[{spec.character_name} | {spec.functional_role}] {message}",
            agent=agent_id,
            metadata=metadata or {},
        )

    def _abort_if_cancelled(self, project: Project, state: AvengersWorkflowState) -> bool:
        if state.cancelled or self.is_cancelled(project.id):
            state.cancelled = True
            state.status = "BLOCKED"
            state.active_agent = None
            state.error_message = "Workflow cancelled by user."
            state.agents["steve_rogers"].status = "BLOCKED"
            self._save_state(project, state)
            return True
        return False

    async def _run_specialist(
        self,
        project: Project,
        state: AvengersWorkflowState,
        agent_id: AgentId,
        task_input: AgentTaskInput,
        phase: str,
        **kwargs: Any,
    ) -> AgentTaskOutput:
        if state.cancelled or self.is_cancelled(project.id):
            state.cancelled = True
            return AgentTaskOutput(
                agent_identity=agent_id,
                task_id=task_input.task_id,
                execution_status="BLOCKED",
                analysis="Workflow was cancelled.",
                next_required_action="none",
            )

        state.active_agent = agent_id
        runtime = state.agents[agent_id]
        runtime.status = "RUNNING"
        runtime.current_task_id = task_input.task_id
        runtime.current_task_title = task_input.assigned_responsibility

        step = AvengersStepRecord(
            step_id=f"{phase}_{agent_id}_{len(state.steps)+1}",
            agent_id=agent_id,
            task_id=task_input.task_id,
            phase=phase,
            status="RUNNING",
            attempts=1,
            started_at=_utc_now(),
        )
        state.steps.append(step)
        self._save_state(project, state)
        self._emit_agent_event(project.id, "avenger_started", agent_id, f"Started {phase}: {task_input.assigned_responsibility}")

        agent_map = {
            "tony_stark": self.tony,
            "bruce_banner": self.bruce,
            "natasha_romanoff": self.natasha,
            "clint_barton": self.clint,
            "thor": self.thor,
        }

        try:
            output = await asyncio.wait_for(
                agent_map[agent_id].execute(project, task_input, **kwargs),
                timeout=task_input.timeout_seconds,
            )
        except asyncio.TimeoutError:
            output = AgentTaskOutput(
                agent_identity=agent_id,
                task_id=task_input.task_id,
                execution_status="FAILED",
                analysis=f"Execution timed out after {task_input.timeout_seconds}s.",
                outstanding_issues=["Step execution timeout exceeded."],
                next_required_action="retry_or_abort",
            )
        except Exception as exc:
            output = AgentTaskOutput(
                agent_identity=agent_id,
                task_id=task_input.task_id,
                execution_status="FAILED",
                analysis=f"Execution error: {exc}",
                outstanding_issues=[str(exc)],
                next_required_action="investigate_error",
            )

        step.status = output.execution_status
        step.output = output
        step.completed_at = _utc_now()
        if output.execution_status in ("FAILED", "BLOCKED"):
            step.error = "; ".join(output.outstanding_issues) or output.analysis
            runtime.errors.append(step.error)

        runtime.status = output.execution_status
        runtime.last_output = output
        if output.provider_id:
            runtime.assigned_provider = output.provider_id
        if output.model_id:
            runtime.assigned_model = output.model_id

        state.history.append(output)
        self._save_state(project, state)
        self._emit_agent_event(
            project.id,
            "avenger_completed" if output.execution_status == "COMPLETED" else "avenger_issue",
            agent_id,
            output.analysis,
            metadata={"status": output.execution_status, "files_changed": output.files_changed},
        )
        return output

    async def run_workflow(self, project: Project, request: AvengersRunRequest) -> AvengersWorkflowState:
        """Executes the dependency-aware six-agent Avengers lifecycle coordinated by Steve Rogers."""
        PermissionChecker.assert_allowed("steve_rogers", "orchestrate")
        PermissionChecker.assert_allowed("steve_rogers", "assign_tasks")

        cancel_event = asyncio.Event()
        self._active_cancellations[project.id] = cancel_event
        state = self.get_state(project)
        self._active_workflows[project.id] = state.workflow_id
        try:
            return await self._execute_workflow(project, state, request)
        finally:
            self._active_cancellations.pop(project.id, None)
            self._active_workflows.pop(project.id, None)

    async def _execute_workflow(
        self,
        project: Project,
        state: AvengersWorkflowState,
        request: AvengersRunRequest,
    ) -> AvengersWorkflowState:
        state.status = "RUNNING"
        state.cancelled = False
        state.task_type = request.task_type
        state.max_repair_attempts = request.max_repair_attempts
        state.repair_attempts = 0
        state.error_message = None
        state.final_verdict = None
        state.started_at = _utc_now()
        state.completed_at = None

        selected, skipped = self.plan_agents_for_task(request.task_type, project.idea)
        state.selected_agents = selected
        state.skipped_agents = skipped

        for aid, rt in state.agents.items():
            rt.status = "PENDING"
            rt.errors = []
            rt.warnings = []
            rt.requires_approval = False

        # Steve Rogers Phase 1: Requirement Analysis
        task_id = request.task_id or f"mission_{project.id[:8]}"
        steve_analysis = AgentTaskOutput(
            agent_identity="steve_rogers",
            task_id=task_id,
            execution_status="COMPLETED",
            analysis=f"Analyzed requirements for '{project.name}' (task_type={request.task_type}). Selected {len(selected)} agents.",
            actions_performed=["Requirement analysis", "Dependency-aware agent selection"],
            evidence={"selected_agents": selected, "skipped_agents": skipped, "guidance": request.guidance},
            next_required_action="execute_specialists",
        )
        state.agents["steve_rogers"].status = "RUNNING"
        state.agents["steve_rogers"].last_output = steve_analysis
        state.history.append(steve_analysis)
        self._save_state(project, state)
        self._emit_agent_event(project.id, "avenger_started", "steve_rogers", steve_analysis.analysis)

        requirements_text = f"{project.idea}\n{request.guidance or ''}".strip()
        prior_outputs: List[AgentTaskOutput] = []

        # Tony Stark: Architecture & Blueprint (if selected)
        if "tony_stark" in selected:
            if self._abort_if_cancelled(project, state):
                return state
            tony_out = await self._run_specialist(
                project,
                state,
                "tony_stark",
                AgentTaskInput(
                    project_id=project.id,
                    task_id=task_id,
                    project_requirements=requirements_text,
                    assigned_responsibility="Design architecture specification and implementation blueprint",
                    acceptance_criteria=["Architecture overview", "Tech stack justification", "Development tasks"],
                    timeout_seconds=request.step_timeout_seconds,
                ),
                phase="architecture",
            )
            prior_outputs.append(tony_out)
            err = self._validate_deliverable("tony_stark", tony_out)
            if err:
                state.status = "FAILED"
                state.error_message = err
                state.agents["steve_rogers"].status = "FAILED"
                self._save_state(project, state)
                return state

        arch_context = project.blueprint.model_dump() if project.blueprint else {}

        # Bruce Banner: Development (if selected and not pure repair)
        if "bruce_banner" in selected and request.task_type != "repair":
            if self._abort_if_cancelled(project, state):
                return state
            bruce_out = await self._run_specialist(
                project,
                state,
                "bruce_banner",
                AgentTaskInput(
                    project_id=project.id,
                    task_id=task_id,
                    project_requirements=requirements_text,
                    relevant_architecture=arch_context,
                    assigned_responsibility="Implement application features through authorized file tools",
                    acceptance_criteria=["Code changes applied", "No self-approval"],
                    timeout_seconds=request.step_timeout_seconds,
                ),
                phase="development",
            )
            prior_outputs.append(bruce_out)
            if bruce_out.execution_status == "FAILED":
                state.status = "FAILED"
                state.error_message = bruce_out.analysis
                state.agents["steve_rogers"].status = "FAILED"
                self._save_state(project, state)
                return state

        # Natasha Romanoff + Clint Barton + Coordinated Repair Loop
        natasha_out: Optional[AgentTaskOutput] = None
        clint_out: Optional[AgentTaskOutput] = None

        while True:
            if self._abort_if_cancelled(project, state):
                return state
            if "natasha_romanoff" in selected:
                natasha_out = await self._run_specialist(
                    project,
                    state,
                    "natasha_romanoff",
                    AgentTaskInput(
                        project_id=project.id,
                        task_id=task_id,
                        project_requirements=requirements_text,
                        relevant_architecture=arch_context,
                        assigned_responsibility="Execute local tests and security audit",
                        acceptance_criteria=["Executed test results", "Zero critical security flaws"],
                        timeout_seconds=request.step_timeout_seconds,
                    ),
                    phase="testing_and_security",
                )
                prior_outputs.append(natasha_out)

            if "clint_barton" in selected:
                clint_out = await self._run_specialist(
                    project,
                    state,
                    "clint_barton",
                    AgentTaskInput(
                        project_id=project.id,
                        task_id=task_id,
                        project_requirements=requirements_text,
                        relevant_architecture=arch_context,
                        assigned_responsibility="Independent requirement traceability and evidence verification",
                        acceptance_criteria=["Verification verdict PASS"],
                        timeout_seconds=request.step_timeout_seconds,
                    ),
                    phase="accuracy_verification",
                    prior_outputs=prior_outputs,
                )
                prior_outputs.append(clint_out)

            needs_repair = (
                (natasha_out is not None and natasha_out.execution_status in ("BLOCKED", "FAILED"))
                or (clint_out is not None and clint_out.execution_status in ("BLOCKED", "FAILED"))
                or request.task_type == "repair"
            )

            if not needs_repair:
                break

            if state.repair_attempts >= state.max_repair_attempts:
                state.status = "BLOCKED"
                state.error_message = (
                    f"Max repair attempts ({state.max_repair_attempts}) reached; release blocked by verification gates."
                )
                state.agents["steve_rogers"].status = "BLOCKED"
                self._save_state(project, state)
                return state

            if "bruce_banner" not in selected:
                state.status = "BLOCKED"
                state.error_message = "Verification failed and Bruce Banner is not in workflow."
                self._save_state(project, state)
                return state

            state.repair_attempts += 1
            failure_summary = "; ".join(
                (natasha_out.outstanding_issues if natasha_out else [])
                + (clint_out.outstanding_issues if clint_out else [])
            )
            bruce_repair = await self._run_specialist(
                project,
                state,
                "bruce_banner",
                AgentTaskInput(
                    project_id=project.id,
                    task_id=task_id,
                    project_requirements=requirements_text,
                    relevant_architecture=arch_context,
                    assigned_responsibility=f"Hulk Smash Mode repair (attempt {state.repair_attempts})",
                    required_inputs={"failure_output": failure_summary},
                    timeout_seconds=request.step_timeout_seconds,
                ),
                phase="hulk_smash_repair",
                repair_mode=True,
                failure_context={"test_output": failure_summary, "attempt": state.repair_attempts},
            )
            prior_outputs.append(bruce_repair)
            # After one repair cycle when task_type == 'repair', avoid forcing another repair unless verification still fails
            if request.task_type == "repair":
                request = request.model_copy(update={"task_type": "feature"})

        # Thor: Infrastructure & Reliability (if selected)
        if "thor" in selected:
            thor_out = await self._run_specialist(
                project,
                state,
                "thor",
                AgentTaskInput(
                    project_id=project.id,
                    task_id=task_id,
                    project_requirements=requirements_text,
                    assigned_responsibility="Monitor infrastructure health and operational reliability",
                    timeout_seconds=request.step_timeout_seconds,
                ),
                phase="infrastructure_monitoring",
                authorize_elevated_infra=request.authorize_elevated_infra,
            )
            prior_outputs.append(thor_out)

        # Steve Rogers Final Review & Approval Gate
        PermissionChecker.assert_allowed("steve_rogers", "approve_stage")
        latest_outputs = [
            state.agents[aid].last_output
            for aid in selected
            if aid in ("tony_stark", "natasha_romanoff", "clint_barton", "thor")
            and state.agents[aid].last_output is not None
        ]
        all_ok = all(
            self._validate_deliverable(o.agent_identity, o) is None
            for o in latest_outputs
        )

        final_status = "COMPLETED" if all_ok else "FAILED"
        final_out = AgentTaskOutput(
            agent_identity="steve_rogers",
            task_id=task_id,
            execution_status=final_status,
            analysis=(
                f"Final review complete for '{project.name}': all required verification gates passed."
                if all_ok
                else "Final review failed: one or more specialist deliverables failed validation."
            ),
            actions_performed=["Validated specialist deliverables", "Issued final project delivery verdict"],
            evidence={"selected_agents": selected, "repair_attempts": state.repair_attempts},
            next_required_action="none" if all_ok else "resolve_failures",
        )
        state.agents["steve_rogers"].status = final_status
        state.agents["steve_rogers"].last_output = final_out
        state.active_agent = None
        state.status = final_status
        state.final_verdict = "APPROVED" if all_ok else "REJECTED"
        state.completed_at = _utc_now()
        state.history.append(final_out)
        self._save_state(project, state)
        self._emit_agent_event(project.id, "avenger_final_review", "steve_rogers", final_out.analysis)
        return state

    @classmethod
    def cancel_workflow(cls, project: Project) -> AvengersWorkflowState:
        ev = cls._active_cancellations.get(project.id)
        if ev is not None:
            ev.set()
        state = cls.get_state(project)
        if state.cancelled and state.status == "BLOCKED":
            return state
        state.cancelled = True
        state.status = "BLOCKED"
        state.error_message = "Workflow cancelled by user."
        state.active_agent = None
        cls._save_state(project, state)
        return state

    @classmethod
    def process_approval(cls, project: Project, approval: AvengersApprovalRequest) -> AvengersWorkflowState:
        state = cls.get_state(project)
        for step in state.steps:
            if step.step_id == approval.step_id:
                step.status = "COMPLETED" if approval.approved else "BLOCKED"
                if not approval.approved:
                    step.error = approval.notes or "Rejected by user approval gate."
        state.pending_approvals = [p for p in state.pending_approvals if p.get("step_id") != approval.step_id]
        if not approval.approved:
            state.status = "BLOCKED"
        cls._save_state(project, state)
        return state
