"""Standardized contracts, schemas, and roster definitions for ROGERS 2.0 Avengers agents."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

AgentId = Literal[
    "steve_rogers",
    "tony_stark",
    "bruce_banner",
    "natasha_romanoff",
    "clint_barton",
    "thor",
]

AgentExecutionStatus = Literal[
    "PENDING",
    "RUNNING",
    "COMPLETED",
    "FAILED",
    "BLOCKED",
    "REQUIRES_APPROVAL",
]

PermissionAction = Literal[
    "orchestrate",
    "assign_tasks",
    "approve_stage",
    "design_architecture",
    "modify_project_code",
    "approve_own_repair",
    "execute_tests",
    "security_audit",
    "block_release",
    "read_only_verify",
    "monitor_infrastructure",
    "modify_infrastructure",
    "unrestricted_system_access",
]


class AgentPermissionProfile(BaseModel):
    """Role-based permission profile for an Avengers engineering agent."""

    allowed_actions: List[PermissionAction] = Field(default_factory=list)
    requires_approval_actions: List[PermissionAction] = Field(default_factory=list)
    denied_actions: List[PermissionAction] = Field(default_factory=list)
    read_only: bool = False
    can_self_approve: bool = False


class AgentIdentitySpec(BaseModel):
    """Immutable identity, department, color theme, and permission profile of an Avenger."""

    agent_id: AgentId
    codename: str
    character_name: str
    functional_role: str
    department_name: str
    color_identity: List[str]
    accent_hex: str
    secondary_hex: str
    legacy_role_key: str
    responsibilities: List[str]
    required_outputs: List[str]
    permissions: AgentPermissionProfile


class AgentTaskInput(BaseModel):
    """Standardized input contract received by every Avengers agent."""

    project_id: str
    task_id: str
    project_requirements: str
    relevant_architecture: Dict[str, Any] = Field(default_factory=dict)
    assigned_responsibility: str
    required_inputs: Dict[str, Any] = Field(default_factory=dict)
    execution_constraints: List[str] = Field(default_factory=list)
    acceptance_criteria: List[str] = Field(default_factory=list)
    timeout_seconds: float = Field(default=60.0, ge=1.0, le=600.0)


class AgentTaskOutput(BaseModel):
    """Validated structured output contract returned by every Avengers agent."""

    agent_identity: AgentId
    task_id: str
    execution_status: AgentExecutionStatus
    analysis: str
    actions_performed: List[str] = Field(default_factory=list)
    files_changed: List[str] = Field(default_factory=list)
    evidence: Dict[str, Any] = Field(default_factory=dict)
    outstanding_issues: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    next_required_action: str = "none"
    provider_id: Optional[str] = None
    model_id: Optional[str] = None
    duration_ms: int = 0
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AvengersStepRecord(BaseModel):
    """Execution record for a single step in an Avengers workflow."""

    step_id: str
    agent_id: AgentId
    task_id: str
    phase: str
    depends_on: List[str] = Field(default_factory=list)
    status: AgentExecutionStatus = "PENDING"
    attempts: int = 0
    max_retries: int = 2
    output: Optional[AgentTaskOutput] = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


class AvengersAgentRuntimeState(BaseModel):
    """Live per-agent status for the Avengers Command Center."""

    agent_id: AgentId
    status: AgentExecutionStatus = "PENDING"
    current_task_id: Optional[str] = None
    current_task_title: Optional[str] = None
    assigned_provider: Optional[str] = None
    assigned_model: Optional[str] = None
    last_output: Optional[AgentTaskOutput] = None
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    requires_approval: bool = False
    approval_reason: Optional[str] = None


class AvengersWorkflowState(BaseModel):
    """Persisted orchestration state for a project's ROGERS 2.0 Avengers mission."""

    project_id: str
    workflow_id: str
    status: AgentExecutionStatus = "PENDING"
    task_type: str = "full_lifecycle"
    active_agent: Optional[AgentId] = None
    selected_agents: List[AgentId] = Field(default_factory=list)
    skipped_agents: Dict[str, str] = Field(default_factory=dict)
    agents: Dict[str, AvengersAgentRuntimeState] = Field(default_factory=dict)
    steps: List[AvengersStepRecord] = Field(default_factory=list)
    history: List[AgentTaskOutput] = Field(default_factory=list)
    pending_approvals: List[Dict[str, Any]] = Field(default_factory=list)
    repair_attempts: int = 0
    max_repair_attempts: int = 2
    cancelled: bool = False
    final_verdict: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[str] = None
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None


class AvengersRunRequest(BaseModel):
    """Request payload to start or execute an Avengers orchestration workflow."""

    task_id: Optional[str] = None
    task_type: Literal[
        "full_lifecycle",
        "documentation",
        "architecture",
        "feature",
        "security",
        "calculation",
        "infrastructure",
        "repair",
    ] = "full_lifecycle"
    guidance: Optional[str] = None
    max_repair_attempts: int = Field(default=2, ge=0, le=5)
    step_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0)
    authorize_elevated_infra: bool = False


class AvengersApprovalRequest(BaseModel):
    """Human approval/rejection decision for a gated Avengers action."""

    step_id: str
    approved: bool
    notes: Optional[str] = None
    authorize_elevated_infra: bool = False


AVENGERS_ROSTER: Dict[AgentId, AgentIdentitySpec] = {
    "steve_rogers": AgentIdentitySpec(
        agent_id="steve_rogers",
        codename="Captain America",
        character_name="Steve Rogers",
        functional_role="Central AI Commander & Orchestrator",
        department_name="ROGERS CENTRAL COMMAND",
        color_identity=["Red", "Blue", "White"],
        accent_hex="#1D4ED8",
        secondary_hex="#DC2626",
        legacy_role_key="reviewer",
        responsibilities=[
            "Receive and analyze project requirements",
            "Break projects into dependency-aware engineering tasks",
            "Assign tasks to specialist agents and coordinate handoffs",
            "Validate deliverables before approving stages",
            "Resolve conflicting recommendations using evidence",
            "Enforce approval gates and coordinate final delivery",
        ],
        required_outputs=[
            "Requirement analysis",
            "Task execution plan",
            "Stage approval decisions",
            "Final delivery verdict",
        ],
        permissions=AgentPermissionProfile(
            allowed_actions=["orchestrate", "assign_tasks", "approve_stage"],
            denied_actions=["unrestricted_system_access", "modify_infrastructure"],
            read_only=False,
            can_self_approve=False,
        ),
    ),
    "tony_stark": AgentIdentitySpec(
        agent_id="tony_stark",
        codename="Iron Man",
        character_name="Tony Stark",
        functional_role="Software Architect & Systems Designer",
        department_name="STARK SYSTEMS & ARCHITECTURE LAB",
        color_identity=["Red"],
        accent_hex="#DC2626",
        secondary_hex="#F59E0B",
        legacy_role_key="architect",
        responsibilities=[
            "Design application architecture and module boundaries",
            "Select technology stacks with justification",
            "Define API contracts and database schemas",
            "Create implementation blueprints and assess architectural risks",
        ],
        required_outputs=[
            "Architecture specification",
            "Technology selection with justification",
            "Module structure",
            "API and data contracts",
            "Implementation blueprint",
            "Architectural risk report",
        ],
        permissions=AgentPermissionProfile(
            allowed_actions=["design_architecture"],
            denied_actions=["modify_infrastructure", "unrestricted_system_access", "approve_stage"],
            read_only=False,
            can_self_approve=False,
        ),
    ),
    "bruce_banner": AgentIdentitySpec(
        agent_id="bruce_banner",
        codename="Hulk",
        character_name="Bruce Banner",
        functional_role="Software Developer & Repair Engineer",
        department_name="BANNER CORE ENGINEERING & HULK REPAIR UNIT",
        color_identity=["Green"],
        accent_hex="#16A34A",
        secondary_hex="#15803D",
        legacy_role_key="developer",
        responsibilities=[
            "Implement application features and APIs",
            "Refactor existing code while maintaining architecture compatibility",
            "Diagnose failures and repair bugs in Hulk Smash Mode",
            "Apply changes only through authorized project file tools",
        ],
        required_outputs=[
            "Implementation report",
            "Modified file list",
            "Code changes",
            "Repair report when applicable",
            "Outstanding issues",
        ],
        permissions=AgentPermissionProfile(
            allowed_actions=["modify_project_code"],
            denied_actions=[
                "approve_own_repair",
                "approve_stage",
                "unrestricted_system_access",
                "modify_infrastructure",
            ],
            read_only=False,
            can_self_approve=False,
        ),
    ),
    "natasha_romanoff": AgentIdentitySpec(
        agent_id="natasha_romanoff",
        codename="Black Widow",
        character_name="Natasha Romanoff",
        functional_role="Software Testing, Security & Quality Assurance",
        department_name="BLACK WIDOW VERIFICATION & RED SIREN UNIT",
        color_identity=["Black", "Orange"],
        accent_hex="#EA580C",
        secondary_hex="#18181B",
        legacy_role_key="tester",
        responsibilities=[
            "Generate and execute functional, API, and regression tests",
            "Conduct security reviews and input validation checks",
            "Trigger Red Siren Mode on critical defects or security flaws",
            "Distinguish generated tests from actually executed tests",
        ],
        required_outputs=[
            "Test plan",
            "Executed test results",
            "Security findings",
            "Severity classification",
            "Regression report",
            "Release-readiness recommendation",
        ],
        permissions=AgentPermissionProfile(
            allowed_actions=["execute_tests", "security_audit", "block_release"],
            denied_actions=[
                "modify_project_code",
                "modify_infrastructure",
                "unrestricted_system_access",
            ],
            read_only=False,
            can_self_approve=False,
        ),
    ),
    "clint_barton": AgentIdentitySpec(
        agent_id="clint_barton",
        codename="Hawkeye",
        character_name="Clint Barton",
        functional_role="Accuracy, Precision & Evidence Verification",
        department_name="HAWKEYE ACCURACY & PRECISION DIVISION",
        color_identity=["Purple", "Black"],
        accent_hex="#7E22CE",
        secondary_hex="#18181B",
        legacy_role_key="reviewer",
        responsibilities=[
            "Cross-check project requirements against implementation",
            "Verify technical claims, calculations, and API consistency",
            "Inspect test evidence independently without repeating Natasha",
            "Detect missing requirements and unsupported claims",
        ],
        required_outputs=[
            "Requirement traceability report",
            "Accuracy verification report",
            "Missing requirements",
            "Evidence references",
            "Inconsistency report",
            "Verification verdict",
        ],
        permissions=AgentPermissionProfile(
            allowed_actions=["read_only_verify"],
            denied_actions=[
                "modify_project_code",
                "modify_infrastructure",
                "unrestricted_system_access",
                "approve_own_repair",
            ],
            read_only=True,
            can_self_approve=False,
        ),
    ),
    "thor": AgentIdentitySpec(
        agent_id="thor",
        codename="Thor",
        character_name="Thor",
        functional_role="Infrastructure, System Operations & Reliability Engineer",
        department_name="ASGARDIAN INFRASTRUCTURE & RELIABILITY DIVISION",
        color_identity=["Asgardian Gold", "Royal Blue", "Silver"],
        accent_hex="#CA8A04",
        secondary_hex="#1D4ED8",
        legacy_role_key="reviewer",
        responsibilities=[
            "Monitor backend, frontend, and AI provider health",
            "Monitor CPU, RAM, and GPU usage where supported",
            "Identify resource bottlenecks and verify service recovery",
            "Evaluate operational reliability with read-only permissions by default",
        ],
        required_outputs=[
            "Infrastructure health report",
            "Resource utilization report",
            "Service availability report",
            "Performance findings",
            "Recovery verification",
            "Operational risk assessment",
        ],
        permissions=AgentPermissionProfile(
            allowed_actions=["monitor_infrastructure"],
            requires_approval_actions=["modify_infrastructure"],
            denied_actions=["modify_project_code", "unrestricted_system_access"],
            read_only=True,
            can_self_approve=False,
        ),
    ),
}
