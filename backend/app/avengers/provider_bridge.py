"""Provider resolution bridge for Avengers agents preserving user provider preferences."""

from __future__ import annotations

from typing import Optional, Tuple

from ..ai.communication_manager import ROGERSAICommunicationManager
from ..ai.models import AITeamConfig
from ..models import Project
from ..providers.base import AIProvider
from ..providers.resolver import (
    CLOUD_INFERENCE_PROVIDERS,
    ProviderConfigurationError,
    get_user_ai_provider,
    resolve_provider,
)
from .contracts import AVENGERS_ROSTER, AgentId


def resolve_avenger_provider(
    agent_id: AgentId,
    project: Optional[Project] = None,
    user_id: Optional[str] = None,
    override_provider: Optional[AIProvider] = None,
    allow_env_fallback: bool = True,
) -> Tuple[Optional[AIProvider], str, str, Optional[str]]:
    """
    Resolves the configured AIProvider for an Avenger without overriding user preferences.
    Strictly enforces Online Mode (cloud only) and Local Mode (local only) boundaries.

    Returns:
        (provider_or_none, provider_id, model_id, error_or_none)
    """
    if override_provider is not None:
        return (
            override_provider,
            override_provider.provider_id,
            override_provider.model_id,
            None,
        )

    uid = user_id or (project.owner_user_id if project else None)
    team_cfg: Optional[AITeamConfig] = ROGERSAICommunicationManager.get_effective_team_config(
        project=project,
        user_id=uid,
    )

    spec = AVENGERS_ROSTER[agent_id]
    if team_cfg is not None:
        mode = team_cfg.operating_mode
        # Check explicit agent_id key first, then legacy role key
        assignment = team_cfg.roles.get(agent_id) or team_cfg.roles.get(spec.legacy_role_key)
        if assignment and assignment.enabled:
            pid = assignment.provider_id.strip().lower()
            if mode == "online" and pid not in CLOUD_INFERENCE_PROVIDERS:
                return (
                    None,
                    pid,
                    assignment.model_id,
                    f"ONLINE mode requires cloud providers; '{pid}' is not permitted for {spec.character_name}.",
                )
            if mode == "local" and pid in CLOUD_INFERENCE_PROVIDERS:
                return (
                    None,
                    pid,
                    assignment.model_id,
                    f"LOCAL mode forbids cloud provider '{pid}' for {spec.character_name}.",
                )
            try:
                provider = resolve_provider(
                    provider_id=pid,
                    model=assignment.model_id,
                    user_id=uid,
                    allow_env_fallback=allow_env_fallback and uid is None,
                    num_ctx=team_cfg.num_ctx,
                )
                return provider, pid, assignment.model_id, None
            except ProviderConfigurationError as exc:
                return None, pid, assignment.model_id, str(exc)

        if mode == "online":
            return (
                None,
                "unconfigured",
                "none",
                f"ONLINE mode requires a configured cloud provider for {spec.character_name}.",
            )

    # Fallback to user's primary configured provider (never silently swaps to another provider)
    try:
        provider = get_user_ai_provider(uid)
        return provider, provider.provider_id, provider.model_id, None
    except ProviderConfigurationError as exc:
        return None, "unconfigured", "none", str(exc)
