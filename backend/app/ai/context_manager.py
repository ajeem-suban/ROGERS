"""Shared Project Context and Memory Manager for multi-AI collaboration."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..models import Project, DevelopmentTask

_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9\-_]{16,})"),
    re.compile(r"(gsk_[A-Za-z0-9\-_]{16,})"),
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(hf_[A-Za-z0-9]{16,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]

_DEFAULT_MAX_FILES = 14
_DEFAULT_MAX_FILE_CHARS = 8000
_DEFAULT_MAX_TOTAL_CHARS = 32000


def redact_secrets(text: str) -> str:
    """Redacts common credential patterns before sending context to cloud providers."""
    masked = text
    for pattern in _SECRET_PATTERNS:
        masked = pattern.sub("[REDACTED_SECRET]", masked)
    return masked


class ProjectContextManager:
    """
    Selects relevant, project-scoped context for Architect, Developer, and Reviewer AIs.
    Invalidates cached file snapshots when source files change.
    """

    _context_versions: Dict[str, str] = {}

    @classmethod
    def invalidate_project_context(cls, project_id: str) -> None:
        """Marks cached context for a project as stale after source code changes."""
        cls._context_versions.pop(project_id, None)

    @classmethod
    def compute_workspace_fingerprint(cls, project_dir: Path) -> str:
        """Computes a lightweight fingerprint of workspace source files."""
        if not project_dir.exists():
            return "empty"
        h = hashlib.sha256()
        for p in sorted(project_dir.rglob("*")):
            if not p.is_file():
                continue
            if any(part in (".git", ".rogers", "node_modules", "__pycache__", ".venv") for part in p.parts):
                continue
            try:
                stat = p.stat()
                h.update(f"{p.relative_to(project_dir)}:{stat.st_size}:{stat.st_mtime_ns};".encode("utf-8"))
            except OSError:
                continue
        fp = h.hexdigest()[:16]
        return fp

    @classmethod
    def list_workspace_files(cls, project_dir: Path) -> List[str]:
        if not project_dir.exists():
            return []
        files: List[str] = []
        for p in sorted(project_dir.rglob("*")):
            if not p.is_file():
                continue
            if any(part in (".git", ".rogers", "node_modules", "__pycache__", ".venv", "dist") for part in p.parts):
                continue
            files.append(str(p.relative_to(project_dir)).replace("\\", "/"))
        return files

    @classmethod
    def select_relevant_files(
        cls,
        project_dir: Path,
        task: Optional[DevelopmentTask] = None,
        extra_paths: Optional[List[str]] = None,
        max_files: int = _DEFAULT_MAX_FILES,
        max_total_chars: int = _DEFAULT_MAX_TOTAL_CHARS,
    ) -> Dict[str, str]:
        """
        Selects the most relevant files for a task without dumping the entire repo.
        """
        if not project_dir.exists():
            return {}

        all_files = cls.list_workspace_files(project_dir)
        priority_anchors = [
            "backend/app/main.py",
            "backend/app/models.py",
            "backend/requirements.txt",
            "backend/tests/test_api.py",
            "package.json",
            "frontend/package.json",
            "frontend/src/App.tsx",
        ]

        keywords: List[str] = []
        if task:
            raw_kw = re.findall(r"[a-zA-Z0-9_]{3,}", f"{task.title} {task.description}".lower())
            keywords = list(dict.fromkeys(raw_kw))

        scored: List[Tuple[int, str]] = []
        extra_set = set(extra_paths or [])
        for rel in all_files:
            if rel.endswith((".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".zip", ".db", ".sqlite")):
                continue
            score = 0
            if rel in extra_set:
                score += 100
            if rel in priority_anchors:
                score += 50
            if "test" in rel.lower():
                score += 20
            rel_lower = rel.lower()
            for kw in keywords:
                if kw in rel_lower:
                    score += 15
            if rel.startswith("backend/app/") or rel.startswith("src/") or rel.startswith("frontend/src/"):
                score += 10
            scored.append((score, rel))

        scored.sort(key=lambda item: (-item[0], item[1]))

        selected: Dict[str, str] = {}
        total_chars = 0
        for _, rel in scored:
            if len(selected) >= max_files:
                break
            file_path = project_dir / rel
            if not file_path.is_file():
                continue
            try:
                content = file_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if len(content) > _DEFAULT_MAX_FILE_CHARS:
                content = content[:_DEFAULT_MAX_FILE_CHARS] + "\n# [truncated for context budget]"
            if total_chars + len(content) > max_total_chars and selected:
                continue
            selected[rel] = content
            total_chars += len(content)

        return selected

    @classmethod
    def build_architect_context(
        cls,
        project: Project,
        target_stage: str,
        stage_sequence: List[Tuple[str, str]],
        guidance: Optional[str] = None,
    ) -> Dict[str, Any]:
        context: Dict[str, Any] = {
            "project_id": project.id,
            "project_name": project.name,
            "project_idea": project.idea,
            "target_stage": target_stage,
            "previous_stages": {},
        }
        if guidance:
            context["user_guidance"] = guidance
        for stage_name, _ in stage_sequence:
            if stage_name == target_stage:
                continue
            stage_data = (project.stages or {}).get(stage_name)
            if stage_data and (stage_data.user_modifications or stage_data.output):
                context["previous_stages"][stage_name] = (
                    stage_data.user_modifications or stage_data.output
                )
        return context

    @classmethod
    def build_developer_context(
        cls,
        project: Project,
        project_dir: Path,
        task: DevelopmentTask,
        review_feedback: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        file_tree = cls.list_workspace_files(project_dir)
        relevant_files = cls.select_relevant_files(project_dir, task=task)
        fp = cls.compute_workspace_fingerprint(project_dir)
        cls._context_versions[project.id] = fp

        bp = project.blueprint
        repair_history = []
        if task.implementation_result and task.implementation_result.repair_attempts:
            repair_history = [
                {
                    "attempt": r.attempt_number,
                    "summary": r.summary,
                    "root_cause": r.failure_analysis.root_cause if r.failure_analysis else None,
                    "test_status": r.test_result.status,
                }
                for r in task.implementation_result.repair_attempts[-3:]
            ]

        context: Dict[str, Any] = {
            "project_id": project.id,
            "project_name": project.name,
            "workspace_fingerprint": fp,
            "requirements": bp.requirements[:12] if bp else [],
            "tech_stack": bp.tech_stack.model_dump() if bp else {},
            "architecture": bp.architecture.model_dump() if bp else {},
            "file_structure": file_tree[:80],
            "repair_history": repair_history,
        }
        if review_feedback:
            context["reviewer_feedback"] = review_feedback

        return context, relevant_files

    @classmethod
    def build_reviewer_context(
        cls,
        project: Project,
        task: DevelopmentTask,
    ) -> Dict[str, Any]:
        bp = project.blueprint
        return {
            "project_id": project.id,
            "project_name": project.name,
            "task_id": task.id,
            "task_title": task.title,
            "task_description": task.description,
            "requirements": bp.requirements[:12] if bp else [],
            "tech_stack": bp.tech_stack.model_dump() if bp else {},
            "architecture": bp.architecture.model_dump() if bp else {},
        }

    @classmethod
    def sanitize_for_cloud(
        cls,
        payload: Any,
        allow_source_code: bool = True,
        allow_requirements: bool = True,
        allow_test_output: bool = True,
        redact: bool = True,
    ) -> Any:
        """Applies privacy policy and secret redaction before cloud AI transmission."""
        if isinstance(payload, str):
            return redact_secrets(payload) if redact else payload
        if isinstance(payload, list):
            return [
                cls.sanitize_for_cloud(
                    item,
                    allow_source_code=allow_source_code,
                    allow_requirements=allow_requirements,
                    allow_test_output=allow_test_output,
                    redact=redact,
                )
                for item in payload
            ]
        if isinstance(payload, dict):
            cleaned: Dict[str, Any] = {}
            for k, v in payload.items():
                if not allow_source_code and k in ("relevant_files", "proposed_changes"):
                    cleaned[k] = {"_redacted_by_privacy_policy": "Source code sharing with cloud disabled."}
                    continue
                if not allow_requirements and k in ("requirements", "project_idea"):
                    cleaned[k] = "[REDACTED_BY_PRIVACY_POLICY]"
                    continue
                if not allow_test_output and k in ("test_output", "stdout", "stderr"):
                    cleaned[k] = "[REDACTED_BY_PRIVACY_POLICY]"
                    continue
                cleaned[k] = cls.sanitize_for_cloud(
                    v,
                    allow_source_code=allow_source_code,
                    allow_requirements=allow_requirements,
                    allow_test_output=allow_test_output,
                    redact=redact,
                )
            return cleaned
        return payload
