"""User privacy, preferences, data export, and account deletion routes."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil

from fastapi import APIRouter, Depends, HTTPException, Response, status

from ..delivery.service import DIST_PACKAGES_DIR
from ..scaffolder import GENERATED_BASE_DIR, resolve_project_dir

from ..security.audit import (
    get_user_audit_events,
    log_security_event,
    purge_user_audit_events,
)
from ..security.dependencies import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    get_current_user,
    verify_csrf,
)
from ..security.models import (
    AccountDeleteRequest,
    PrivacyDataSummary,
    UserPreferences,
    UserPreferencesUpdate,
    UserProfile,
    UserProfilePublic,
    UserProfileUpdate,
)
from ..security.stores import PreferencesStore, SessionStore, UserStore
from ..security.vault import VaultService
from ..storage import ProjectStorage

router = APIRouter(prefix="/api/privacy", tags=["Privacy & Data Rights"])


@router.get("/data-summary", response_model=PrivacyDataSummary)
async def get_privacy_data_summary(
    user: UserProfile = Depends(get_current_user),
) -> PrivacyDataSummary:
    creds = VaultService.list_credentials(user.id)
    owned_projects = [p for p in ProjectStorage.get_all() if p.owner_user_id == user.id]
    active_sessions = SessionStore.count_active_for_user(user.id)
    audit_events = get_user_audit_events(user.id, limit=500)

    return PrivacyDataSummary(
        user_id=user.id,
        stored_categories=[
            "Account profile (internal ID, Google sub, email, display name)",
            "User preferences (theme, default AI provider/model)",
            "Hashed authentication sessions",
            "AES-256-GCM encrypted API provider credentials",
            "User-owned ROGERS projects",
            "Privacy-preserving security audit metadata",
        ],
        active_sessions_count=active_sessions,
        encrypted_credentials_count=len(creds),
        owned_projects_count=len(owned_projects),
        audit_events_count=len(audit_events),
        backup_retention_policy=(
            "Live stores are removed immediately upon account deletion. "
            "If you maintain external filesystem backups or .bak snapshots, "
            "purge or expire those backups within 30 days."
        ),
        legal_notice=(
            "ROGERS is a local-first open-source tool. Encryption and privacy controls "
            "support data minimization and user rights, but do not by themselves "
            "constitute formal legal certification under DPDP Act 2023 or GDPR."
        ),
    )


@router.get("/export")
async def export_user_data(user: UserProfile = Depends(get_current_user)):
    prefs = PreferencesStore.get_for_user(user.id)
    creds = VaultService.list_credentials(user.id)
    owned_projects = [
        p.model_dump() for p in ProjectStorage.get_all() if p.owner_user_id == user.id
    ]
    audit_events = get_user_audit_events(user.id, limit=200)

    log_security_event("privacy_data_exported", user_id=user.id, outcome="success")
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "note": "Decrypted API keys are intentionally excluded from exports for security.",
        "profile": UserStore.to_public(user).model_dump(),
        "preferences": prefs.model_dump(),
        "credentials_metadata": [c.model_dump() for c in creds],
        "projects": owned_projects,
        "security_audit_events": audit_events,
    }


@router.patch("/profile", response_model=UserProfilePublic)
async def update_profile(
    payload: UserProfileUpdate,
    user: UserProfile = Depends(verify_csrf),
) -> UserProfilePublic:
    updated = UserStore.update_profile(user.id, display_name=payload.display_name)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    log_security_event("profile_updated", user_id=user.id, outcome="success")
    return UserStore.to_public(updated)


@router.patch("/preferences", response_model=UserPreferences)
async def update_preferences(
    payload: UserPreferencesUpdate,
    user: UserProfile = Depends(verify_csrf),
) -> UserPreferences:
    prefs = PreferencesStore.get_for_user(user.id)
    if payload.theme is not None:
        prefs.theme = payload.theme
    if payload.default_ai_provider is not None:
        prefs.default_ai_provider = payload.default_ai_provider.strip()
    if payload.default_model is not None:
        prefs.default_model = payload.default_model.strip()
    if payload.ai_team is not None:
        from ..ai.communication_manager import ROGERSAICommunicationManager
        from ..ai.models import AITeamConfig
        try:
            team_cfg = AITeamConfig.model_validate(payload.ai_team)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid AI team configuration: {exc}",
            ) from exc
        validation = ROGERSAICommunicationManager.validate_team_config(team_cfg, require_verified=False)
        if not validation.valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Invalid AI team configuration.", "errors": validation.errors},
            )
        prefs.ai_team = team_cfg.model_dump()
    if payload.acknowledge_privacy_notice:
        prefs.privacy_notice_acknowledged_at = datetime.now(timezone.utc).isoformat()
    saved = PreferencesStore.save(prefs)
    log_security_event("preferences_updated", user_id=user.id, outcome="success")
    return saved


@router.post("/deactivate")
async def deactivate_account(
    response: Response,
    user: UserProfile = Depends(verify_csrf),
):
    UserStore.deactivate_user(user.id)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"status": "deactivated"}


@router.delete("/account")
async def delete_account(
    payload: AccountDeleteRequest,
    response: Response,
    user: UserProfile = Depends(verify_csrf),
):
    uid = user.id
    deleted_projects = 0
    if payload.delete_owned_projects:
        user_workspace_root = (GENERATED_BASE_DIR / "users" / uid).resolve()
        user_pkg_root = (DIST_PACKAGES_DIR / "users" / uid).resolve()

        for proj in ProjectStorage.get_all():
            if proj.owner_user_id != uid:
                continue

            # Safely remove user-owned scaffolded workspace if inside user's isolated root
            try:
                proj_dir = resolve_project_dir(proj)
                if (
                    proj_dir.exists()
                    and not proj_dir.is_symlink()
                    and proj_dir.is_relative_to(user_workspace_root)
                ):
                    shutil.rmtree(proj_dir, ignore_errors=True)
            except ValueError:
                pass

            # Safely remove user-owned delivery package zip if inside user's isolated package root
            if proj.package_metadata and proj.package_metadata.package_path:
                pkg_path = Path(proj.package_metadata.package_path).resolve()
                if (
                    pkg_path.exists()
                    and pkg_path.is_file()
                    and not pkg_path.is_symlink()
                    and pkg_path.is_relative_to(user_pkg_root)
                ):
                    pkg_path.unlink(missing_ok=True)

            if ProjectStorage.delete(proj.id):
                deleted_projects += 1

        # Clean up empty per-user directories
        for empty_dir in (user_workspace_root, user_pkg_root):
            if empty_dir.exists() and empty_dir.is_dir() and not any(empty_dir.iterdir()):
                empty_dir.rmdir()

    VaultService.delete_user_vault(uid)
    PreferencesStore.delete_for_user(uid)
    SessionStore.delete_all_for_user(uid)
    purge_user_audit_events(uid)
    UserStore.delete_user(uid)

    log_security_event(
        "account_deleted",
        user_id=None,
        outcome="success",
        detail="User account and associated live data deleted.",
        metadata={"deleted_projects_count": deleted_projects},
    )

    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {
        "status": "deleted",
        "deleted_projects": deleted_projects,
        "backup_note": "Live account data, vault, and sessions removed. Historical backups expire per retention policy.",
    }
