"""Real-time mission event bus (SSE + polling) and Red Siren issue lifecycle tracker."""

from __future__ import annotations

import asyncio
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

SeverityLevel = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
SirenStatus = Literal["DETECTED", "UNDER_REPAIR", "VALIDATING", "RESOLVED"]

SIRENS_DIR = Path(os.getenv("ROGERS_DATA_DIR", "data")) / "sirens"
EVENTS_DIR = Path(os.getenv("ROGERS_DATA_DIR", "data")) / "events"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_metadata(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Strips any accidental secret-like keys before emitting to SSE clients."""
    if not meta:
        return {}
    blocked = ("key", "secret", "token", "password", "credential", "auth")
    clean: Dict[str, Any] = {}
    for k, v in meta.items():
        lower = str(k).lower()
        if any(b in lower for b in blocked):
            continue
        clean[k] = v
    return clean


class MissionEvent(BaseModel):
    id: str
    seq: int
    project_id: str
    timestamp: str = Field(default_factory=_utc_now)
    event_type: str
    stage: str = "system"
    message: str
    agent: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RedSirenIssue(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    project_id: str
    title: str
    description: str
    severity: SeverityLevel = "HIGH"
    affected_component: str = "unknown"
    task_id: Optional[str] = None
    assigned_developer: str = "Hulk Repair Unit (Developer AI)"
    detection_source: str = "automated_testing"
    detected_at: str = Field(default_factory=_utc_now)
    status: SirenStatus = "DETECTED"
    repair_info: Optional[str] = None
    validation_result: Optional[str] = None
    validation_passed: bool = False
    resolved_at: Optional[str] = None


class MissionEventBus:
    """Durable per-project event bus (JSONL-backed + in-memory SSE) supporting SSE streaming and polling fallback."""

    _lock = threading.Lock()
    _events: Dict[str, List[MissionEvent]] = {}
    _seq: Dict[str, int] = {}
    _subscribers: Dict[str, List[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
    _max_history = 200

    @classmethod
    def _event_file(cls, project_id: str) -> Path:
        safe_id = "".join(c for c in project_id if c.isalnum() or c in "-_")
        return EVENTS_DIR / f"{safe_id}.jsonl"

    @classmethod
    def _ensure_loaded_unlocked(cls, project_id: str) -> List[MissionEvent]:
        if project_id in cls._events:
            return cls._events[project_id]
        path = cls._event_file(project_id)
        loaded: List[MissionEvent] = []
        if path.is_file():
            try:
                for line in path.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    loaded.append(MissionEvent.model_validate_json(line))
            except Exception:
                loaded = []
        if len(loaded) > cls._max_history:
            loaded = loaded[-cls._max_history :]
        cls._events[project_id] = loaded
        cls._seq[project_id] = loaded[-1].seq if loaded else 0
        return loaded

    @classmethod
    def emit(
        cls,
        project_id: str,
        event_type: str,
        message: str,
        stage: str = "system",
        agent: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MissionEvent:
        with cls._lock:
            history = cls._ensure_loaded_unlocked(project_id)
            next_seq = cls._seq.get(project_id, 0) + 1
            cls._seq[project_id] = next_seq
            event = MissionEvent(
                id=f"{project_id}:{next_seq}",
                seq=next_seq,
                project_id=project_id,
                event_type=event_type,
                stage=stage,
                message=message,
                agent=agent,
                provider=provider,
                model=model,
                metadata=_sanitize_metadata(metadata),
            )
            history.append(event)
            if len(history) > cls._max_history:
                cls._events[project_id] = history[-cls._max_history :]

            try:
                EVENTS_DIR.mkdir(parents=True, exist_ok=True)
                with open(cls._event_file(project_id), "a", encoding="utf-8") as f:
                    f.write(event.model_dump_json() + "\n")
            except Exception:
                pass

            subs = list(cls._subscribers.get(project_id, []))

        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                pass
        return event

    @classmethod
    def get_events(cls, project_id: str, after_seq: int = 0) -> List[MissionEvent]:
        with cls._lock:
            history = cls._ensure_loaded_unlocked(project_id)
            return [e for e in history if e.seq > after_seq]

    @classmethod
    def clear_project(cls, project_id: str) -> None:
        with cls._lock:
            cls._events.pop(project_id, None)
            cls._seq.pop(project_id, None)
            path = cls._event_file(project_id)
            if path.is_file():
                try:
                    path.unlink()
                except Exception:
                    pass

    @classmethod
    async def subscribe(
        cls,
        project_id: str,
        last_event_id: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        after_seq = 0
        if last_event_id and ":" in last_event_id:
            try:
                after_seq = int(last_event_id.rsplit(":", 1)[1])
            except ValueError:
                after_seq = 0

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        with cls._lock:
            history = cls._ensure_loaded_unlocked(project_id)
            backlog = [e for e in history if e.seq > after_seq]
            cls._subscribers.setdefault(project_id, []).append((loop, queue))

        try:
            # Send initial connected comment + any missed events
            yield f"event: connected\ndata: {json.dumps({'project_id': project_id, 'after_seq': after_seq})}\n\n"
            for ev in backlog:
                yield f"id: {ev.id}\nevent: mission_event\ndata: {ev.model_dump_json()}\n\n"

            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"id: {ev.id}\nevent: mission_event\ndata: {ev.model_dump_json()}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            with cls._lock:
                subs = cls._subscribers.get(project_id, [])
                cls._subscribers[project_id] = [
                    pair for pair in subs if pair[1] is not queue
                ]


class RedSirenStore:
    """Persists and manages Red Siren alerts per project."""

    _lock = threading.Lock()

    @classmethod
    def _file_path(cls, project_id: str) -> Path:
        safe_id = "".join(c for c in project_id if c.isalnum() or c in "-_")
        return SIRENS_DIR / f"{safe_id}.json"

    @classmethod
    def list_issues(cls, project_id: str) -> List[RedSirenIssue]:
        with cls._lock:
            path = cls._file_path(project_id)
            if not path.is_file():
                return []
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                return [RedSirenIssue(**item) for item in raw]
            except Exception:
                return []

    @classmethod
    def _save_issues(cls, project_id: str, issues: List[RedSirenIssue]) -> None:
        SIRENS_DIR.mkdir(parents=True, exist_ok=True)
        path = cls._file_path(project_id)
        tmp_path = path.with_suffix(".tmp")
        data = [item.model_dump() for item in issues]
        tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp_path.replace(path)

    @classmethod
    def record_issue(
        cls,
        project_id: str,
        title: str,
        description: str,
        severity: SeverityLevel = "HIGH",
        affected_component: str = "unknown",
        task_id: Optional[str] = None,
        detection_source: str = "automated_testing",
        assigned_developer: str = "Hulk Repair Unit (Developer AI)",
    ) -> RedSirenIssue:
        with cls._lock:
            issues = cls._load_unlocked(project_id)
            # Update existing unresolved issue for same task/component if present
            for existing in issues:
                if (
                    existing.status != "RESOLVED"
                    and existing.affected_component == affected_component
                    and existing.task_id == task_id
                    and existing.title == title
                ):
                    existing.description = description
                    existing.severity = severity
                    existing.detection_source = detection_source
                    cls._save_issues(project_id, issues)
                    return existing

            issue = RedSirenIssue(
                project_id=project_id,
                title=title,
                description=description,
                severity=severity,
                affected_component=affected_component,
                task_id=task_id,
                detection_source=detection_source,
                assigned_developer=assigned_developer,
            )
            issues.append(issue)
            cls._save_issues(project_id, issues)

        MissionEventBus.emit(
            project_id=project_id,
            event_type="siren_detected",
            stage="testing",
            message=f"RED SIREN [{severity}]: {title} ({affected_component})",
            agent="tester",
            metadata={"issue_id": issue.id, "severity": severity, "component": affected_component},
        )
        return issue

    @classmethod
    def _load_unlocked(cls, project_id: str) -> List[RedSirenIssue]:
        path = cls._file_path(project_id)
        if not path.is_file():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return [RedSirenIssue(**item) for item in raw]
        except Exception:
            return []

    @classmethod
    def update_issue(
        cls,
        project_id: str,
        issue_id: str,
        *,
        status: Optional[SirenStatus] = None,
        repair_info: Optional[str] = None,
        validation_result: Optional[str] = None,
        validation_passed: Optional[bool] = None,
    ) -> Optional[RedSirenIssue]:
        with cls._lock:
            issues = cls._load_unlocked(project_id)
            target: Optional[RedSirenIssue] = None
            for issue in issues:
                if issue.id == issue_id:
                    if status == "RESOLVED" and not (validation_passed or issue.validation_passed):
                        raise ValueError("Cannot resolve a Red Siren issue without passing validation.")
                    if status is not None:
                        issue.status = status
                    if repair_info is not None:
                        issue.repair_info = repair_info
                    if validation_result is not None:
                        issue.validation_result = validation_result
                    if validation_passed is not None:
                        issue.validation_passed = validation_passed
                    if issue.status == "RESOLVED" and not issue.resolved_at:
                        issue.resolved_at = _utc_now()
                    target = issue
                    break
            if target is not None:
                cls._save_issues(project_id, issues)
            return target
