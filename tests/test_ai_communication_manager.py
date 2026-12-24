import json
from types import SimpleNamespace
import pytest

from backend.app.ai.communication_manager import (
    ROGERSAICommunicationManager,
    OperatingModeViolationError,
    TeamConfigurationError,
)
from backend.app.ai.context_manager import ProjectContextManager, redact_secrets
from backend.app.ai.models import AITeamConfig, HybridPrivacyPolicy, RoleAssignment
from backend.app.implementation.models import (
    FailureAnalysis,
    FileOperation,
    ImplementationProposal,
    ReviewFinding,
    ReviewResult,
)
from backend.app.implementation.service import TaskImplementationService, _build_sanitized_subprocess_env
from backend.app.models import Architecture, Blueprint, DevelopmentTask, Project, TechStack
from backend.app.providers.base import AIProvider
from backend.app.storage import ProjectStorage


def _make_role(role: str, provider_id: str, model_id: str, verified: bool = True, is_local: bool = False) -> RoleAssignment:
    return RoleAssignment(
        role=role,
        provider_id=provider_id,
        model_id=model_id,
        is_local=is_local,
        verified=verified,
    )


def test_local_mode_forbids_cloud_providers():
    team = AITeamConfig(
        operating_mode="local",
        roles={
            "architect": _make_role("architect", "ollama", "qwen3:4b", is_local=True),
            "developer": _make_role("developer", "openai", "gpt-4o-mini", is_local=False),
            "reviewer": _make_role("reviewer", "ollama", "llama3.2:3b", is_local=True),
        },
    )
    res = ROGERSAICommunicationManager.validate_team_config(team)
    assert res.valid is False
    assert any("LOCAL mode forbids cloud provider" in e for e in res.errors)


def test_online_mode_requires_three_distinct_verified_models():
    # Same model repeated 3 times must fail
    dup_team = AITeamConfig(
        operating_mode="online",
        roles={
            "architect": _make_role("architect", "openai", "gpt-4o-mini", verified=True),
            "developer": _make_role("developer", "openai", "gpt-4o-mini", verified=True),
            "reviewer": _make_role("reviewer", "openai", "gpt-4o-mini", verified=True),
        },
    )
    res_dup = ROGERSAICommunicationManager.validate_team_config(dup_team, require_verified=True)
    assert res_dup.valid is False
    assert any("3 DISTINCT" in e for e in res_dup.errors)

    # 3 distinct models, but one unverified must fail require_verified=True
    unverified_team = AITeamConfig(
        operating_mode="online",
        roles={
            "architect": _make_role("architect", "gemini", "gemini-2.5-flash", verified=True),
            "developer": _make_role("developer", "anthropic", "claude-3-5-haiku-latest", verified=True),
            "reviewer": _make_role("reviewer", "groq", "llama-3.3-70b-versatile", verified=False),
        },
    )
    res_unv = ROGERSAICommunicationManager.validate_team_config(unverified_team, require_verified=True)
    assert res_unv.valid is False
    assert any("verified capability" in e for e in res_unv.errors)

    # All 3 distinct and verified passes
    unverified_team.roles["reviewer"].verified = True
    res_ok = ROGERSAICommunicationManager.validate_team_config(unverified_team, require_verified=True)
    assert res_ok.valid is True
    assert res_ok.distinct_models_count == 3


def test_hybrid_mode_requires_local_and_cloud_and_three_distinct():
    cloud_only = AITeamConfig(
        operating_mode="hybrid",
        roles={
            "architect": _make_role("architect", "gemini", "gemini-2.5-flash"),
            "developer": _make_role("developer", "openai", "gpt-4o-mini"),
            "reviewer": _make_role("reviewer", "groq", "llama-3.3-70b-versatile"),
        },
    )
    res = ROGERSAICommunicationManager.validate_team_config(cloud_only)
    assert res.valid is False
    assert any("at least 1 local Ollama" in e for e in res.errors)

    valid_hybrid = AITeamConfig(
        operating_mode="hybrid",
        roles={
            "architect": _make_role("architect", "gemini", "gemini-2.5-flash", is_local=False),
            "developer": _make_role("developer", "ollama", "qwen2.5-coder:7b", is_local=True),
            "reviewer": _make_role("reviewer", "anthropic", "claude-3-5-haiku-latest", is_local=False),
        },
    )
    res_ok = ROGERSAICommunicationManager.validate_team_config(valid_hybrid, require_verified=True)
    assert res_ok.valid is True
    assert res_ok.local_models_count == 1
    assert res_ok.cloud_models_count == 2


def test_secret_redaction_and_sanitized_subprocess_env(monkeypatch, tmp_path):
    fake_openai_key = "sk-" + "secret" + "12345678901234567890"
    fake_groq_key = "gsk_" + "abcdef" + "12345678901234"
    monkeypatch.setenv("ROGERS_MASTER_KEY", "super-secret-master-key")
    monkeypatch.setenv("OPENAI_API_KEY", fake_openai_key)
    env = _build_sanitized_subprocess_env(tmp_path)
    assert "ROGERS_MASTER_KEY" not in env
    assert "OPENAI_API_KEY" not in env

    redacted = redact_secrets(f"token={fake_openai_key} and {fake_groq_key}")
    assert "sk-secret" not in redacted
    assert "gsk_abcdef" not in redacted
    assert "[REDACTED_SECRET]" in redacted


@pytest.mark.asyncio
async def test_hybrid_privacy_blocks_cloud_source_code_when_disabled(monkeypatch):
    class _CloudDummy(AIProvider):
        @property
        def name(self):
            return "openai (gpt-4o-mini)"

        @property
        def provider_id(self):
            return "openai"

        @property
        def model_id(self):
            return "gpt-4o-mini"

        async def generate_blueprint(self, project_name, project_idea):
            raise NotImplementedError

        async def generate_task_implementation(self, *args, **kwargs):
            raise AssertionError("Cloud provider should not be called when privacy blocks source code!")

        async def analyze_failure(self, *args, **kwargs):
            raise NotImplementedError

        async def generate_repair(self, *args, **kwargs):
            raise NotImplementedError

    team = AITeamConfig(
        operating_mode="hybrid",
        privacy=HybridPrivacyPolicy(allow_cloud_source_code=False),
        roles={
            "architect": _make_role("architect", "ollama", "qwen3:4b", is_local=True),
            "developer": _make_role("developer", "openai", "gpt-4o-mini", is_local=False),
            "reviewer": _make_role("reviewer", "ollama", "llama3.2:3b", is_local=True),
        },
    )
    monkeypatch.setattr(
        "backend.app.ai.communication_manager.resolve_provider",
        lambda **kwargs: _CloudDummy(),
    )
    mgr = ROGERSAICommunicationManager(team_config=team)
    with pytest.raises(OperatingModeViolationError, match="Hybrid privacy policy"):
        await mgr.request_implementation(
            project=None,
            task_id="t1",
            task_title="Build endpoint",
            task_description="Create API",
            project_context={},
            relevant_files={"backend/app/main.py": "print('secret')"},
        )


@pytest.mark.asyncio
async def test_full_ai_to_ai_review_and_repair_workflow(monkeypatch, tmp_path):
    """Verifies Developer -> Reviewer (reject) -> Developer (revise) -> Reviewer (approve) -> Test -> Repair -> Pass."""
    # Redirect storage and generated projects to tmp_path
    monkeypatch.setattr("backend.app.storage.DATA_DIR", tmp_path / "data")
    monkeypatch.setattr("backend.app.storage.PROJECTS_FILE", tmp_path / "data" / "projects.json")
    monkeypatch.setattr("backend.app.scaffolder.GENERATED_BASE_DIR", tmp_path / "generated")

    state = {"dev_calls": 0, "rev_calls": 0, "repair_calls": 0}

    class _MockCollabProvider(AIProvider):
        @property
        def name(self):
            return "ollama (mock-model)"

        @property
        def provider_id(self):
            return "ollama"

        @property
        def model_id(self):
            return "mock-model"

        @property
        def is_local(self):
            return True

        async def generate_blueprint(self, project_name, project_idea):
            raise NotImplementedError

        async def generate_task_implementation(self, task_title, task_description, project_context, relevant_files):
            state["dev_calls"] += 1
            if state["dev_calls"] == 1:
                # First attempt has an issue Reviewer will flag, and a bug in math
                return ImplementationProposal(
                    summary="Initial calc",
                    changes=[
                        FileOperation(path="backend/app/calc.py", operation="create", content="def add(a, b):\n    return a - b\n"),
                        FileOperation(path="backend/tests/test_calc.py", operation="create", content="from app.calc import add\ndef test_add():\n    assert add(2, 3) == 5\n"),
                    ],
                )
            # Second attempt after Reviewer feedback (still has subtle math bug for test+repair loop)
            assert "reviewer_feedback" in project_context
            return ImplementationProposal(
                summary="Revised calc after review",
                changes=[
                    FileOperation(path="backend/app/calc.py", operation="create", content="def add(a, b):\n    return a - b\n"),
                    FileOperation(path="backend/tests/test_calc.py", operation="create", content="from app.calc import add\ndef test_add():\n    assert add(2, 3) == 5\n"),
                ],
            )

        async def review_implementation(self, task_title, task_description, project_context, proposed_changes, relevant_files):
            state["rev_calls"] += 1
            if state["rev_calls"] == 1:
                return ReviewResult(
                    approved=False,
                    summary="Missing docstring",
                    findings=[ReviewFinding(severity="high", file="backend/app/calc.py", explanation="Needs review revision", recommendation="Revise")],
                )
            return ReviewResult(approved=True, summary="Approved after revision", findings=[])

        async def analyze_failure(self, task_title, task_description, test_output, relevant_files, current_implementation=None):
            return FailureAnalysis(
                root_cause="add() subtracts instead of adding",
                affected_files=["backend/app/calc.py"],
                explanation="assert add(2, 3) == 5 failed because a - b returned -1",
                proposed_fix="Change return a - b to return a + b",
                confidence=0.99,
            )

        async def generate_repair(self, task_title, task_description, failure_analysis, test_output, relevant_files, attempt):
            state["repair_calls"] += 1
            return ImplementationProposal(
                summary="Fixed add() operator",
                changes=[
                    FileOperation(path="backend/app/calc.py", operation="modify", content="def add(a, b):\n    return a + b\n"),
                ],
            )

    proj = Project(
        id="proj-collab-1",
        name="CalcApp",
        idea="Calculator",
        blueprint=Blueprint(
            summary="Calc",
            requirements=["Add numbers"],
            tech_stack=TechStack(frontend="None", backend="Python", database="None", ai="Ollama"),
            architecture=Architecture(description="Simple", components=["calc"]),
            development_tasks=[DevelopmentTask(id="task_1", title="Implement add", description="Add two numbers", priority="high")],
            next_steps=[],
        ),
    )
    ProjectStorage.save(proj)

    service = TaskImplementationService(provider=_MockCollabProvider())
    result = await service.implement_task(proj, "task_1")

    assert state["dev_calls"] == 2
    assert state["rev_calls"] == 2
    assert state["repair_calls"] == 1
    assert result.verified is True
    assert result.status == "success"
    assert result.review_result is not None
    assert result.review_result.approved is True
    assert len(result.repair_attempts) == 1
    first_repair = result.repair_attempts[0]
    assert first_repair.validation.status == "passed"
    assert first_repair.test_result.exit_code == 0
    assert first_repair.test_result.status == "passed"
    assert len(proj.ai_communications) >= 6
