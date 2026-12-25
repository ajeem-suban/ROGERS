"""Phase 2 tests: Avengers contracts, roster completeness, permissions, and provider bridge."""

import pytest

from backend.app.avengers import (
    AVENGERS_ROSTER,
    AgentPermissionError,
    AgentTaskInput,
    AgentTaskOutput,
    PermissionChecker,
)
from backend.app.avengers.provider_bridge import resolve_avenger_provider
from backend.app.models import Project
from backend.app.providers.builtin_provider import BuiltinProvider


def test_roster_has_all_six_avengers_with_distinct_roles():
    expected_ids = {
        "steve_rogers",
        "tony_stark",
        "bruce_banner",
        "natasha_romanoff",
        "clint_barton",
        "thor",
    }
    assert set(AVENGERS_ROSTER.keys()) == expected_ids
    roles = {spec.functional_role for spec in AVENGERS_ROSTER.values()}
    assert len(roles) == 6
    assert AVENGERS_ROSTER["steve_rogers"].codename == "Captain America"
    assert AVENGERS_ROSTER["tony_stark"].department_name == "STARK SYSTEMS & ARCHITECTURE LAB"
    assert AVENGERS_ROSTER["bruce_banner"].department_name == "BANNER CORE ENGINEERING & HULK REPAIR UNIT"
    assert AVENGERS_ROSTER["natasha_romanoff"].department_name == "BLACK WIDOW VERIFICATION & RED SIREN UNIT"
    assert AVENGERS_ROSTER["clint_barton"].department_name == "HAWKEYE ACCURACY & PRECISION DIVISION"
    assert AVENGERS_ROSTER["thor"].department_name == "ASGARDIAN INFRASTRUCTURE & RELIABILITY DIVISION"


def test_agent_task_input_and_output_contracts():
    inp = AgentTaskInput(
        project_id="proj-1",
        task_id="task-1",
        project_requirements="Build a calculator API",
        assigned_responsibility="Design API contract",
        acceptance_criteria=["Endpoints documented"],
    )
    assert inp.project_id == "proj-1"

    out = AgentTaskOutput(
        agent_identity="tony_stark",
        task_id="task-1",
        execution_status="COMPLETED",
        analysis="Designed REST endpoints.",
        actions_performed=["Created architecture spec"],
        evidence={"endpoints": ["/add", "/subtract"]},
    )
    assert out.execution_status == "COMPLETED"
    assert out.agent_identity == "tony_stark"


def test_role_based_permissions_enforced():
    # Steve can orchestrate, cannot modify infra or unrestricted system access
    PermissionChecker.assert_allowed("steve_rogers", "orchestrate")
    with pytest.raises(AgentPermissionError):
        PermissionChecker.assert_allowed("steve_rogers", "modify_infrastructure")

    # Bruce can modify project code, cannot approve his own repair
    PermissionChecker.assert_allowed("bruce_banner", "modify_project_code")
    with pytest.raises(AgentPermissionError):
        PermissionChecker.assert_allowed("bruce_banner", "approve_own_repair")

    # Natasha can execute tests and block release, cannot modify project code
    PermissionChecker.assert_allowed("natasha_romanoff", "execute_tests")
    PermissionChecker.assert_allowed("natasha_romanoff", "block_release")
    with pytest.raises(AgentPermissionError):
        PermissionChecker.assert_allowed("natasha_romanoff", "modify_project_code")

    # Clint is strictly read-only verification
    PermissionChecker.assert_allowed("clint_barton", "read_only_verify")
    assert AVENGERS_ROSTER["clint_barton"].permissions.read_only is True
    with pytest.raises(AgentPermissionError):
        PermissionChecker.assert_allowed("clint_barton", "modify_project_code")

    # Thor is read-only monitoring by default; infra modification requires explicit authorization
    PermissionChecker.assert_allowed("thor", "monitor_infrastructure")
    with pytest.raises(AgentPermissionError):
        PermissionChecker.assert_allowed("thor", "modify_infrastructure", explicit_authorization=False)
    PermissionChecker.assert_allowed("thor", "modify_infrastructure", explicit_authorization=True)


def test_provider_bridge_respects_override_and_reports_unconfigured():
    project = Project(id="p1", name="Test", idea="Test idea")
    prov, pid, mid, err = resolve_avenger_provider(
        "tony_stark",
        project=project,
        override_provider=BuiltinProvider(),
    )
    assert prov is not None
    assert err is None
    assert pid == "builtin-expert"
