"""Phase 3-6 tests: Steve Rogers orchestrator, 5 specialists, dependency planning, repair loop, and API routes."""

import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional
import pytest
from fastapi.testclient import TestClient

from backend.app.avengers.contracts import AvengersRunRequest
from backend.app.avengers.orchestrator import SteveRogersOrchestrator
from backend.app.implementation.models import (
    FailureAnalysis,
    FileOperation,
    ImplementationProposal,
)
from backend.app.main import app
from backend.app.models import Architecture, Blueprint, DevelopmentTask, Project, TechStack
from backend.app.providers.base import AIProvider
from backend.app.scaffolder import resolve_project_dir
from backend.app.storage import ProjectStorage
from backend.app.events import MissionEventBus


class MockAvengersProvider(AIProvider):
    """Deterministic mock AIProvider for testing the 6-agent Avengers workflow."""

    def __init__(self, write_secret: bool = False, fix_secret_on_repair: bool = True):
        self.write_secret = write_secret
        self.fix_secret_on_repair = fix_secret_on_repair
        self.repair_called = 0

    @property
    def name(self) -> str:
        return "Mock Avengers Provider"

    async def generate_blueprint(self, project_name: str, project_idea: str) -> Blueprint:
        return Blueprint(
            summary=f"Blueprint for {project_name}",
            requirements=["Provide /health endpoint", "Calculate sum accurately"],
            tech_stack=TechStack(
                frontend="React + TypeScript",
                backend="FastAPI",
                database="SQLite",
                ai="MockProvider",
            ),
            architecture=Architecture(
                description="Modular FastAPI service with health and math modules.",
                components=["api_router", "math_service"],
            ),
            development_tasks=[
                DevelopmentTask(
                    id="task_math",
                    title="Implement math service",
                    description="Create math helper and pytest test.",
                    priority="high",
                )
            ],
            next_steps=["Run tests"],
        )

    async def generate_task_implementation(
        self,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        relevant_files: Dict[str, str],
    ) -> ImplementationProposal:
        synthetic_leaked_key = "sk-" + "1234567890" * 3
        code = (
            f'API_KEY = "{synthetic_leaked_key}"\n'
            if self.write_secret
            else "# Health endpoint and sum calculation\ndef health() -> str:\n    return 'ok'\n\ndef add(a: int, b: int) -> int:\n    \"\"\"Calculate sum.\"\"\"\n    return a + b\n"
        )
        return ImplementationProposal(
            summary="Implemented math service and unit test.",
            changes=[
                FileOperation(path="app_math.py", operation="create", content=code),
                FileOperation(
                    path="test_app_math.py",
                    operation="create",
                    content="from app_math import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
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
            root_cause="Hardcoded secret or failing test detected.",
            explanation="Static security scan or test suite detected a blocking defect.",
            affected_files=["app_math.py"],
            proposed_fix="Remove hardcoded secret and restore clean math implementation.",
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
        self.repair_called += 1
        synthetic_leaked_key = "sk-" + "1234567890" * 3
        code = (
            "def add(a: int, b: int) -> int:\n    return a + b\n"
            if self.fix_secret_on_repair
            else f'API_KEY = "{synthetic_leaked_key}"\n'
        )
        return ImplementationProposal(
            summary=f"Repair attempt {attempt} applied.",
            changes=[FileOperation(path="app_math.py", operation="modify", content=code)],
        )


def test_dependency_aware_agent_selection():
    docs_agents, docs_skipped = SteveRogersOrchestrator.plan_agents_for_task("documentation")
    assert "thor" not in docs_agents
    assert "tony_stark" not in docs_agents
    assert "natasha_romanoff" in docs_agents  # Mandatory gate preserved
    assert "thor" in docs_skipped

    infra_agents, _ = SteveRogersOrchestrator.plan_agents_for_task("infrastructure")
    assert "thor" in infra_agents

    arch_agents, _ = SteveRogersOrchestrator.plan_agents_for_task("architecture")
    assert "tony_stark" in arch_agents
    assert "clint_barton" in arch_agents
    assert "bruce_banner" not in arch_agents


@pytest.mark.asyncio
async def test_full_six_agent_workflow_succeeds(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    project = Project(
        id="avengers-proj-1",
        name="CalcService",
        idea="Build a math calculator service with /health and add function.",
    )
    ProjectStorage.save(project)

    orch = SteveRogersOrchestrator(override_provider=MockAvengersProvider())
    state = await orch.run_workflow(project, AvengersRunRequest(task_type="full_lifecycle"))

    assert state.status == "COMPLETED"
    assert state.final_verdict == "APPROVED"
    assert set(state.selected_agents) == {
        "steve_rogers",
        "tony_stark",
        "bruce_banner",
        "natasha_romanoff",
        "clint_barton",
        "thor",
    }
    assert state.agents["natasha_romanoff"].last_output.evidence["executed_test_results"]["status"] == "passed"
    assert state.agents["clint_barton"].last_output.evidence["verification_verdict"] == "PASS"
    assert state.agents["thor"].last_output.evidence["operational_risk_assessment"] in ("LOW", "MEDIUM")

    # Verify SSE events were emitted
    events = MissionEventBus.get_events(project.id, after_seq=0)
    assert any(e.event_type == "avenger_final_review" for e in events)

    # Cleanup generated dir if created
    proj_dir = resolve_project_dir(project)
    if proj_dir.exists():
        import shutil
        shutil.rmtree(proj_dir, ignore_errors=True)


@pytest.mark.asyncio
async def test_red_siren_and_hulk_smash_repair_loop(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    project = Project(
        id="avengers-proj-repair",
        name="RepairService",
        idea="Build a math service with add function.",
    )
    ProjectStorage.save(project)

    provider = MockAvengersProvider(write_secret=True, fix_secret_on_repair=True)
    orch = SteveRogersOrchestrator(override_provider=provider)
    state = await orch.run_workflow(
        project,
        AvengersRunRequest(task_type="full_lifecycle", max_repair_attempts=2),
    )

    assert provider.repair_called == 1
    assert state.repair_attempts == 1
    assert state.status == "COMPLETED"
    assert state.final_verdict == "APPROVED"

    proj_dir = resolve_project_dir(project)
    if proj_dir.exists():
        import shutil
        shutil.rmtree(proj_dir, ignore_errors=True)


@pytest.mark.asyncio
async def test_max_repair_attempts_prevents_infinite_loop(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    project = Project(
        id="avengers-proj-blocked",
        name="BlockedService",
        idea="Build a math service with add function.",
    )
    ProjectStorage.save(project)

    provider = MockAvengersProvider(write_secret=True, fix_secret_on_repair=False)
    orch = SteveRogersOrchestrator(override_provider=provider)
    state = await orch.run_workflow(
        project,
        AvengersRunRequest(task_type="full_lifecycle", max_repair_attempts=1),
    )

    assert provider.repair_called == 1
    assert state.status == "BLOCKED"
    assert "Max repair attempts" in (state.error_message or "")

    proj_dir = resolve_project_dir(project)
    if proj_dir.exists():
        import shutil
        shutil.rmtree(proj_dir, ignore_errors=True)


def test_avengers_api_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    client = TestClient(app, client=("127.0.0.1", 50000))

    roster_res = client.get("/api/avengers/roster")
    assert roster_res.status_code == 200
    agents = roster_res.json()["agents"]
    assert len(agents) == 6
    assert {a["agent_id"] for a in agents} == {
        "steve_rogers",
        "tony_stark",
        "bruce_banner",
        "natasha_romanoff",
        "clint_barton",
        "thor",
    }

    proj = Project(id="av-api-1", name="ApiProj", idea="Simple API")
    ProjectStorage.save(proj)

    status_res = client.get(f"/api/projects/{proj.id}/avengers/status")
    assert status_res.status_code == 200
    assert status_res.json()["project_id"] == proj.id

    cancel_res = client.post(f"/api/projects/{proj.id}/avengers/cancel")
    assert cancel_res.status_code == 200
    assert cancel_res.json()["cancelled"] is True


@pytest.mark.asyncio
async def test_unavailable_provider_fails_honestly(tmp_path, monkeypatch):
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    project = Project(
        id="avengers-proj-noprov",
        name="NoProv",
        idea="Build API",
        ai_team_config={
            "operating_mode": "online",
            "roles": {
                "architect": {
                    "role": "architect",
                    "provider_id": "gemini",
                    "model_id": "gemini-2.5-pro",
                    "is_local": False,
                    "enabled": True,
                },
                "developer": {
                    "role": "developer",
                    "provider_id": "gemini",
                    "model_id": "gemini-2.5-pro",
                    "is_local": False,
                    "enabled": True,
                },
                "reviewer": {
                    "role": "reviewer",
                    "provider_id": "groq",
                    "model_id": "llama-3.3-70b-versatile",
                    "is_local": False,
                    "enabled": True,
                },
            },
        },
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    ProjectStorage.save(project)

    orch = SteveRogersOrchestrator()
    state = await orch.run_workflow(project, AvengersRunRequest(task_type="architecture"))
    assert state.status == "FAILED"
    assert state.agents["tony_stark"].status == "FAILED"
    assert state.agents["tony_stark"].last_output is not None
    assert "unavailable" in state.agents["tony_stark"].last_output.analysis.lower()

