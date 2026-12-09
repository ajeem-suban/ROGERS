"""Central FastAPI authentication, session, and CSRF authorization dependencies."""

from __future__ import annotations

import hmac
import os
from typing import Optional, Tuple

from fastapi import Depends, HTTPException, Request, status

from .audit import log_security_event
from .models import SessionRecord, UserProfile
from .stores import SessionStore, UserStore, sha256_hex

SESSION_COOKIE_NAME = "rogers_session"
CSRF_COOKIE_NAME = "rogers_csrf"
CSRF_HEADER_NAME = "x-csrf-token"


def _is_auth_required_for_projects() -> bool:
    return os.getenv("ROGERS_REQUIRE_AUTH", "false").lower() in ("true", "1", "yes")


def get_current_session_and_user(
    request: Request,
) -> Tuple[SessionRecord, UserProfile]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    session = SessionStore.validate_session(raw_token)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid, expired, or revoked.",
        )

    user = UserStore.get_by_id(session.user_id)
    if not user or user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable.",
        )

    return session, user


def get_current_user(
    auth: Tuple[SessionRecord, UserProfile] = Depends(get_current_session_and_user),
) -> UserProfile:
    return auth[1]


def verify_csrf(
    request: Request,
    auth: Tuple[SessionRecord, UserProfile] = Depends(get_current_session_and_user),
) -> UserProfile:
    session, user = auth
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        header_csrf = request.headers.get(CSRF_HEADER_NAME, "")
        if not header_csrf or not hmac.compare_digest(
            sha256_hex(header_csrf), session.csrf_token_hash
        ):
            log_security_event(
                "csrf_validation_failed",
                user_id=user.id,
                outcome="blocked",
                detail=f"CSRF mismatch on {request.method} {request.url.path}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF token missing or invalid.",
            )
    return user


def get_optional_user(request: Request) -> Optional[UserProfile]:
    """Returns authenticated user if session cookie is valid, or None when unauthenticated.

    If ROGERS_REQUIRE_AUTH=true, unauthenticated requests are rejected with 401.
    """
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        if _is_auth_required_for_projects():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        return None

    session = SessionStore.validate_session(raw_token)
    if not session:
        if _is_auth_required_for_projects():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session is invalid, expired, or revoked.",
            )
        return None

    user = UserStore.get_by_id(session.user_id)
    if not user or user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable.",
        )
    return user


def verify_optional_csrf(
    request: Request,
    user: Optional[UserProfile] = Depends(get_optional_user),
) -> Optional[UserProfile]:
    """Enforces CSRF whenever a request carries a valid authenticated session."""
    if user is not None and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        raw_token = request.cookies.get(SESSION_COOKIE_NAME, "")
        session = SessionStore.validate_session(raw_token)
        if not session:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session.")
        header_csrf = request.headers.get(CSRF_HEADER_NAME, "")
        if not header_csrf or not hmac.compare_digest(
            sha256_hex(header_csrf), session.csrf_token_hash
        ):
            log_security_event(
                "csrf_validation_failed",
                user_id=user.id,
                outcome="blocked",
                detail=f"CSRF mismatch on {request.method} {request.url.path}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF token missing or invalid.",
            )
    return user
