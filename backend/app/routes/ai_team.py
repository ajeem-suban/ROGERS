"""AI Team configuration, Operating Mode validation, and Ollama model discovery routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from ..ai.communication_manager import ROGERSAICommunicationManager
from ..ai.models import AITeamConfig
from ..providers.ollama_provider import OllamaProvider
from ..security.audit import log_security_event
from ..security.dependencies import get_optional_user, verify_optional_csrf
from ..security.models import UserProfile
from ..security.stores import PreferencesStore

router = APIRouter(prefix="/api/ai", tags=["AI Team & Operating Modes"])


@router.get("/ollama/models")
async def discover_ollama_models():
    """Discovers locally installed Ollama models."""
    provider = OllamaProvider()
    try:
        models = await provider.list_models()
        return {
            "available": True,
            "base_url": provider.base_url,
            "models": models,
        }
    except Exception as exc:
        return {
            "available": False,
            "base_url": provider.base_url,
            "models": [],
            "error": str(exc),
        }


@router.get("/team")
async def get_ai_team(user: Optional[UserProfile] = Depends(get_optional_user)):
    """Returns the user's saved AI Team configuration, if any."""
    if not user:
        return {"configured": False, "team": None}
    prefs = PreferencesStore.get_for_user(user.id)
    return {
        "configured": bool(prefs.ai_team),
        "team": prefs.ai_team,
    }


@router.put("/team")
async def save_ai_team(
    payload: AITeamConfig,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
):
    """Validates and saves the user's AI Team and Operating Mode configuration."""
    validation = ROGERSAICommunicationManager.validate_team_config(payload, require_verified=False)
    if not validation.valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "Invalid AI team configuration.", "errors": validation.errors},
        )
    if user:
        prefs = PreferencesStore.get_for_user(user.id)
        prefs.ai_team = payload.model_dump()
        PreferencesStore.save(prefs)
        log_security_event(
            "ai_team_updated",
            user_id=user.id,
            outcome="success",
            detail=f"Updated AI team config (mode={payload.operating_mode}).",
        )
    return {"team": payload.model_dump(), "validation": validation.model_dump()}


@router.post("/team/validate")
async def validate_ai_team(payload: AITeamConfig):
    """Validates operating mode rules and role assignments without saving."""
    validation = ROGERSAICommunicationManager.validate_team_config(payload, require_verified=False)
    return validation.model_dump()


@router.post("/team/verify")
async def verify_ai_team(
    payload: AITeamConfig,
    user: Optional[UserProfile] = Depends(verify_optional_csrf),
):
    """Runs live connection and capability checks on all enabled roles in the AI team."""
    uid = user.id if user else None
    updated_team, validation = await ROGERSAICommunicationManager.verify_team_capabilities(
        payload,
        user_id=uid,
        allow_env_fallback=(uid is None),
    )
    if user:
        prefs = PreferencesStore.get_for_user(user.id)
        prefs.ai_team = updated_team.model_dump()
        PreferencesStore.save(prefs)
    return {
        "team": updated_team.model_dump(),
        "validation": validation.model_dump(),
    }


@router.get("/providers/health")
async def get_provider_health(
    project_id: Optional[str] = None,
    user: Optional[UserProfile] = Depends(get_optional_user),
):
    """Returns real-time provider rate-limit, cooldown, and token-usage telemetry.

    Never fabricates unknown quota values; displays 'Not reported by provider'.
    Verifies project ownership when project_id is provided.
    """
    from ..ai.rate_limits import ProviderRateLimitManager
    from ..ai.token_budget import ContextBudgetManager
    from ..storage import ProjectStorage

    if project_id:
        proj = ProjectStorage.get_by_id(project_id)
        if not proj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
        if proj.owner_user_id is not None and (user is None or proj.owner_user_id != user.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    records = [
        ProviderRateLimitManager.format_display(rec)
        for rec in ProviderRateLimitManager.list_records(user_id=user.id if user else None)
    ]
    return {
        "providers": records,
        "token_usage": ContextBudgetManager.get_usage_summary(project_id=project_id),
    }
