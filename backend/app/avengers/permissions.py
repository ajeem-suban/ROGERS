"""Role-based permission enforcement for the six Avengers engineering agents."""

from __future__ import annotations

from .contracts import AVENGERS_ROSTER, AgentId, PermissionAction


class AgentPermissionError(PermissionError):
    """Raised when an agent attempts an action outside its authorized role permissions."""


class PermissionChecker:
    """Enforces least-privilege role boundaries across all Avengers agents."""

    @staticmethod
    def is_allowed(
        agent_id: AgentId,
        action: PermissionAction,
        explicit_authorization: bool = False,
    ) -> bool:
        spec = AVENGERS_ROSTER[agent_id]
        profile = spec.permissions

        if action in profile.denied_actions:
            return False
        if action in profile.allowed_actions:
            return True
        if action in profile.requires_approval_actions:
            return explicit_authorization
        return False

    @staticmethod
    def assert_allowed(
        agent_id: AgentId,
        action: PermissionAction,
        explicit_authorization: bool = False,
    ) -> None:
        spec = AVENGERS_ROSTER[agent_id]
        profile = spec.permissions

        if action in profile.denied_actions:
            raise AgentPermissionError(
                f"Permission denied: {spec.character_name} ({spec.codename}) is forbidden from '{action}'."
            )
        if action in profile.requires_approval_actions and not explicit_authorization:
            raise AgentPermissionError(
                f"Authorization required: {spec.character_name} ({spec.codename}) requires explicit approval for '{action}'."
            )
        if action not in profile.allowed_actions and action not in profile.requires_approval_actions:
            raise AgentPermissionError(
                f"Permission denied: {spec.character_name} ({spec.codename}) is not permitted to perform '{action}'."
            )
