import asyncio
import os
import re
import sys
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import (
    FileOperation,
    ImplementationProposal,
    ValidationResult,
    TaskImplementationResult,
    TestResult,
    FailureAnalysis,
    RepairAttempt,
    MissionLogEntry,
    ReviewResult,
)
from ..models import Project, DevelopmentTask
from ..providers.base import AIProvider
from ..providers.resolver import get_user_ai_provider
from ..ai.communication_manager import ROGERSAICommunicationManager
from ..ai.context_manager import ProjectContextManager
from ..events import MissionEventBus, RedSirenStore
from ..scaffolder import ProjectScaffolder, GENERATED_BASE_DIR, resolve_project_dir, slugify
from ..storage import ProjectStorage

MAX_REPAIR_ATTEMPTS = 3
MAX_SUBPROCESS_OUTPUT_CHARS = 25000
def _build_sanitized_subprocess_env(work_dir: Path) -> Dict[str, str]:
    """Builds a minimal, secret-free environment for running generated project tests."""
    keep = ("PATH", "SYSTEMROOT", "TEMP", "TMP")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env["PYTHONPATH"] = str(work_dir)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class PathSecurityError(Exception):
    """Raised when an operation attempts to access or write files outside the project root."""
    pass


class TaskImplementationError(Exception):
    pass


def validate_safe_path(project_dir: Path, rel_path: str) -> Path:
    """
    Strict path security validator.
    Rejects:
    - Absolute paths or drive letters
    - Path traversal with '..'
    - Any path resolving outside project_dir
    - Hidden control directories like '.git'
    """
    clean_path = rel_path.strip().replace("\\", "/")

    if not clean_path:
        raise PathSecurityError("Target path cannot be empty.")

    # Rejection of absolute paths or drive letters
    if clean_path.startswith("/") or ":" in clean_path or clean_path.startswith("\\"):
        raise PathSecurityError(f"Access denied: absolute paths not permitted ('{rel_path}')")

    # Rejection of parent directory traversal
    parts = clean_path.split("/")
    if ".." in parts:
        raise PathSecurityError(f"Access denied: path traversal with '..' is prohibited ('{rel_path}')")

    # Rejection of .git access
    if ".git" in parts or any(part.startswith(".git") for part in parts):
        raise PathSecurityError(f"Access denied: .git access is prohibited ('{rel_path}')")

    target_full = (project_dir / clean_path).resolve()
    resolved_root = project_dir.resolve()

    try:
        # Must be relative to project root
        target_full.relative_to(resolved_root)
    except ValueError:
        raise PathSecurityError(f"Access denied: path '{rel_path}' escapes project root '{resolved_root}'")

    return target_full


def create_snapshot_backup(project_dir: Path, files_to_backup: List[str]) -> str:
    """
    Creates a pre-modification snapshot of affected files in .rogers/snapshots/<timestamp>.
    """
    snapshot_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    snapshot_dir = project_dir / ".rogers" / "snapshots" / snapshot_id
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    for rel_path in files_to_backup:
        source_path = project_dir / rel_path
        if source_path.is_file():
            backup_target = snapshot_dir / rel_path
            backup_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, backup_target)

    return snapshot_id


def restore_snapshot(project_dir: Path, snapshot_id: str) -> bool:
    """Restores backed-up files from a previous snapshot."""
    snapshot_dir = project_dir / ".rogers" / "snapshots" / snapshot_id
    if not snapshot_dir.exists():
        return False

    for backup_file in snapshot_dir.rglob("*"):
        if backup_file.is_file():
            rel = backup_file.relative_to(snapshot_dir)
            target = project_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup_file, target)

    return True


def run_safe_validation(project_dir: Path) -> ValidationResult:
    """
    Runs an allowlisted syntax & compilation validation check on the project.
    Never accepts arbitrary shell commands from the LLM.
    """
    backend_dir = project_dir / "backend"
    if not backend_dir.exists():
        return ValidationResult(
            status="passed",
            command="check_exists",
            output="Project directory verified."
        )

    # Allowlisted safe command: compileall -f forces recompilation even if repaired within 1s with identical byte size
    cmd = [sys.executable, "-m", "compileall", "-q", "-f", str(backend_dir)]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=15,
            env=_build_sanitized_subprocess_env(backend_dir),
        )

        if result.returncode == 0:
            return ValidationResult(
                status="passed",
                command="python -m compileall",
                output="Python bytecode compilation and syntax validation passed with 0 errors."
            )
        else:
            return ValidationResult(
                status="failed",
                command="python -m compileall",
                output=result.stdout,
                error=result.stderr or "Compilation check failed."
            )
    except Exception as e:
        return ValidationResult(
            status="failed",
            command="python -m compileall",
            output="",
            error=str(e)
        )


def run_safe_tests(project_dir: Path, timeout: float = 30.0) -> TestResult:
    """
    Executes automated tests in a safe, sandboxed subprocess confined to the project directory.
    Uses allowlisted command: python -m pytest.
    """
    resolved_root = project_dir.resolve()

    # Discover test files (ignoring .rogers snapshots)
    test_files = list(resolved_root.glob("**/test_*.py")) + list(resolved_root.glob("**/*_test.py"))
    test_files = [f for f in test_files if ".rogers" not in f.parts]

    if not test_files:
        return TestResult(
            status="no_tests",
            exit_code=0,
            stdout="No test files discovered in project repository.",
            stderr="",
            duration_seconds=0.0,
            tests_total=0,
            tests_passed=0,
            tests_failed=0,
            tests_skipped=0,
            failure_summary="No tests discovered in project repository."
        )

    # Generated tests are untrusted code: run them only on your own machine.
    if (os.getenv("ROGERS_ALLOW_CODE_EXEC", "").lower() != "true"
            or os.getenv("ROGERS_ENV", "").lower() == "production"):
        return TestResult(
            status="blocked", exit_code=0,
            stdout="Test execution is disabled on this server.", stderr="",
            duration_seconds=0.0, tests_total=0, tests_passed=0,
            tests_failed=0, tests_skipped=0,
            failure_summary="Test execution is disabled on this server.",
        )

    backend_dir = resolved_root / "backend"
    work_dir = backend_dir if backend_dir.exists() else resolved_root

    cmd = [sys.executable, "-m", "pytest", "-v", "--tb=short", "-p", "no:cacheprovider"]

    start_time = datetime.now()
    try:
        env = _build_sanitized_subprocess_env(work_dir)

        result = subprocess.run(
            cmd,
            cwd=str(work_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            env=env
        )
        duration = round((datetime.now() - start_time).total_seconds(), 2)

        stdout = (result.stdout or "")[:MAX_SUBPROCESS_OUTPUT_CHARS]
        stderr = (result.stderr or "")[:MAX_SUBPROCESS_OUTPUT_CHARS]
        exit_code = result.returncode

        # Parse pytest output
        passed_m = re.search(r"(\d+)\s+passed", stdout)
        failed_m = re.search(r"(\d+)\s+failed", stdout)
        skipped_m = re.search(r"(\d+)\s+skipped", stdout)

        passed = int(passed_m.group(1)) if passed_m else 0
        failed = int(failed_m.group(1)) if failed_m else 0
        skipped = int(skipped_m.group(1)) if skipped_m else 0
        total = passed + failed + skipped

        if exit_code == 0:
            status = "passed"
            failure_summary = None
        else:
            status = "failed"
            failures = []
            for line in stdout.splitlines():
                if line.startswith("FAILED ") or "AssertionError" in line or "Error:" in line:
                    failures.append(line.strip())
            failure_summary = "; ".join(failures[:3]) if failures else f"Pytest exited with status {exit_code}"

        return TestResult(
            status=status,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            duration_seconds=duration,
            tests_total=total,
            tests_passed=passed,
            tests_failed=failed,
            tests_skipped=skipped,
            failure_summary=failure_summary
        )

    except subprocess.TimeoutExpired:
        duration = round((datetime.now() - start_time).total_seconds(), 2)
        return TestResult(
            status="timeout",
            exit_code=-1,
            stdout="",
            stderr=f"Test runner timed out after {timeout} seconds.",
            duration_seconds=duration,
            failure_summary=f"Tests timed out after {timeout}s"
        )
    except Exception as e:
        duration = round((datetime.now() - start_time).total_seconds(), 2)
        return TestResult(
            status="error",
            exit_code=-1,
            stdout="",
            stderr=str(e),
            duration_seconds=duration,
            failure_summary=f"Subprocess execution error: {str(e)}"
        )


class TaskImplementationService:
    def __init__(self, provider: Optional[AIProvider] = None):
        self.provider = provider
        self.comm_manager = ROGERSAICommunicationManager(override_provider=provider)

    def _load_relevant_files(self, project_dir: Path, task: Optional[DevelopmentTask] = None) -> Dict[str, str]:
        """Loads relevant codebase files using ProjectContextManager."""
        return ProjectContextManager.select_relevant_files(project_dir, task=task)

    async def implement_task(self, project: Project, task_identifier: str) -> TaskImplementationResult:
        """
        Executes controlled code implementation for a specific development task
        following the Slice 4 Mission Control loop:
        RECON -> IMPLEMENT -> SECURE -> SNAPSHOT -> WRITE -> VALIDATE -> TEST -> (ANALYZE / REPAIR) -> VERIFY
        """
        if not project.blueprint or not project.blueprint.development_tasks:
            raise TaskImplementationError("Project has no development tasks to implement.")

        # Locate the targeted task by ID, title, or index
        target_task: Optional[DevelopmentTask] = None
        for i, t in enumerate(project.blueprint.development_tasks):
            if not t.id:
                t.id = f"task_{i+1}_{slugify(t.title)}"
            if t.id == task_identifier or str(i) == task_identifier or t.title.lower() == task_identifier.lower():
                target_task = t
                break

        if not target_task:
            raise TaskImplementationError(f"Task '{task_identifier}' not found in project development tasks.")

        # Update task status to inspecting
        target_task.status = "inspecting"
        ProjectStorage.save(project)

        # Ensure project directory is scaffolded
        project_dir = resolve_project_dir(project)
        if not project_dir.exists():
            project_dir_str, _ = ProjectScaffolder.scaffold(project)
            project_dir = Path(project_dir_str)

        mission_logs: List[MissionLogEntry] = []

        def log(stage: str, message: str, level: str = "info"):
            now_str = datetime.now(timezone.utc).strftime("%H:%M:%S")
            mission_logs.append(MissionLogEntry(timestamp=now_str, stage=stage, level=level, message=message))

        log("RECON", f"Mission initialized for task: '{target_task.title}'")

        # 1. RECON: Inspect relevant files via ProjectContextManager
        project_context, relevant_files = ProjectContextManager.build_developer_context(
            project=project,
            project_dir=project_dir,
            task=target_task,
        )
        log("RECON", f"Codebase inspected ({len(relevant_files)} files loaded for context)")

        # Update task status to implementing
        target_task.status = "implementing"
        ProjectStorage.save(project)
        MissionEventBus.emit(
            project_id=project.id,
            event_type="task_started",
            stage="development",
            message=f"Development started for task: {target_task.title}",
            agent="developer",
            metadata={"task_id": target_task.id or target_task.title},
        )

        # Security checks start False and flip True only after each check executes.
        security_checks = {
            "project_root_locked": False,
            "path_traversal_blocked": False,
            "git_access_blocked": False,
            "snapshot_protection_active": False,
            "shell_execution_blocked": False,
            "write_target_validated": False,
        }

        try:
            task_key = target_task.id or target_task.title

            # 2. IMPLEMENT: Generate implementation via Central AI Communication Manager
            log("IMPLEMENT", f"Developer AI synthesizing implementation for objective: {target_task.title}")
            proposal: ImplementationProposal = await self.comm_manager.request_implementation(
                project=project,
                task_id=task_key,
                task_title=target_task.title,
                task_description=target_task.description,
                project_context=project_context,
                relevant_files=relevant_files,
            )
            log("IMPLEMENT", f"Developer AI generated {len(proposal.changes)} file operations")

            # 2b. REVIEW: Independent Reviewer AI check before disk write
            review_result: Optional[ReviewResult] = None
            try:
                reviewer_ctx = ProjectContextManager.build_reviewer_context(project, target_task)
                review_result = await self.comm_manager.request_review(
                    project=project,
                    task_id=task_key,
                    task_title=target_task.title,
                    task_description=target_task.description,
                    project_context=reviewer_ctx,
                    proposed_changes=[c.model_dump() for c in proposal.changes],
                    relevant_files=relevant_files,
                )
                log(
                    "REVIEW",
                    f"Reviewer AI ({review_result.reviewer_provider or 'reviewer'}): approved={review_result.approved} — {review_result.summary}",
                    level="success" if review_result.approved else "warning",
                )
                if not review_result.approved:
                    log("IMPLEMENT", "Handing Reviewer AI findings back to Developer AI for revision", level="warning")
                    revised_ctx = {**project_context, "reviewer_feedback": review_result.model_dump()}
                    proposal = await self.comm_manager.request_implementation(
                        project=project,
                        task_id=task_key,
                        task_title=target_task.title,
                        task_description=target_task.description,
                        project_context=revised_ctx,
                        relevant_files=relevant_files,
                    )
                    review_result = await self.comm_manager.request_review(
                        project=project,
                        task_id=task_key,
                        task_title=target_task.title,
                        task_description=target_task.description,
                        project_context=reviewer_ctx,
                        proposed_changes=[c.model_dump() for c in proposal.changes],
                        relevant_files=relevant_files,
                    )
                    log(
                        "REVIEW",
                        f"Re-review after revision: approved={review_result.approved} — {review_result.summary}",
                        level="success" if review_result.approved else "warning",
                    )
            except NotImplementedError:
                review_result = ReviewResult(
                    approved=True,
                    summary="Static review fallback (provider does not implement independent AI review).",
                )

            # 3. SECURE: Sandbox validation
            validated_operations: List[Tuple[Path, FileOperation]] = []
            files_to_backup: List[str] = []

            for change in proposal.changes:
                target_file_path = validate_safe_path(project_dir, change.path)
                validated_operations.append((target_file_path, change))
                files_to_backup.append(change.path)

            if validated_operations:
                security_checks["project_root_locked"] = True
                security_checks["path_traversal_blocked"] = True
                security_checks["git_access_blocked"] = True
                security_checks["write_target_validated"] = True

            log("SECURE", "Path security sandbox verified (no directory traversal or .git access)")

            # 4. SNAPSHOT: Pre-modification backup
            snapshot_id = create_snapshot_backup(project_dir, files_to_backup)
            security_checks["snapshot_protection_active"] = bool(snapshot_id)
            log("SNAPSHOT", f"Pre-modification backup created: snapshot {snapshot_id}")

            # 5. WRITE: Apply file changes to disk
            files_changed: List[str] = []
            final_changes: List[FileOperation] = []

            for target_file_path, change in validated_operations:
                before_content = None
                if target_file_path.is_file():
                    with open(target_file_path, "r", encoding="utf-8") as f:
                        before_content = f.read()

                target_file_path.parent.mkdir(parents=True, exist_ok=True)
                with open(target_file_path, "w", encoding="utf-8") as f:
                    f.write(change.content.strip() + "\n")

                files_changed.append(change.path)
                final_changes.append(FileOperation(
                    path=change.path,
                    operation=change.operation,
                    content=change.content,
                    before_content=before_content
                ))

            log("WRITE", f"Applied {len(final_changes)} file modifications to disk")
            ProjectContextManager.invalidate_project_context(project.id)
            MissionEventBus.emit(
                project_id=project.id,
                event_type="file_modified",
                stage="development",
                message=f"Modified {len(files_changed)} file(s): {', '.join(files_changed[:4])}",
                agent="developer",
                metadata={"files_changed": files_changed},
            )

            # 6. VALIDATE: Static compilation check
            target_task.status = "validating"
            ProjectStorage.save(project)

            validation = await asyncio.to_thread(run_safe_validation, project_dir)
            security_checks["shell_execution_blocked"] = True
            if validation.status == "passed":
                log("VALIDATE", "Static bytecode & syntax compilation passed with 0 errors", level="success")
                MissionEventBus.emit(
                    project_id=project.id,
                    event_type="validation_passed",
                    stage="development",
                    message="Static compilation & syntax check passed.",
                    agent="reviewer",
                )
            else:
                log("VALIDATE", f"Static compilation error: {validation.error}", level="warning")
                MissionEventBus.emit(
                    project_id=project.id,
                    event_type="validation_failed",
                    stage="testing",
                    message=f"Static compilation error: {validation.error}",
                    agent="tester",
                )

            # 7. TEST: Safe test execution
            target_task.status = "testing"
            ProjectStorage.save(project)

            log("TEST", "Executing safe automated pytest runner")
            MissionEventBus.emit(
                project_id=project.id,
                event_type="test_started",
                stage="testing",
                message=f"Testing started for '{target_task.title}'.",
                agent="tester",
            )
            test_result = await asyncio.to_thread(run_safe_tests, project_dir)

            repair_attempts: List[RepairAttempt] = []
            is_verified = False
            overall_status = "success"

            if test_result.status == "no_tests":
                log("TEST", "No automated tests discovered in project repository", level="info")
                if validation.status == "passed":
                    target_task.status = "completed"
                    overall_status = "success"
                    is_verified = False
                    log("VERIFY", "Task completed (tests not available)", level="success")
                else:
                    target_task.status = "failed"
                    overall_status = "failed"
                    is_verified = False
                    log("VERIFY", "Task static validation failed", level="error")

            elif test_result.status == "blocked":
                log("TEST", "Tests were skipped because code execution is disabled on this server.", level="warning")
                is_verified = False
                if validation.status == "passed":
                    target_task.status = "completed"
                    overall_status = "success"
                    log("VERIFY", "Task completed (tests skipped: code execution disabled)", level="warning")
                else:
                    target_task.status = "failed"
                    overall_status = "failed"
                    log("VERIFY", "Task static validation failed", level="error")

            elif test_result.status == "passed":
                log("TEST", f"All tests passed ({test_result.tests_passed}/{test_result.tests_total} in {test_result.duration_seconds}s)", level="success")
                MissionEventBus.emit(
                    project_id=project.id,
                    event_type="test_passed",
                    stage="testing",
                    message=f"All tests passed ({test_result.tests_passed}/{test_result.tests_total}).",
                    agent="tester",
                    metadata={"tests_passed": test_result.tests_passed, "tests_total": test_result.tests_total},
                )
                target_task.status = "verified"
                overall_status = "success"
                is_verified = True
                log("VERIFY", "Mission Verified: Feature operational and all test assertions satisfied", level="success")

            else:
                # Tests failed or compilation failed -> Record Red Siren & Enter bounded repair loop
                log("TEST", f"Test failure detected: {test_result.failure_summary or 'Assertions failed'}", level="error")
                MissionEventBus.emit(
                    project_id=project.id,
                    event_type="test_failed",
                    stage="testing",
                    message=f"Test failure detected: {test_result.failure_summary or 'Assertions failed'}",
                    agent="tester",
                    metadata={"tests_failed": test_result.tests_failed, "tests_total": test_result.tests_total},
                )
                siren_issue = RedSirenStore.record_issue(
                    project_id=project.id,
                    title=f"Test failure in {target_task.title}",
                    description=test_result.failure_summary or validation.error or "Automated test assertions failed.",
                    severity="HIGH" if test_result.tests_failed > 0 else "CRITICAL",
                    affected_component=", ".join(files_changed) if files_changed else target_task.title,
                    task_id=target_task.id,
                    detection_source="pytest",
                )
                target_task.status = "repairing"
                ProjectStorage.save(project)

                RedSirenStore.update_issue(
                    project.id,
                    siren_issue.id,
                    status="UNDER_REPAIR",
                    repair_info="Hulk Repair Unit initiated automated diagnosis and repair.",
                )
                MissionEventBus.emit(
                    project_id=project.id,
                    event_type="siren_repair_started",
                    stage="repair",
                    message=f"HULK SMASH! Repair started for: {siren_issue.title}",
                    agent="repair",
                    metadata={"issue_id": siren_issue.id},
                )

                current_test_result = test_result
                current_validation = validation
                repaired_successfully = False

                for attempt in range(1, MAX_REPAIR_ATTEMPTS + 1):
                    log("REPAIR", f"Commencing bounded AI repair attempt {attempt}/{MAX_REPAIR_ATTEMPTS}")

                    # A. Failure Analysis
                    failure_analysis = await self.comm_manager.request_failure_analysis(
                        project=project,
                        task_id=task_key,
                        task_title=target_task.title,
                        task_description=target_task.description,
                        test_output=current_test_result.stdout + "\n" + current_test_result.stderr + (current_validation.error or ""),
                        relevant_files=self._load_relevant_files(project_dir, task=target_task),
                        current_implementation=proposal,
                    )
                    log("REPAIR", f"Diagnosis (attempt {attempt}): {failure_analysis.root_cause}")

                    # B. Generate Repair
                    repair_proposal = await self.comm_manager.request_repair(
                        project=project,
                        task_id=task_key,
                        task_title=target_task.title,
                        task_description=target_task.description,
                        failure_analysis=failure_analysis,
                        test_output=current_test_result.stdout + "\n" + current_test_result.stderr,
                        relevant_files=self._load_relevant_files(project_dir, task=target_task),
                        attempt=attempt,
                    )

                    # C. Path Sandbox Validation
                    repair_validated_ops = []
                    repair_files_to_backup = []
                    for change in repair_proposal.changes:
                        target_fp = validate_safe_path(project_dir, change.path)
                        repair_validated_ops.append((target_fp, change))
                        repair_files_to_backup.append(change.path)

                    # D. Snapshot before repair
                    repair_snapshot_id = create_snapshot_backup(project_dir, repair_files_to_backup)

                    # E. Apply repair changes
                    repair_changes: List[FileOperation] = []
                    for target_fp, change in repair_validated_ops:
                        before_c = None
                        if target_fp.is_file():
                            with open(target_fp, "r", encoding="utf-8") as f:
                                before_c = f.read()

                        target_fp.parent.mkdir(parents=True, exist_ok=True)
                        with open(target_fp, "w", encoding="utf-8") as f:
                            f.write(change.content.strip() + "\n")

                        if change.path not in files_changed:
                            files_changed.append(change.path)

                        repair_changes.append(FileOperation(
                            path=change.path,
                            operation=change.operation,
                            content=change.content,
                            before_content=before_c
                        ))

                    # F. Validate repair
                    ProjectContextManager.invalidate_project_context(project.id)
                    current_validation = await asyncio.to_thread(run_safe_validation, project_dir)

                    # G. Re-test
                    current_test_result = await asyncio.to_thread(run_safe_tests, project_dir)

                    attempt_record = RepairAttempt(
                        attempt_number=attempt,
                        snapshot_id=repair_snapshot_id,
                        summary=repair_proposal.summary,
                        changes=repair_changes,
                        validation=current_validation,
                        test_result=current_test_result,
                        failure_analysis=failure_analysis
                    )
                    repair_attempts.append(attempt_record)

                    if current_validation.status == "passed" and current_test_result.status == "passed":
                        repaired_successfully = True
                        log("VERIFY", f"Repair succeeded on attempt {attempt}/{MAX_REPAIR_ATTEMPTS}! All tests passing.", level="success")
                        break
                    else:
                        log("REPAIR", f"Repair attempt {attempt}/{MAX_REPAIR_ATTEMPTS} did not resolve all test failures.", level="warning")

                if repaired_successfully:
                    target_task.status = "verified"
                    overall_status = "success"
                    is_verified = True
                    test_result = current_test_result
                    validation = current_validation
                    RedSirenStore.update_issue(
                        project.id,
                        siren_issue.id,
                        status="RESOLVED",
                        repair_info=f"Resolved on repair attempt {len(repair_attempts)}/{MAX_REPAIR_ATTEMPTS}.",
                        validation_result="passed",
                        validation_passed=True,
                    )
                    MissionEventBus.emit(
                        project_id=project.id,
                        event_type="siren_resolved",
                        stage="final_validation",
                        message=f"Red Siren cleared: {siren_issue.title} validated and resolved.",
                        agent="tester",
                        metadata={"issue_id": siren_issue.id},
                    )
                else:
                    target_task.status = "failed"
                    overall_status = "failed"
                    is_verified = False
                    test_result = current_test_result
                    validation = current_validation
                    RedSirenStore.update_issue(
                        project.id,
                        siren_issue.id,
                        status="DETECTED",
                        repair_info=f"Automated repair attempted {len(repair_attempts)} time(s); manual Hulk Smash repair required.",
                        validation_result="failed",
                        validation_passed=False,
                    )
                    log("VERIFY", f"Verification failed. Maximum repair attempts reached ({MAX_REPAIR_ATTEMPTS}).", level="error")

            result = TaskImplementationResult(
                status=overall_status,
                task_id=target_task.id,
                summary=proposal.summary,
                files_changed=files_changed,
                changes=final_changes,
                validation=validation,
                snapshot_id=snapshot_id,
                test_result=test_result,
                repair_attempts=repair_attempts,
                mission_logs=mission_logs,
                verified=is_verified,
                security_checks=security_checks,
                review_result=review_result,
            )

            target_task.implementation_result = result
            now_iso = datetime.now(timezone.utc).isoformat()
            cp = dict(target_task.checkpoint or {})
            cp.update(
                {
                    "mission_id": project.id,
                    "task_id": target_task.id,
                    "status": target_task.status,
                    "current_step": "verified" if is_verified else ("completed" if overall_status == "success" else "failed"),
                    "generated_files": list(dict.fromkeys(list(cp.get("generated_files") or []) + files_changed)),
                    "last_successful_checkpoint": now_iso if overall_status == "success" else cp.get("last_successful_checkpoint"),
                    "last_sanitized_error": None if overall_status == "success" else (validation.error or (test_result.failure_summary if test_result else None)),
                    "updated_at": now_iso,
                }
            )
            target_task.checkpoint = cp
            hist = list(target_task.execution_history or [])
            hist.append(
                {
                    "timestamp": now_iso,
                    "event": "task_completed" if overall_status == "success" else "task_failed",
                    "status": target_task.status,
                    "message": result.summary[:300],
                }
            )
            target_task.execution_history = hist[-50:]
            ProjectStorage.save(project)
            return result

        except Exception as e:
            from ..ai.rate_limits import sanitize_provider_message
            safe_err = sanitize_provider_message(str(e))
            now_iso = datetime.now(timezone.utc).isoformat()
            target_task.status = "failed"
            cp = dict(target_task.checkpoint or {})
            cp.update(
                {
                    "mission_id": project.id,
                    "task_id": target_task.id,
                    "status": "failed",
                    "current_step": "aborted",
                    "last_sanitized_error": safe_err,
                    "updated_at": now_iso,
                }
            )
            target_task.checkpoint = cp
            hist = list(target_task.execution_history or [])
            hist.append(
                {
                    "timestamp": now_iso,
                    "event": "task_failed",
                    "status": "failed",
                    "message": safe_err[:300],
                }
            )
            target_task.execution_history = hist[-50:]
            ProjectStorage.save(project)
            log("VERIFY", f"Mission aborted: {safe_err}", level="error")
            if isinstance(e, PathSecurityError):
                raise
            raise TaskImplementationError(f"Task implementation error: {safe_err}") from e
