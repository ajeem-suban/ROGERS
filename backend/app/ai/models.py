"""Structured schemas for AI Operating Modes, Role Assignments, and AI-to-AI Communication."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

OperatingMode = Literal["local", "online", "hybrid"]
AIRole = Literal[
    "architect",
    "developer",
    "reviewer",
    "security",
    "tester",
    "researcher",
    "documentation",
    "repair",
]

CORE_ROLES: List[AIRole] = ["architect", "developer", "reviewer"]
OPTIONAL_SPECIALIST_ROLES: List[AIRole] = [
    "security",
    "tester",
    "researcher",
    "documentation",
    "repair",
]


class RoleAssignment(BaseModel):
    role: AIRole
    provider_id: str = Field(..., min_length=1, max_length=64)
    model_id: str = Field(..., min_length=1, max_length=160)
    is_local: bool = False
    enabled: bool = True
    verified: bool = False
    last_verified_at: Optional[str] = None
    verification_error: Optional[str] = None
    fallback_provider_id: Optional[str] = None
    fallback_model_id: Optional[str] = None
    capabilities: List[str] = Field(
        default_factory=lambda: [
            "blueprint_generation",
            "task_implementation",
            "failure_analysis",
            "code_repair",
            "code_review",
        ]
    )


class HybridPrivacyPolicy(BaseModel):
    allow_cloud_source_code: bool = True
    allow_cloud_requirements: bool = True
    allow_cloud_test_output: bool = True
    redact_secrets_before_cloud: bool = True


class AITeamConfig(BaseModel):
    operating_mode: OperatingMode = "local"
    roles: Dict[str, RoleAssignment] = Field(default_factory=dict)
    privacy: HybridPrivacyPolicy = Field(default_factory=HybridPrivacyPolicy)
    num_ctx: int = Field(default=4096, ge=1024, le=131072)
    sequential_local_unload: bool = True
    max_repair_attempts: int = Field(default=3, ge=1, le=5)


class TeamValidationResult(BaseModel):
    valid: bool
    operating_mode: OperatingMode
    distinct_models_count: int = 0
    local_models_count: int = 0
    cloud_models_count: int = 0
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    role_statuses: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class AITaskRequest(BaseModel):
    request_id: str
    project_id: str
    task_id: str
    assigned_role: AIRole
    provider_id: str
    model_id: str
    operating_mode: OperatingMode
    task_instructions: str
    relevant_context: Dict[str, Any] = Field(default_factory=dict)
    required_output_format: str
    input_artifact_references: List[str] = Field(default_factory=list)
    timeout_seconds: float = 90.0


class AITaskResponse(BaseModel):
    request_id: str
    project_id: str
    task_id: str
    assigned_role: AIRole
    provider_id: str
    model_id: str
    operating_mode: OperatingMode
    execution_status: Literal["completed", "failed", "blocked", "timeout"]
    error_details: Optional[str] = None
    output_artifacts: Dict[str, Any] = Field(default_factory=dict)
    usage: Optional[Dict[str, int]] = None
    duration_ms: int = 0
    handed_off_to: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AICommunicationRecord(BaseModel):
    request_id: str
    project_id: str
    task_id: str
    assigned_role: str
    provider_id: str
    model_id: str
    operating_mode: OperatingMode
    required_output_format: str
    input_artifact_references: List[str] = Field(default_factory=list)
    execution_status: Literal["completed", "failed", "blocked", "timeout"]
    summary: str = ""
    error_details: Optional[str] = None
    usage: Optional[Dict[str, int]] = None
    duration_ms: int = 0
    handed_off_to: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
