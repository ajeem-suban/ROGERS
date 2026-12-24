"""Post-delivery bug reporting, diagnostic sanitization, Steve triage, and versioned repair."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from ..avengers.contracts import AgentId, AvengersRunRequest
from ..avengers.orchestrator import SteveRogersOrchestrator
from ..models import Project
from ..providers.base import AIProvider
from ..storage import ProjectStorage
from .service import PackagingError, create_delivery_package, next_semantic_version

BugCategory = Literal[
    "installation",
    "dependency",
    "configuration",
    "startup",
    "runtime",
    "functional_bug",
    "performance",
    "security",
    "deployment",
]

_SECRET_SCRUB_PATTERNS = [
    (re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"(sk-[A-Za-z0-9\-_]{16,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(gsk_[A-Za-z0-9\-_]{16,})"), "[REDACTED_GROQ_KEY]"),
    (re.compile(r"(hf_[A-Za-z0-9]{16,})"), "[REDACTED_HF_TOKEN]"),
    (re.compile(r"(ghp_[A-Za-z0-9]{20,})"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"(github_pat_[A-Za-z0-9_]{20,})"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"(AKIA[0-9A-Z]{16})"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"(xai-[A-Za-z0-9\-_]{16,})"), "[REDACTED_XAI_KEY]"),
    (re.compile(r"(cf[ua]t_[A-Za-z0-9_\-]{20,})"), "[REDACTED_CLOUDFLARE_TOKEN]"),
    (re.compile(r"((?:CLOUDFLARE_API_TOKEN|CF_API_TOKEN)\s*[=:]\s*)([^\s,;\"']+)", re.IGNORECASE), r"\1[REDACTED_CLOUDFLARE_TOKEN]"),
    (re.compile(r"((?:CLOUDFLARE_ACCOUNT_ID|CF_ACCOUNT_ID)\s*[=:]\s*)([A-Za-z0-9_\-]{8,128})", re.IGNORECASE), r"\1[REDACTED_CLOUDFLARE_ACCOUNT_ID]"),
    (re.compile(r"(api\.cloudflare\.com/client/v4/accounts/)([A-Za-z0-9_\-]{8,128})", re.IGNORECASE), r"\1[REDACTED_CLOUDFLARE_ACCOUNT_ID]"),
    (re.compile(r"(Bearer\s+[A-Za-z0-9\._\-]{12,})", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"((?:password|secret|token|api_key)\s*[=:]\s*)(?!\[REDACTED)([^\s,;\"']+)", re.IGNORECASE), r"\1[REDACTED]"),
]


def sanitize_diagnostics(text: Optional[str]) -> str:
    """Strips secrets, tokens, and passwords from user-submitted diagnostic text."""
    if not text:
        return ""
    cleaned = text
    for pattern, repl in _SECRET_SCRUB_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned[:12000]


class BugReportRequest(BaseModel):
    version: Optional[str] = None
    category: BugCategory = "functional_bug"
    description: str = Field(..., min_length=3, max_length=4000)
    error_message: Optional[str] = None
    logs: Optional[str] = None
    os_info: Optional[str] = None
    runtime_versions: Optional[str] = None
    failed_step: Optional[str] = None
    command_executed: Optional[str] = None
    reproduction_steps: Optional[str] = None
    auto_repair: bool = True


def triage_bug_specialists(category: BugCategory) -> tuple[List[AgentId], str]:
    """Steve Rogers classifies the bug and assigns the exact specialists that will run."""
    if category in ("dependency", "installation"):
        task_type = "full_lifecycle"
    elif category in ("configuration", "startup", "performance", "deployment"):
        task_type = "infrastructure"
    else:
        # security / functional_bug / runtime
        task_type = "repair"
    selected, _ = SteveRogersOrchestrator.plan_agents_for_task(task_type)
    return selected, task_type


async def handle_post_delivery_bug(
    project: Project,
    payload: BugReportRequest,
    override_provider: Optional[AIProvider] = None,
) -> Dict[str, Any]:
    """Sanitizes diagnostics, runs Steve's triage & repair workflow, and packages a new version if verified."""
    report_id = f"bug-{uuid.uuid4().hex[:8]}"
    target_version = payload.version or (
        project.package_metadata.version if project.package_metadata else "v1.0.0"
    )
    sanitized_desc = sanitize_diagnostics(payload.description)
    sanitized_err = sanitize_diagnostics(payload.error_message)
    sanitized_logs = sanitize_diagnostics(payload.logs)
    sanitized_cmd = sanitize_diagnostics(payload.command_executed)

    triaged_agents, task_type = triage_bug_specialists(payload.category)

    record: Dict[str, Any] = {
        "report_id": report_id,
        "project_id": project.id,
        "reported_version": target_version,
        "category": payload.category,
        "description": sanitized_desc,
        "error_message": sanitized_err,
        "logs": sanitized_logs,
        "os_info": sanitize_diagnostics(payload.os_info),
        "runtime_versions": sanitize_diagnostics(payload.runtime_versions),
        "failed_step": sanitize_diagnostics(payload.failed_step),
        "command_executed": sanitized_cmd,
        "reproduction_steps": sanitize_diagnostics(payload.reproduction_steps),
        "triaged_agents": triaged_agents,
        "status": "TRIAGED",
        "new_version": None,
        "repair_summary": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    if payload.auto_repair:
        guidance = (
            f"Post-delivery bug report ({report_id}) on {target_version} [{payload.category}]: "
            f"{sanitized_desc}\nError: {sanitized_err}\nCommand: {sanitized_cmd}\nLogs: {sanitized_logs}"
        )
        orchestrator = SteveRogersOrchestrator(override_provider=override_provider)
        state = await orchestrator.run_workflow(
            project,
            AvengersRunRequest(
                task_id=report_id,
                task_type=task_type,  # type: ignore[arg-type]
                guidance=guidance,
                max_repair_attempts=2,
            ),
        )
        bruce_out = state.agents.get("bruce_banner")
        changed_files = (
            bruce_out.last_output.files_changed
            if bruce_out and bruce_out.last_output
            else []
        )
        if state.status == "COMPLETED" and state.final_verdict == "APPROVED":
            new_ver = next_semantic_version(project, bump="patch")
            try:
                new_meta = create_delivery_package(
                    project,
                    version=new_ver,
                    reason=f"Bug fix ({report_id}): {sanitized_desc[:120]}",
                    repair_summary=bruce_out.last_output.analysis if bruce_out and bruce_out.last_output else "Verified repair",
                    changed_files=changed_files,
                )
                project.package_metadata = new_meta
                record["status"] = "RESOLVED_AND_PACKAGED"
                record["new_version"] = new_ver
                record["repair_summary"] = new_meta.download_url
            except PackagingError as exc:
                record["status"] = "REPAIRED_NOT_PACKAGED"
                record["repair_summary"] = str(exc)
        else:
            record["status"] = "REPAIR_BLOCKED"
            record["repair_summary"] = state.error_message or "Verification gates blocked release."

    project.bug_reports.append(record)
    ProjectStorage.save(project)
    return record
