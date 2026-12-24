"""Regression tests for critical bugs identified in the develop-v2 @ 18937b6 audit."""

from __future__ import annotations

import shutil
import pytest

from backend.app.avengers.contracts import AgentTaskInput
from backend.app.avengers.orchestrator import SteveRogersOrchestrator
from backend.app.avengers.specialists import ClintBartonAgent, ThorAgent
from backend.app.delivery.service import (
    generate_mission_report,
    generate_verification_report_markdown,
    get_verification_summary,
)
from backend.app.delivery.support import sanitize_diagnostics, triage_bug_specialists
from backend.app.models import Architecture, Blueprint, Project, TechStack
from backend.app.providers.ollama_provider import OllamaProvider
from backend.app.providers.resolver import get_user_ai_provider
from backend.app.scaffolder import resolve_project_dir
from backend.app.security.models import UserPreferences
from backend.app.security.stores import PreferencesStore, UserStore
from backend.app.security.vault import VaultService
from backend.app.storage import ProjectStorage


def test_ollama_preference_not_overridden_by_cloud_vault_key(tmp_path, monkeypatch):
    """Bug 1: Explicit 'ollama' preference must return OllamaProvider even when cloud keys exist."""
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ROGERS_VAULT_SECRET", "test-vault-secret-for-regression-123456")

    user = UserStore.upsert_google_user(
        google_sub="sub-ollama-local",
        email="local@example.com",
        display_name="Local User",
        picture_url=None,
    )
    # Save a cloud credential in the vault
    VaultService.add_credential(
        user_id=user.id,
        provider="groq",
        label="My Groq Key",
        raw_api_key="gsk_" + "a" * 32,
    )
    # Explicitly select local Ollama
    PreferencesStore.save(
        UserPreferences(
            user_id=user.id,
            default_ai_provider="ollama",
            default_model="qwen3:4b",
        )
    )

    provider = get_user_ai_provider(user.id)
    assert isinstance(provider, OllamaProvider)
    assert provider.model_id == "qwen3:4b"


@pytest.mark.asyncio
async def test_clint_fails_when_files_exist_but_requirements_unmatched(tmp_path, monkeypatch):
    """Bug 2: Clint must report FAIL if files exist but zero requirement keywords match."""
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    project = Project(
        id="clint-reg-1",
        name="ClintReg",
        idea="Implement JWT authentication and billing webhooks",
        blueprint=Blueprint(
            summary="Reg test",
            requirements=["Implement authentication", "Process billing webhooks"],
            tech_stack=TechStack(frontend="None", backend="Python", database="None", ai="Mock"),
            architecture=Architecture(description="Empty stub", components=["stub"]),
            development_tasks=[],
            next_steps=[],
        ),
    )
    ProjectStorage.save(project)

    proj_dir = resolve_project_dir(project)
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "unrelated.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")

    try:
        clint = ClintBartonAgent()
        out = await clint.execute(
            project,
            AgentTaskInput(
                project_id=project.id,
                task_id="t1",
                project_requirements=project.idea,
                assigned_responsibility="Verify requirements",
            ),
            prior_outputs=[],
        )
        assert out.execution_status == "FAILED"
        assert out.evidence["verification_verdict"] == "FAIL"
        assert len(out.evidence["missing_requirements"]) == 2
    finally:
        if proj_dir.exists():
            shutil.rmtree(proj_dir, ignore_errors=True)


@pytest.mark.asyncio
async def test_thor_reports_degraded_when_project_missing_from_storage(tmp_path, monkeypatch):
    """Bug 3: Thor backend_health must not be hardcoded to 'healthy' via 'or True'."""
    monkeypatch.setenv("ROGERS_DATA_DIR", str(tmp_path / "data"))
    missing_project = Project(
        id="thor-missing-proj",
        name="MissingProj",
        idea="Does not exist in storage",
    )
    thor = ThorAgent()
    out = await thor.execute(
        missing_project,
        AgentTaskInput(
            project_id=missing_project.id,
            task_id="t1",
            project_requirements=missing_project.idea,
            assigned_responsibility="Check infra health",
        ),
    )
    assert out.evidence["backend_health"] == "degraded"


def test_verification_summary_and_security_report_honest_with_zero_tests():
    """Bug 4: Zero executed tests must yield 'unverified', and missing scan must not claim PASSED."""
    project = Project(
        id="honest-rep-1",
        name="HonestReport",
        idea="Test honest reporting",
        mission_state={
            "avengers_v2": {
                "status": "COMPLETED",
                "final_verdict": "APPROVED",
                "agents": {
                    "natasha_romanoff": {
                        "last_output": {
                            "evidence": {
                                "executed_test_results": {
                                    "tests_total": 0,
                                    "tests_passed": 0,
                                    "tests_failed": 0,
                                }
                            }
                        }
                    }
                },
            }
        },
    )

    summary = get_verification_summary(project)
    assert summary.status == "unverified"
    assert summary.pass_rate_percent == 0.0
    assert summary.verified_tasks == 0

    report = generate_mission_report(project)
    assert report.security_audit["security_scan_executed"] is False
    assert report.security_audit["security_scan_clean"] is False

    md = generate_verification_report_markdown(project, summary)
    assert "`NOT_RUN`" in md


def test_verification_report_flags_blocking_security_findings():
    """Bug 4: Blocking Natasha findings must mark security audit FAILED in report & markdown."""
    project = Project(
        id="sec-fail-1",
        name="SecFail",
        idea="Security failure test",
        mission_state={
            "avengers_v2": {
                "status": "BLOCKED",
                "agents": {
                    "natasha_romanoff": {
                        "last_output": {
                            "evidence": {
                                "red_siren_triggered": True,
                                "security_findings": [
                                    {
                                        "file": "app.py",
                                        "severity": "CRITICAL",
                                        "finding": "Hardcoded key",
                                    }
                                ],
                            }
                        }
                    }
                },
            }
        },
    )
    report = generate_mission_report(project)
    assert report.security_audit["security_scan_executed"] is True
    assert report.security_audit["security_scan_clean"] is False

    md = generate_verification_report_markdown(project, report.verification_summary)
    assert "`FAILED`" in md
    assert "Hardcoded key" in md


@pytest.mark.parametrize(
    "category",
    [
        "installation",
        "dependency",
        "configuration",
        "startup",
        "runtime",
        "functional_bug",
        "performance",
        "security",
        "deployment",
    ],
)
def test_triage_bug_specialists_matches_orchestrator_plan(category):
    """Bug 5: triaged_agents must exactly match what SteveRogersOrchestrator schedules."""
    triaged, task_type = triage_bug_specialists(category)
    planned, _ = SteveRogersOrchestrator.plan_agents_for_task(task_type)
    assert triaged == planned
    assert "natasha_romanoff" in planned
    assert "clint_barton" in planned


def test_sanitize_diagnostics_redacts_extended_token_patterns():
    """Bug 7: Redact HuggingFace, GitHub PAT, AWS AKIA, and xAI keys in addition to existing ones."""
    fake_hf = "hf_" + "A1b2C3d4E5f6G7h8I9j0"
    fake_ghp = "ghp_" + "Z9y8X7w6V5u4T3s2R1q0P9o8"
    fake_gh_pat = "github_pat_" + "1234567890abcdef_1234567890abcdef"
    fake_aws = "AKIA" + "1234567890ABCDEF"
    fake_xai = "xai-" + "abcdefghijklmnop1234"
    raw = f"hf={fake_hf} gh={fake_ghp} pat={fake_gh_pat} aws={fake_aws} xai={fake_xai}"
    cleaned = sanitize_diagnostics(raw)
    for secret in (fake_hf, fake_ghp, fake_gh_pat, fake_aws, fake_xai):
        assert secret not in cleaned
    assert "[REDACTED_HF_TOKEN]" in cleaned
    assert "[REDACTED_GITHUB_TOKEN]" in cleaned
    assert "[REDACTED_AWS_KEY]" in cleaned
    assert "[REDACTED_XAI_KEY]" in cleaned


def test_sanitize_diagnostics_redacts_cloudflare_credentials_safely():
    """Redacts Cloudflare API tokens, account IDs, and API URLs without scrubbing ordinary logs."""
    fake_cfut = "cfut_" + "a1b2c3d4e5f6g7h8i9j0k1l2"
    fake_cfat = "cfat_" + "z9y8x7w6v5u4t3s2r1q0p9o8"
    fake_legacy_tok = "cf_fake_opaque_token_0123456789abcdef"
    fake_legacy_tok_colon = "cf_fake_colon_token_9876543210fedcba"
    fake_account_id = "0123456789abcdef0123456789abcdef"
    fake_account_id_colon = "fedcba9876543210fedcba9876543210"

    raw = (
        f"user_tok={fake_cfut} acct_tok={fake_cfat} "
        f"CLOUDFLARE_API_TOKEN={fake_legacy_tok} "
        f"CF_API_TOKEN: {fake_legacy_tok_colon} "
        f"CLOUDFLARE_ACCOUNT_ID={fake_account_id} "
        f"CF_ACCOUNT_ID: {fake_account_id_colon} "
        f"POST https://api.cloudflare.com/client/v4/accounts/{fake_account_id}/ai/run/@cf/meta/llama-3.1-8b-instruct "
        f"Authorization: Bearer {fake_legacy_tok} "
        f"status=500 message='ordinary log value 1234567890' model=@cf/meta/llama-3.1-8b-instruct"
    )
    cleaned = sanitize_diagnostics(raw)

    for secret in (
        fake_cfut,
        fake_cfat,
        fake_legacy_tok,
        fake_legacy_tok_colon,
        fake_account_id,
        fake_account_id_colon,
    ):
        assert secret not in cleaned

    assert "user_tok=[REDACTED_CLOUDFLARE_TOKEN]" in cleaned
    assert "acct_tok=[REDACTED_CLOUDFLARE_TOKEN]" in cleaned
    assert "CLOUDFLARE_API_TOKEN=[REDACTED_CLOUDFLARE_TOKEN]" in cleaned
    assert "CF_API_TOKEN: [REDACTED_CLOUDFLARE_TOKEN]" in cleaned
    assert "CLOUDFLARE_ACCOUNT_ID=[REDACTED_CLOUDFLARE_ACCOUNT_ID]" in cleaned
    assert "CF_ACCOUNT_ID: [REDACTED_CLOUDFLARE_ACCOUNT_ID]" in cleaned
    assert "https://api.cloudflare.com/client/v4/accounts/[REDACTED_CLOUDFLARE_ACCOUNT_ID]/ai/run/@cf/meta/llama-3.1-8b-instruct" in cleaned
    assert "Authorization: Bearer [REDACTED_TOKEN]" in cleaned
    # Ordinary log values must remain intact
    assert "status=500" in cleaned
    assert "ordinary log value 1234567890" in cleaned
    assert "@cf/meta/llama-3.1-8b-instruct" in cleaned
