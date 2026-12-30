"""Phase 9 integration tests: Full lifecycle (Build -> Verify -> Package -> Deliver -> Support -> Versioned Update)."""

import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional
import pytest
from fastapi.testclient import TestClient

from backend.app.avengers.contracts import AvengersRunRequest
from backend.app.avengers.orchestrator import SteveRogersOrchestrator
from backend.app.delivery.install_guide import build_installation_guide
from backend.app.delivery.service import create_delivery_package
from backend.app.delivery.support import BugReportRequest, handle_post_delivery_bug, sanitize_diagnostics
from backend.app.implementation.models import FailureAnalysis, FileOperation, ImplementationProposal
from backend.app.main import app
from backend.app.models import Architecture, Blueprint, DevelopmentTask, Project, TechStack
from backend.app.providers.base import AIProvider
from backend.app.scaffolder import resolve_project_dir
from backend.app.security.stores import SessionStore, UserStore
from backend.app.storage import ProjectStorage


class LifecycleProvider(AIProvider):
    def __init__(self):
        self.repaired = False

    @property
    def name(self) -> str:
        return "LifecycleProvider"

    async def generate_blueprint(self, project_name: str, project_idea: str) -> Blueprint:
        return Blueprint(
            summary=f"Blueprint for {project_name}",
            requirements=["Add two numbers", "Handle zero safely"],
            tech_stack=TechStack(frontend="None", backend="Python", database="None", ai="Mock"),
            architecture=Architecture(description="Math module", components=["calc"]),
            development_tasks=[
                DevelopmentTask(id="t1", title="Math", description="Implement add", priority="high")
            ],
            next_steps=["pytest -v"],
        )

    async def generate_task_implementation(
        self,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        relevant_files: Dict[str, str],
    ) -> ImplementationProposal:
        return ImplementationProposal(
            summary="Created calc.py, requirements.txt, .env.example, and test_calc.py",
            changes=[
                FileOperation(
                    path="calc.py",
                    operation="create",
                    content="def add(a, b):\n    \"\"\"Add two numbers and handle zero safely.\"\"\"\n    return (a or 0) + (b or 0)\n",
                ),
                FileOperation(path="requirements.txt", operation="create", content="pytest>=8.0\n"),
                FileOperation(path=".env.example", operation="create", content="APP_ENV=development\nAPI_SECRET=\n"),
                FileOperation(path=".env", operation="create", content="API_SECRET=super_secret_should_not_zip\n"),
                FileOperation(
                    path="test_calc.py",
                    operation="create",
                    content="from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
                ),
            ],
        )

    async def analyze_failure(
        self,
        task_title: str,
        task_description: str,
        test_output: str,
        relevant_files: Dict[str, str],
        current_implementation: Optional[ImplementationProposal] = None,
    ) -> FailureAnalysis:
        return FailureAnalysis(
            root_cause="Reported subtraction bug in calc.py",
            affected_files=["calc.py"],
            explanation="sub(a, b) missing or incorrect",
            proposed_fix="Add sub(a, b) returning a - b",
        )

    async def generate_repair(
        self,
        task_title: str,
        task_description: str,
        failure_analysis: FailureAnalysis,
        test_output: str,
        relevant_files: Dict[str, str],
        attempt: int,
    ) -> ImplementationProposal:
        self.repaired = True
        return ImplementationProposal(
            summary="Added sub(a, b) to calc.py",
            changes=[
                FileOperation(
                    path="calc.py",
                    operation="modify",
                    content="def add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n",
                ),
                FileOperation(
                    path="test_calc.py",
                    operation="modify",
                    content="from calc import add, sub\n\ndef test_add():\n    assert add(2, 3) == 5\n\ndef test_sub():\n    assert sub(5, 2) == 3\n",
                ),
            ],
        )


def test_diagnostic_sanitization_redacts_secrets():
    fake_openai = "sk-" + "abcdefghijklmnopqrstuvwxyz1234"
    fake_google = "AIza" + "SyA12345678901234567890123456789"
    raw = f"Error with {fake_openai} and {fake_google} and password=mysecret"
    cleaned = sanitize_diagnostics(raw)
    assert fake_openai not in cleaned
    assert fake_google not in cleaned
    assert "mysecret" not in cleaned
    assert "[REDACTED" in cleaned


@pytest.mark.asyncio
async def test_workflow_a_and_b_full_lifecycle_delivery_and_versioned_support(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")

    owner = UserStore.upsert_google_user(
        google_sub="sub-lifecycle", email="dev@example.com", display_name="Dev", picture_url=None
    )
    raw_session, raw_csrf, _ = SessionStore.create_session(owner.id)
    cookies = {"rogers_session": raw_session}
    csrf = {"x-csrf-token": raw_csrf}

    project = Project(
        id="lifecycle-proj-1",
        owner_user_id=owner.id,
        name="LifecycleCalc",
        idea="Build a Python calculator with add and sub",
    )
    ProjectStorage.save(project)

    provider = LifecycleProvider()
    orch = SteveRogersOrchestrator(override_provider=provider)
    state = await orch.run_workflow(project, AvengersRunRequest(task_type="full_lifecycle"))
    assert state.status == "COMPLETED"
    assert state.final_verdict == "APPROVED"

    # Package v1.0.0
    v1_meta = create_delivery_package(project)
    project.package_metadata = v1_meta
    ProjectStorage.save(project)

    assert v1_meta.version == "v1.0.0"
    assert v1_meta.archive_verified is True
    v1_zip = Path(v1_meta.package_path)
    assert v1_zip.is_file()

    # Verify ZIP contents exclude .env secrets and include SETUP_GUIDE.md & VERIFICATION_REPORT.md
    with zipfile.ZipFile(v1_zip, "r") as zf:
        names = set(zf.namelist())
        assert "calc.py" in names
        assert "VERIFICATION_REPORT.md" in names
        assert "SETUP_GUIDE.md" in names
        assert ".env" not in names

    # Verify manifest-derived installation guide
    guide = build_installation_guide(project, version="v1.0.0")
    assert len(guide["steps"]) == 7
    assert any(p["tool"] == "Python" for p in guide["steps"][2]["prerequisites"])
    assert "API_SECRET" in guide["steps"][4]["required_variables"]

    # Workflow B: Post-delivery bug report triggers repair & v1.0.1 ZIP while keeping v1.0.0
    bug_record = await handle_post_delivery_bug(
        project,
        BugReportRequest(
            version="v1.0.0",
            category="functional_bug",
            description="Missing sub(a, b) function",
            error_message="ImportError: cannot import name sub",
            logs="token=supersecret123",
            auto_repair=True,
        ),
        override_provider=provider,
    )
    assert bug_record["status"] == "RESOLVED_AND_PACKAGED"
    assert bug_record["new_version"] == "v1.0.1"
    assert "supersecret123" not in bug_record["logs"]
    assert len(project.package_versions) == 2

    # Verify authorized downloads for both v1.0.0 and v1.0.1 and unauthenticated rejection
    client = TestClient(app, client=("127.0.0.1", 50000))
    assert client.get(f"/api/projects/{project.id}/package/download?version=v1.0.0").status_code == 401
    assert client.get(f"/api/projects/{project.id}/package/download?version=v1.0.0", cookies=cookies).status_code == 200
    assert client.get(f"/api/projects/{project.id}/package/download?version=v1.0.1", cookies=cookies).status_code == 200

    # Verify readiness & X-Request-ID header
    ready_res = client.get("/api/readiness")
    assert ready_res.status_code == 200
    assert ready_res.json()["status"] == "ready"
    assert "x-request-id" in ready_res.headers

    # Cleanup
    proj_dir = resolve_project_dir(project)
    if proj_dir.exists():
        shutil.rmtree(proj_dir, ignore_errors=True)
    for ver in project.package_versions:
        p = Path(ver.package_metadata.package_path)
        if p.exists():
            p.unlink(missing_ok=True)
