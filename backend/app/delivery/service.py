from __future__ import annotations

import os
import hashlib
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Set

from ..models import Project
from ..git.service import scan_file_for_secret_risk
from ..scaffolder import GENERATED_BASE_DIR, resolve_project_dir, slugify
from .install_guide import build_installation_guide
from .models import (
    DeliveryPackageMetadata,
    DeliveryVersionRecord,
    MissionReport,
    VerificationSummary,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DIST_PACKAGES_DIR = REPO_ROOT / "dist_packages"

EXCLUDED_DIR_NAMES: Set[str] = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".rogers",
    ".pytest_cache",
    "node_modules",
    ".idea",
    ".vscode",
    "dist",
    "build"
}

EXCLUDED_FILE_EXTENSIONS: Set[str] = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}

EXCLUDED_EXACT_FILES: Set[str] = {
    ".env",
    ".DS_Store",
    "Thumbs.db",
    "id_rsa",
    "id_ed25519",
}


class PackagingError(Exception):
    """Raised when packaging verification gates fail or archive cannot be built."""
    pass


def compute_file_sha256(filepath: Path) -> str:
    """Computes the SHA-256 checksum of a file."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def should_include_path(path: Path, root_dir: Path) -> bool:
    """
    Determines if a given file or directory should be included in the clean delivery package.
    Strictly excludes caches, virtual environments, .git metadata, and actual .env secrets.
    """
    rel = path.relative_to(root_dir)
    parts = rel.parts

    for part in parts:
        if part in EXCLUDED_DIR_NAMES:
            return False

    if path.is_symlink():
        return False

    if path.is_file():
        name = path.name
        if name in EXCLUDED_EXACT_FILES or name.startswith(".env.") and name != ".env.example":
            return False
        if path.suffix.lower() in EXCLUDED_FILE_EXTENSIONS:
            return False

    return True


def verify_zip_archive_integrity(package_path: Path) -> None:
    """Runs CRC testzip() and safe clean-directory extraction verification."""
    with zipfile.ZipFile(package_path, "r") as zf:
        corrupt_member = zf.testzip()
        if corrupt_member is not None:
            raise PackagingError(f"Archive integrity check failed on member '{corrupt_member}'.")
        names = zf.namelist()
        if not names:
            raise PackagingError("Archive integrity check failed: ZIP archive is empty.")
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir).resolve()
            for info in zf.infolist():
                # Reject symlinks (Unix external_attr 0o120000) and path traversal
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise PackagingError(f"Archive security check failed: symlink '{info.filename}' detected.")
                member_target = (tmp_root / info.filename).resolve()
                if not member_target.is_relative_to(tmp_root):
                    raise PackagingError(f"Archive security check failed: path traversal in '{info.filename}'.")
            zf.extractall(tmp_root)


def next_semantic_version(project: Project, bump: str = "patch") -> str:
    """Computes next semantic version (e.g. v1.0.0 -> v1.0.1) without overwriting prior versions."""
    if not project.package_versions:
        return "v1.0.0"
    latest = project.package_versions[-1].version.lstrip("v")
    parts = [int(p) if p.isdigit() else 0 for p in latest.split(".")]
    while len(parts) < 3:
        parts.append(0)
    major, minor, patch = parts[0], parts[1], parts[2]
    if bump == "minor":
        return f"v{major}.{minor + 1}.0"
    return f"v{major}.{minor}.{patch + 1}"


def _derive_security_audit(project: Project) -> Dict[str, Any]:
    """Derives truthful security audit results from recorded task and Avengers evidence."""
    audit: Dict[str, bool] = {
        "project_root_locked": False,
        "path_traversal_blocked": False,
        "git_access_blocked": False,
        "snapshot_protection_active": False,
        "shell_execution_blocked": False,
        "write_target_validated": False,
        "security_scan_executed": False,
        "security_scan_clean": False,
    }
    natasha_findings: List[Dict[str, Any]] = []
    if project.blueprint and project.blueprint.development_tasks:
        for t in project.blueprint.development_tasks:
            if t.implementation_result and t.implementation_result.security_checks:
                audit.update(t.implementation_result.security_checks)

    avengers_state = (project.mission_state or {}).get("avengers_v2") if project.mission_state else None
    if isinstance(avengers_state, dict):
        natasha_out = (avengers_state.get("agents") or {}).get("natasha_romanoff", {}).get("last_output") or {}
        evidence = natasha_out.get("evidence") or {}
        if "security_findings" in evidence:
            audit["security_scan_executed"] = True
            natasha_findings = list(evidence.get("security_findings") or [])
            has_blocking = bool(evidence.get("red_siren_triggered")) or any(
                f.get("severity") in ("CRITICAL", "HIGH") for f in natasha_findings
            )
            audit["security_scan_clean"] = not has_blocking
    return {"checks": audit, "findings": natasha_findings}


def generate_verification_report_markdown(project: Project, verification: VerificationSummary) -> str:
    """Generates an embedded VERIFICATION_REPORT.md for the delivery archive."""
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    bp = project.blueprint
    tech = bp.tech_stack if bp else None
    arch = bp.architecture if bp else None
    sec_info = _derive_security_audit(project)
    sec_checks = sec_info["checks"]
    sec_findings = sec_info["findings"]

    def _badge(flag: bool, executed: bool = True) -> str:
        if not executed:
            return "`NOT_RUN`"
        return "`PASSED`" if flag else "`FAILED`"

    lines = [
        "# 🛡️ ROGERS MISSION VERIFICATION REPORT",
        "",
        f"**Project Name:** {project.name}  ",
        f"**Mission ID:** `{project.id}`  ",
        f"**Generated:** {timestamp}  ",
        f"**Verification Status:** **{verification.status.upper()}**  ",
        "",
        "---",
        "",
        "## 1. MISSION SPECIFICATION & ARCHITECTURE",
        "",
        f"**Executive Summary:**  \n{bp.summary if bp else project.idea}",
        "",
        "### Selected Technology Stack",
        f"- **Frontend:** {tech.frontend if tech else 'N/A'}",
        f"- **Backend:** {tech.backend if tech else 'N/A'}",
        f"- **Database:** {tech.database if tech else 'N/A'}",
        f"- **AI / Intelligence:** {tech.ai if tech else 'N/A'}",
        "",
        "### System Components",
    ]

    if arch and arch.components:
        for comp in arch.components:
            lines.append(f"- {comp}")
    else:
        lines.append("- Core Application Server")

    lines.extend([
        "",
        "---",
        "",
        "## 2. DEFENSE ARCHITECTURE & SECURITY AUDIT",
        "",
        "ROGERS enforces strict sandbox protections during all code implementation and testing cycles:",
        "",
        "| Security Guarantee | Status | Verification Protocol |",
        "| :--- | :---: | :--- |",
        f"| **Project Root Lock** | {_badge(sec_checks.get('project_root_locked', False))} | Path safety checks lock all operations within scaffolded project root |",
        f"| **Path Traversal Shield** | {_badge(sec_checks.get('path_traversal_blocked', False))} | Directory traversal (`..`), drive prefixes, and UNC paths blocked |",
        f"| **Version Control Defense** | {_badge(sec_checks.get('git_access_blocked', False))} | Git repository root and `.git` tampering strictly blocked |",
        f"| **Pre-Modification Snapshot** | {_badge(sec_checks.get('snapshot_protection_active', False))} | Automated rollback checkpoints captured prior to code mutation |",
        f"| **Arbitrary Shell Shield** | {_badge(sec_checks.get('shell_execution_blocked', False))} | Freeform shell execution forbidden; pytest & compiler restricted |",
        f"| **Secret & Credential Sanitization** | {_badge(sec_checks.get('security_scan_clean', False), sec_checks.get('security_scan_executed', False))} | Static secret scan + live `.env` exclusion from delivery archive |",
        "",
    ])

    if sec_findings:
        lines.append("### Security Findings")
        for finding in sec_findings:
            lines.append(
                f"- **[{finding.get('severity', 'UNKNOWN')}]** `{finding.get('file', 'unknown')}`: {finding.get('finding', '')}"
            )
        lines.append("")

    lines.extend([
        "---",
        "",
        "## 3. AUTOMATED TEST & VERIFICATION METRICS",
        "",
        f"- **Total Development Tasks:** {verification.total_tasks}",
        f"- **Tasks Verified with Tests:** {verification.verified_tasks}",
        f"- **Tasks Completed (No Tests):** {verification.completed_tasks}",
        f"- **Tasks Failed:** {verification.failed_tasks}",
        f"- **Automated Tests Executed:** {verification.tests_discovered}",
        f"- **Tests Passing:** {verification.tests_passed}",
        f"- **Tests Failing:** {verification.tests_failed}",
        f"- **Test Suite Pass Rate:** {verification.pass_rate_percent:.1f}%",
        "",
        "### Verified Development Tasks",
        ""
    ])

    if bp and bp.development_tasks:
        for idx, task in enumerate(bp.development_tasks, 1):
            t_status = task.status.upper()
            lines.append(f"#### {idx}. [{t_status}] {task.title}")
            lines.append(f"- **Priority:** {task.priority}")
            lines.append(f"- **Description:** {task.description}")
            if task.implementation_result:
                ir = task.implementation_result
                lines.append(f"- **Files Modified:** {', '.join(ir.files_changed) if ir.files_changed else 'None'}")
                if ir.test_result:
                    tr = ir.test_result
                    lines.append(f"- **Test Status:** {tr.status.upper()} ({tr.tests_passed}/{tr.tests_total} passed in {tr.duration_seconds:.2f}s)")
                if ir.repair_attempts:
                    lines.append(f"- **Self-Healing Repairs:** {len(ir.repair_attempts)} bounded attempt(s) applied")
            lines.append("")
    else:
        lines.append("No development tasks recorded.\n")

    lines.extend([
        "---",
        "",
        "## 4. LOCAL EXECUTION & DEPLOYMENT INSTRUCTIONS",
        "",
        "### Backend Quickstart",
        "```bash",
        "# 1. Navigate to backend directory",
        "cd backend",
        "",
        "# 2. Create and activate a virtual environment",
        "python -m venv .venv",
        "source .venv/bin/activate  # Or on Windows: .venv\\Scripts\\activate",
        "",
        "# 3. Install dependencies",
        "pip install -r requirements.txt",
        "",
        "# 4. Copy configuration template",
        "cp .env.example .env",
        "",
        "# 5. Run the automated test suite",
        "pytest tests/ -v",
        "",
        "# 6. Launch the development server",
        "uvicorn app.main:app --reload --port 8000",
        "```",
        "",
        "### Frontend Quickstart",
        "```bash",
        "cd frontend",
        "npm install",
        "npm run dev",
        "```",
        "",
        "---",
        "",
        "> *ROGERS MISSION CONTROL — VERIFIED & READY FOR DELIVERY*",
        "> *\"I CAN DO THIS ALL DAY.\"*"
    ])

    return "\n".join(lines)


def get_verification_summary(project: Project) -> VerificationSummary:
    """Computes an honest, truthful verification summary from actual project state."""
    avengers_state = (project.mission_state or {}).get("avengers_v2") if project.mission_state else None
    if not project.blueprint or not project.blueprint.development_tasks:
        if isinstance(avengers_state, dict) and avengers_state.get("status") == "COMPLETED":
            natasha_out = (avengers_state.get("agents") or {}).get("natasha_romanoff", {}).get("last_output") or {}
            exec_res = (natasha_out.get("evidence") or {}).get("executed_test_results") or {}
            passed = int(exec_res.get("tests_passed", 0))
            failed_t = int(exec_res.get("tests_failed", 0))
            total_t = int(exec_res.get("tests_total", 0))
            if total_t > 0 and failed_t == 0:
                av_status = "verified"
                pass_rate = round((passed / total_t) * 100.0, 1)
                v_tasks, c_tasks = 1, 0
            elif failed_t > 0:
                av_status = "failed"
                pass_rate = round((passed / total_t) * 100.0, 1) if total_t > 0 else 0.0
                v_tasks, c_tasks = 0, 0
            else:
                av_status = "unverified"
                pass_rate = 0.0
                v_tasks, c_tasks = 0, 1
            return VerificationSummary(
                total_tasks=1,
                verified_tasks=v_tasks,
                completed_tasks=c_tasks,
                failed_tasks=1 if failed_t > 0 else 0,
                pending_tasks=0,
                tests_discovered=total_t,
                tests_passed=passed,
                tests_failed=failed_t,
                pass_rate_percent=pass_rate,
                status=av_status,
            )
        return VerificationSummary(
            total_tasks=0,
            verified_tasks=0,
            completed_tasks=0,
            failed_tasks=0,
            pending_tasks=0,
            tests_discovered=0,
            tests_passed=0,
            tests_failed=0,
            pass_rate_percent=0.0,
            status="unverified"
        )

    tasks = project.blueprint.development_tasks
    total = len(tasks)
    verified = sum(1 for t in tasks if t.status == "verified")
    completed = sum(1 for t in tasks if t.status == "completed")
    failed = sum(1 for t in tasks if t.status == "failed")
    pending = sum(1 for t in tasks if t.status in ("pending", "inspecting", "implementing", "validating", "testing", "repairing"))

    tests_discovered = 0
    tests_passed = 0
    tests_failed = 0

    for t in tasks:
        if t.implementation_result and t.implementation_result.test_result:
            tr = t.implementation_result.test_result
            tests_discovered += tr.tests_total
            tests_passed += tr.tests_passed
            tests_failed += tr.tests_failed

    pass_rate = 0.0
    if tests_discovered > 0:
        pass_rate = round((tests_passed / tests_discovered) * 100.0, 1)

    # If Avengers v2 workflow completed & approved the project, reflect its verified test metrics
    if (
        verified == 0
        and completed == 0
        and failed == 0
        and isinstance(avengers_state, dict)
        and avengers_state.get("status") == "COMPLETED"
    ):
        natasha_out = (avengers_state.get("agents") or {}).get("natasha_romanoff", {}).get("last_output") or {}
        exec_res = (natasha_out.get("evidence") or {}).get("executed_test_results") or {}
        passed_t = int(exec_res.get("tests_passed", 0))
        failed_t = int(exec_res.get("tests_failed", 0))
        total_t = int(exec_res.get("tests_total", 0))
        if total_t > 0 and failed_t == 0:
            av_status = "verified"
            av_pass_rate = round((passed_t / total_t) * 100.0, 1)
            v_tasks, c_tasks = max(total, 1), 0
        elif failed_t > 0:
            av_status = "failed"
            av_pass_rate = round((passed_t / total_t) * 100.0, 1) if total_t > 0 else 0.0
            v_tasks, c_tasks = 0, 0
        else:
            av_status = "unverified"
            av_pass_rate = 0.0
            v_tasks, c_tasks = 0, max(total, 1)
        return VerificationSummary(
            total_tasks=max(total, 1),
            verified_tasks=v_tasks,
            completed_tasks=c_tasks,
            failed_tasks=1 if failed_t > 0 else 0,
            pending_tasks=0,
            tests_discovered=total_t,
            tests_passed=passed_t,
            tests_failed=failed_t,
            pass_rate_percent=av_pass_rate,
            status=av_status,
        )

    # Determine aggregate status
    if failed > 0:
        agg_status = "failed"
    elif verified > 0:
        agg_status = "verified"
    elif completed > 0:
        agg_status = "completed"
    else:
        agg_status = "unverified"

    return VerificationSummary(
        total_tasks=total,
        verified_tasks=verified,
        completed_tasks=completed,
        failed_tasks=failed,
        pending_tasks=pending,
        tests_discovered=tests_discovered,
        tests_passed=tests_passed,
        tests_failed=tests_failed,
        pass_rate_percent=pass_rate,
        status=agg_status
    )


def create_delivery_package(
    project: Project,
    version: Optional[str] = None,
    reason: str = "Initial delivery",
    repair_summary: Optional[str] = None,
    changed_files: Optional[List[str]] = None,
) -> DeliveryPackageMetadata:
    """
    Creates a secure, clean delivery package archive (.zip) of the scaffolded and verified project.
    Strictly verifies safety gates, excludes secrets/caches/symlinks, embeds VERIFICATION_REPORT.md
    and SETUP_GUIDE.md, verifies clean extraction, and computes a SHA-256 integrity hash.
    """
    project_slug = slugify(project.name)
    project_dir = resolve_project_dir(project)

    if not project_dir.exists() or not project_dir.is_dir():
        raise PackagingError(
            f"Project directory '{project_slug}' does not exist. You must scaffold the project before packaging."
        )

    verification = get_verification_summary(project)

    # Gate 1: Failures block delivery
    if verification.failed_tasks > 0:
        raise PackagingError(
            f"Packaging blocked: Project has {verification.failed_tasks} failed task(s). "
            f"All failures must be resolved and verified before a delivery package can be created."
        )

    # Gate 2: Unverified projects cannot be packaged
    if verification.verified_tasks == 0 and verification.completed_tasks == 0:
        raise PackagingError(
            "Packaging blocked: Project has no verified or completed development tasks. "
            "At least one development task must be implemented and verified before packaging."
        )

    resolved_version = version or next_semantic_version(project)
    previous_version = project.package_versions[-1].version if project.package_versions else None

    pkg_dir = (
        (DIST_PACKAGES_DIR / "users" / project.owner_user_id).resolve()
        if project.owner_user_id
        else DIST_PACKAGES_DIR.resolve()
    )
    if not pkg_dir.is_relative_to(DIST_PACKAGES_DIR.resolve()):
        raise PackagingError("Invalid package output directory.")
    pkg_dir.mkdir(parents=True, exist_ok=True)

    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    package_filename = f"{project_slug}-{project.id[:8]}-{resolved_version}-{timestamp_str}.zip"
    package_path = pkg_dir / package_filename

    # Generate embedded VERIFICATION_REPORT.md & SETUP_GUIDE.md
    report_content = generate_verification_report_markdown(project, verification)
    guide = build_installation_guide(project, version=resolved_version)
    setup_lines = [f"# Setup Guide — {project.name} ({resolved_version})", ""]
    for st in guide["steps"]:
        setup_lines.append(f"## Step {st['step']}: {st['title']}")
        if "instructions" in st:
            setup_lines.append(st["instructions"])
        if "os_commands" in st:
            for os_name, cmd in st["os_commands"].items():
                setup_lines.append(f"- **{os_name}**: `{cmd}`")
        if "commands" in st:
            for cmd in st["commands"]:
                setup_lines.append(f"- `{cmd}`")
        setup_lines.append("")

    files_count = 0
    written_names: Set[str] = set()
    try:
        with zipfile.ZipFile(package_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(project_dir, followlinks=False):
                root_path = Path(root)
                dirs[:] = [d for d in dirs if d not in EXCLUDED_DIR_NAMES and not (root_path / d).is_symlink()]

                for file_name in files:
                    file_path = root_path / file_name
                    if should_include_path(file_path, project_dir):
                        archive_path = file_path.relative_to(project_dir).as_posix()
                        has_secret, secret_reason = scan_file_for_secret_risk(file_path, archive_path)
                        if has_secret:
                            raise PackagingError(
                                f"Packaging blocked: secret risk detected in '{archive_path}' ({secret_reason})"
                            )
                        zf.write(file_path, arcname=archive_path)
                        written_names.add(archive_path)
                        files_count += 1

            if "VERIFICATION_REPORT.md" not in written_names:
                zf.writestr("VERIFICATION_REPORT.md", report_content)
                files_count += 1
            if "SETUP_GUIDE.md" not in written_names:
                zf.writestr("SETUP_GUIDE.md", "\n".join(setup_lines))
                files_count += 1
    except PackagingError:
        if package_path.exists():
            package_path.unlink(missing_ok=True)
        raise

    # Verify CRC integrity and clean temporary extraction
    verify_zip_archive_integrity(package_path)

    package_size = package_path.stat().st_size
    sha256 = compute_file_sha256(package_path)
    created_at = datetime.now(timezone.utc).isoformat()

    metadata = DeliveryPackageMetadata(
        project_id=project.id,
        project_name=project.name,
        version=resolved_version,
        package_filename=package_filename,
        package_path=str(package_path),
        package_size_bytes=package_size,
        sha256_checksum=sha256,
        files_count=files_count,
        verification_status=verification.status,
        archive_verified=True,
        created_at=created_at,
        download_url=f"/api/projects/{project.id}/package/download?version={resolved_version}",
    )

    project.package_versions.append(
        DeliveryVersionRecord(
            version=resolved_version,
            previous_version=previous_version,
            reason=reason,
            repair_summary=repair_summary,
            changed_files=changed_files or [],
            tests_executed=verification.tests_discovered,
            tests_passed=verification.tests_passed,
            verification_status=verification.status,
            package_metadata=metadata,
            created_at=created_at,
        )
    )
    return metadata


def generate_mission_report(project: Project, package_meta: Optional[DeliveryPackageMetadata] = None) -> MissionReport:
    """Generates the full structured Final Mission Report based on actual project state."""
    verification = get_verification_summary(project)

    stages_summary: Dict[str, Any] = {}
    if project.stages:
        for name, stage in project.stages.items():
            stages_summary[name] = {
                "label": stage.label,
                "status": stage.status,
                "updated_at": stage.updated_at,
                "has_modifications": bool(stage.user_modifications)
            }

    bp_summary: Optional[Dict[str, Any]] = None
    if project.blueprint:
        bp = project.blueprint
        bp_summary = {
            "summary": bp.summary,
            "tech_stack": {
                "frontend": bp.tech_stack.frontend,
                "backend": bp.tech_stack.backend,
                "database": bp.tech_stack.database,
                "ai": bp.tech_stack.ai
            },
            "components": bp.architecture.components,
            "tasks_count": len(bp.development_tasks)
        }

    # Aggregate all modified files across tasks
    files_modified: List[str] = []
    security_audit: Dict[str, bool] = _derive_security_audit(project)["checks"]

    if project.blueprint and project.blueprint.development_tasks:
        for t in project.blueprint.development_tasks:
            if t.implementation_result:
                for f in t.implementation_result.files_changed:
                    if f not in files_modified:
                        files_modified.append(f)

    # Tactical next steps
    next_steps = [
        "Unpack delivery archive into deployment target or repository.",
        "Configure environment variables in backend/.env using backend/.env.example template.",
        "Run automated tests: 'pytest backend/tests/ -v' to confirm deployment environment integrity.",
        "Launch backend API server and frontend SPA."
    ]
    if project.blueprint and project.blueprint.next_steps:
        next_steps = project.blueprint.next_steps[:4] + next_steps[:2]

    return MissionReport(
        project_id=project.id,
        project_name=project.name,
        idea=project.idea,
        status=project.status,
        current_stage=project.current_stage,
        stages_summary=stages_summary,
        blueprint_summary=bp_summary,
        verification_summary=verification,
        security_audit=security_audit,
        files_modified=files_modified,
        package_metadata=package_meta,
        generated_at=datetime.now(timezone.utc).isoformat(),
        recommended_next_steps=next_steps,
        tagline="I CAN DO THIS ALL DAY."
    )
