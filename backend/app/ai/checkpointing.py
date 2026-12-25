"""Task Checkpointing, Explicit State Machine & Idempotency Guard for ROGERS 2.0.

Persists execution checkpoints inside the existing ProjectStorage DevelopmentTask structure.
Uses an in-process per-(project_id, task_id) asyncio lock to prevent concurrent duplicate execution.
"""

from __future__ import annotations

import hashlib
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Literal, Optional, Set

from pydantic import BaseModel, Field

TaskState = Literal[
    "pending",
    "queued",
    "in_progress",
    "interrupted",
    "failed",
    "recovering",
    "completed",
    "verified",
]

VALID_TASK_TRANSITIONS: Dict[str, Set[str]] = {
    "pending": {"queued", "in_progress", "interrupted", "failed"},
    "queued": {"in_progress", "interrupted", "failed", "pending"},
    "in_progress": {"completed", "verified", "interrupted", "failed"},
    "interrupted": {"recovering", "queued", "in_progress", "pending", "failed"},
    "failed": {"recovering", "queued", "in_progress", "pending"},
    "recovering": {"in_progress", "completed", "verified", "interrupted", "failed"},
    "completed": {"verified", "recovering", "in_progress", "pending"},
    "verified": {"recovering", "pending"},
}


class TaskCheckpoint(BaseModel):
    mission_id: str
    task_id: str
    execution_id: str
    status: TaskState = "pending"
    current_step: str = "initialized"
    completed_subtasks: List[str] = Field(default_factory=list)
    pending_subtasks: List[str] = Field(default_factory=list)
    generated_files: List[str] = Field(default_factory=list)
    file_checksums: Dict[str, str] = Field(default_factory=dict)
    previous_summary: Optional[str] = None
    provider_id: Optional[str] = None
    model_id: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    retry_count: int = 0
    last_successful_checkpoint: Optional[str] = None
    last_sanitized_error: Optional[str] = None
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class InvalidStateTransitionError(ValueError):
    """Raised when attempting an illegal task state transition."""


def validate_state_transition(current: str, target: str) -> str:
    curr = (current or "pending").strip().lower()
    tgt = (target or "").strip().lower()
    if curr == tgt:
        return tgt
    # Map legacy task statuses cleanly into the explicit state machine
    legacy_map = {
        "inspecting": "in_progress",
        "implementing": "in_progress",
        "validating": "in_progress",
        "testing": "in_progress",
        "repairing": "recovering",
    }
    curr_norm = legacy_map.get(curr, curr)
    allowed = VALID_TASK_TRANSITIONS.get(curr_norm, {"pending", "in_progress", "failed"})
    if tgt not in allowed:
        raise InvalidStateTransitionError(
            f"Invalid task state transition from '{current}' to '{target}'."
        )
    return tgt


def compute_file_checksums(project_dir: Path, rel_paths: List[str]) -> Dict[str, str]:
    checksums: Dict[str, str] = {}
    root = project_dir.resolve()
    for rel in rel_paths:
        try:
            target = (root / rel).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                continue
            checksums[rel] = hashlib.sha256(target.read_bytes()).hexdigest()[:16]
        except OSError:
            continue
    return checksums


class TaskExecutionGuard:
    """Prevents concurrent duplicate execution of the same (project_id, task_id)."""

    _lock = threading.Lock()
    _active: Set[str] = set()

    @classmethod
    def acquire(cls, project_id: str, task_id: str) -> bool:
        key = f"{project_id}::{task_id}"
        with cls._lock:
            if key in cls._active:
                return False
            cls._active.add(key)
            return True

    @classmethod
    def release(cls, project_id: str, task_id: str) -> None:
        key = f"{project_id}::{task_id}"
        with cls._lock:
            cls._active.discard(key)

    @classmethod
    def is_running(cls, project_id: str, task_id: str) -> bool:
        key = f"{project_id}::{task_id}"
        with cls._lock:
            return key in cls._active
