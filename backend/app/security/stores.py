"""Separate JSON-backed stores for user profiles, sessions, and preferences."""

from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from .audit import log_security_event
from .json_store import SECURITY_DATA_DIR, get_file_lock, read_json_dict, write_json_dict
from .models import SessionRecord, UserPreferences, UserProfile, UserProfilePublic

USERS_FILE = SECURITY_DATA_DIR / "users.json"
SESSIONS_FILE = SECURITY_DATA_DIR / "sessions.json"
PREFERENCES_FILE = SECURITY_DATA_DIR / "preferences.json"

DEFAULT_SESSION_TTL_HOURS = int(os.getenv("ROGERS_SESSION_TTL_HOURS", "24"))


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class UserStore:
    @staticmethod
    def get_by_id(user_id: str) -> Optional[UserProfile]:
        raw = read_json_dict(USERS_FILE, allow_missing=True)
        entry = (raw.get("users") or {}).get(user_id)
        if not entry:
            return None
        return UserProfile.model_validate(entry)

    @staticmethod
    def get_by_google_sub(google_sub: str) -> Optional[UserProfile]:
        raw = read_json_dict(USERS_FILE, allow_missing=True)
        sub_index = raw.get("sub_index") or {}
        uid = sub_index.get(google_sub)
        if not uid:
            return None
        entry = (raw.get("users") or {}).get(uid)
        if not entry:
            return None
        return UserProfile.model_validate(entry)

    @staticmethod
    def upsert_google_user(
        *,
        google_sub: str,
        email: str,
        display_name: str,
        picture_url: Optional[str],
    ) -> UserProfile:
        with get_file_lock(USERS_FILE):
            raw = read_json_dict(USERS_FILE, allow_missing=True)
            users: Dict[str, dict] = raw.setdefault("users", {})
            sub_index: Dict[str, str] = raw.setdefault("sub_index", {})
            now = datetime.now(timezone.utc).isoformat()

            existing_uid = sub_index.get(google_sub)
            if existing_uid and existing_uid in users:
                user = UserProfile.model_validate(users[existing_uid])
                if user.status != "active":
                    raise PermissionError("Account is deactivated.")
                user.email = email
                if display_name:
                    user.display_name = display_name
                if picture_url:
                    user.picture_url = picture_url
                user.last_login_at = now
                user.updated_at = now
                users[user.id] = user.model_dump()
                write_json_dict(USERS_FILE, raw)
                return user

            new_uid = str(uuid.uuid4())
            user = UserProfile(
                id=new_uid,
                google_sub=google_sub,
                email=email,
                display_name=display_name or email.split("@")[0],
                picture_url=picture_url,
                status="active",
                created_at=now,
                updated_at=now,
                last_login_at=now,
            )
            users[new_uid] = user.model_dump()
            sub_index[google_sub] = new_uid
            write_json_dict(USERS_FILE, raw)
            return user

    @staticmethod
    def update_profile(user_id: str, *, display_name: Optional[str] = None) -> Optional[UserProfile]:
        with get_file_lock(USERS_FILE):
            raw = read_json_dict(USERS_FILE, allow_missing=True)
            users: Dict[str, dict] = raw.get("users") or {}
            if user_id not in users:
                return None
            user = UserProfile.model_validate(users[user_id])
            if display_name is not None:
                user.display_name = display_name.strip()
            user.updated_at = datetime.now(timezone.utc).isoformat()
            users[user_id] = user.model_dump()
            write_json_dict(USERS_FILE, raw)
            return user

    @staticmethod
    def deactivate_user(user_id: str) -> bool:
        with get_file_lock(USERS_FILE):
            raw = read_json_dict(USERS_FILE, allow_missing=True)
            users: Dict[str, dict] = raw.get("users") or {}
            if user_id not in users:
                return False
            user = UserProfile.model_validate(users[user_id])
            user.status = "deactivated"
            user.updated_at = datetime.now(timezone.utc).isoformat()
            users[user_id] = user.model_dump()
            write_json_dict(USERS_FILE, raw)
        SessionStore.revoke_all_for_user(user_id)
        log_security_event("account_deactivated", user_id=user_id, outcome="success")
        return True

    @staticmethod
    def delete_user(user_id: str) -> bool:
        with get_file_lock(USERS_FILE):
            raw = read_json_dict(USERS_FILE, allow_missing=True)
            users: Dict[str, dict] = raw.get("users") or {}
            sub_index: Dict[str, str] = raw.get("sub_index") or {}
            entry = users.pop(user_id, None)
            if not entry:
                return False
            sub = entry.get("google_sub")
            if sub and sub_index.get(sub) == user_id:
                del sub_index[sub]
            write_json_dict(USERS_FILE, raw)
            return True

    @staticmethod
    def to_public(user: UserProfile) -> UserProfilePublic:
        return UserProfilePublic(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            picture_url=user.picture_url,
            status=user.status,
            created_at=user.created_at,
            last_login_at=user.last_login_at,
            connected_providers=["google"],
        )


class SessionStore:
    @staticmethod
    def create_session(
        user_id: str,
        *,
        user_agent: Optional[str] = None,
        ttl_hours: Optional[int] = None,
    ) -> Tuple[str, str, SessionRecord]:
        raw_token = secrets.token_urlsafe(32)
        raw_csrf = secrets.token_urlsafe(24)
        token_hash = sha256_hex(raw_token)
        csrf_hash = sha256_hex(raw_csrf)
        now_dt = datetime.now(timezone.utc)
        hours = ttl_hours if ttl_hours is not None else DEFAULT_SESSION_TTL_HOURS
        expires_dt = now_dt + timedelta(hours=hours)

        record = SessionRecord(
            token_hash=token_hash,
            user_id=user_id,
            csrf_token_hash=csrf_hash,
            created_at=now_dt.isoformat(),
            expires_at=expires_dt.isoformat(),
            revoked_at=None,
            user_agent_hash=sha256_hex(user_agent) if user_agent else None,
        )
        with get_file_lock(SESSIONS_FILE):
            raw = read_json_dict(SESSIONS_FILE, allow_missing=True)
            sessions: Dict[str, dict] = raw.setdefault("sessions", {})
            sessions[token_hash] = record.model_dump()
            write_json_dict(SESSIONS_FILE, raw)
        log_security_event("session_created", user_id=user_id, outcome="success")
        return raw_token, raw_csrf, record

    @staticmethod
    def validate_session(raw_token: str) -> Optional[SessionRecord]:
        if not raw_token or len(raw_token) < 16:
            return None
        token_hash = sha256_hex(raw_token)
        raw = read_json_dict(SESSIONS_FILE, allow_missing=True)
        entry = (raw.get("sessions") or {}).get(token_hash)
        if not entry:
            return None
        record = SessionRecord.model_validate(entry)
        if record.revoked_at is not None:
            return None
        try:
            exp = datetime.fromisoformat(record.expires_at)
        except ValueError:
            return None
        if datetime.now(timezone.utc) >= exp:
            return None
        return record

    @staticmethod
    def revoke_session(raw_token: str) -> bool:
        if not raw_token:
            return False
        token_hash = sha256_hex(raw_token)
        with get_file_lock(SESSIONS_FILE):
            raw = read_json_dict(SESSIONS_FILE, allow_missing=True)
            sessions: Dict[str, dict] = raw.get("sessions") or {}
            if token_hash not in sessions:
                return False
            rec = SessionRecord.model_validate(sessions[token_hash])
            rec.revoked_at = datetime.now(timezone.utc).isoformat()
            sessions[token_hash] = rec.model_dump()
            write_json_dict(SESSIONS_FILE, raw)
        log_security_event("session_revoked", user_id=rec.user_id, outcome="success")
        return True

    @staticmethod
    def revoke_all_for_user(user_id: str) -> int:
        with get_file_lock(SESSIONS_FILE):
            raw = read_json_dict(SESSIONS_FILE, allow_missing=True)
            sessions: Dict[str, dict] = raw.get("sessions") or {}
            now = datetime.now(timezone.utc).isoformat()
            count = 0
            for th, entry in sessions.items():
                if entry.get("user_id") == user_id and entry.get("revoked_at") is None:
                    entry["revoked_at"] = now
                    count += 1
            if count > 0:
                write_json_dict(SESSIONS_FILE, raw)
        if count > 0:
            log_security_event(
                "sessions_revoked_all",
                user_id=user_id,
                outcome="success",
                detail=f"Revoked {count} active session(s).",
            )
        return count

    @staticmethod
    def delete_all_for_user(user_id: str) -> int:
        with get_file_lock(SESSIONS_FILE):
            raw = read_json_dict(SESSIONS_FILE, allow_missing=True)
            sessions: Dict[str, dict] = raw.get("sessions") or {}
            to_delete = [th for th, entry in sessions.items() if entry.get("user_id") == user_id]
            for th in to_delete:
                del sessions[th]
            if to_delete:
                write_json_dict(SESSIONS_FILE, raw)
            return len(to_delete)

    @staticmethod
    def count_active_for_user(user_id: str) -> int:
        raw = read_json_dict(SESSIONS_FILE, allow_missing=True)
        sessions: Dict[str, dict] = raw.get("sessions") or {}
        now = datetime.now(timezone.utc)
        count = 0
        for entry in sessions.values():
            if entry.get("user_id") != user_id or entry.get("revoked_at") is not None:
                continue
            try:
                if datetime.fromisoformat(entry["expires_at"]) > now:
                    count += 1
            except (KeyError, ValueError):
                continue
        return count


class PreferencesStore:
    @staticmethod
    def get_for_user(user_id: str) -> UserPreferences:
        raw = read_json_dict(PREFERENCES_FILE, allow_missing=True)
        entry = (raw.get("preferences") or {}).get(user_id)
        if entry:
            return UserPreferences.model_validate(entry)
        return UserPreferences(user_id=user_id)

    @staticmethod
    def save(prefs: UserPreferences) -> UserPreferences:
        with get_file_lock(PREFERENCES_FILE):
            raw = read_json_dict(PREFERENCES_FILE, allow_missing=True)
            prefs_map: Dict[str, dict] = raw.setdefault("preferences", {})
            prefs.updated_at = datetime.now(timezone.utc).isoformat()
            prefs_map[prefs.user_id] = prefs.model_dump()
            write_json_dict(PREFERENCES_FILE, raw)
            return prefs

    @staticmethod
    def delete_for_user(user_id: str) -> bool:
        with get_file_lock(PREFERENCES_FILE):
            raw = read_json_dict(PREFERENCES_FILE, allow_missing=True)
            prefs_map: Dict[str, dict] = raw.get("preferences") or {}
            if user_id in prefs_map:
                del prefs_map[user_id]
                write_json_dict(PREFERENCES_FILE, raw)
                return True
            return False
