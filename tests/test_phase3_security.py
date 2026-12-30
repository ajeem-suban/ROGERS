"""Phase 3 security regression tests (one or more tests per finding)."""

from __future__ import annotations

import pytest

from backend.app.models import Project
from backend.app.scaffolder import resolve_project_dir


def test_f3_anonymous_same_name_projects_use_distinct_directories():
    p1 = Project(id="11111111-1111-1111-1111-111111111111", name="My App", idea="a", owner_user_id=None)
    p2 = Project(id="22222222-2222-2222-2222-222222222222", name="My App", idea="b", owner_user_id=None)

    d1 = resolve_project_dir(p1)
    d2 = resolve_project_dir(p2)

    assert d1 != d2
    assert d1.name == "my-app-11111111-1111-1111-1111-111111111111"
    assert d2.name == "my-app-22222222-2222-2222-2222-222222222222"
