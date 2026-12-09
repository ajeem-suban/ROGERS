"""Google OpenID Connect authentication and session management routes."""

from __future__ import annotations

import os
from typing import Any, Dict, Tuple

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from google.auth import transport as google_transport
from google.oauth2 import id_token as google_id_token

from ..security.audit import log_security_event
from ..security.dependencies import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    get_current_session_and_user,
    verify_csrf,
)
from ..security.models import (
    AuthConfigStatus,
    AuthMeResponse,
    GoogleAuthRequest,
    SessionRecord,
    UserProfile,
)
from ..security.rate_limit import enforce_auth_rate_limit
from ..security.stores import (
    DEFAULT_SESSION_TTL_HOURS,
    PreferencesStore,
    SessionStore,
    UserStore,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

_VALID_GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


def _get_google_client_id() -> str:
    return (
        os.getenv("ROGERS_GOOGLE_CLIENT_ID", "").strip()
        or os.getenv("VITE_GOOGLE_CLIENT_ID", "").strip()
    )


def _is_secure_cookie(request: Request) -> bool:
    if os.getenv("ROGERS_COOKIE_SECURE", "").lower() in ("true", "1", "yes"):
        return True
    return request.url.scheme == "https"


class _HttpxResponse(google_transport.Response):
    def __init__(self, resp: httpx.Response) -> None:
        self._resp = resp

    @property
    def status(self) -> int:
        return self._resp.status_code

    @property
    def headers(self) -> Dict[str, str]:
        return dict(self._resp.headers)

    @property
    def data(self) -> bytes:
        return self._resp.content


class _HttpxTransportRequest(google_transport.Request):
    def __call__(
        self,
        url: str,
        method: str = "GET",
        body: Any = None,
        headers: Any = None,
        timeout: Any = None,
        **kwargs: Any,
    ) -> google_transport.Response:
        with httpx.Client(timeout=timeout or 10.0) as client:
            resp = client.request(method=method, url=url, content=body, headers=headers)
            return _HttpxResponse(resp)


def verify_google_id_token(credential: str, client_id: str) -> Dict[str, Any]:
    """Verifies Google ID token signature, issuer, audience, and expiration."""
    req = _HttpxTransportRequest()
    claims = google_id_token.verify_oauth2_token(credential, req, client_id)
    issuer = claims.get("iss")
    if issuer not in _VALID_GOOGLE_ISSUERS:
        raise ValueError("Invalid token issuer.")
    if not claims.get("sub"):
        raise ValueError("Token missing immutable subject identifier.")
    if not claims.get("email"):
        raise ValueError("Token missing email claim.")
    if claims.get("email_verified") is False:
        raise ValueError("Google account email is not verified.")
    return claims


@router.get("/config", response_model=AuthConfigStatus)
async def get_auth_config() -> AuthConfigStatus:
    client_id = _get_google_client_id()
    return AuthConfigStatus(
        google_configured=bool(client_id),
        google_client_id_configured=bool(client_id),
        session_ttl_hours=DEFAULT_SESSION_TTL_HOURS,
    )


@router.post("/google", response_model=AuthMeResponse)
async def google_sign_in(
    payload: GoogleAuthRequest,
    request: Request,
    response: Response,
    _: None = Depends(enforce_auth_rate_limit),
) -> AuthMeResponse:
    client_id = _get_google_client_id()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured on the server (missing ROGERS_GOOGLE_CLIENT_ID).",
        )

    try:
        claims = verify_google_id_token(payload.credential, client_id)
    except Exception as exc:
        log_security_event(
            "auth_google_failed",
            outcome="failed",
            detail=f"Google ID token verification failed: {type(exc).__name__}",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google ID token.",
        ) from exc

    try:
        user = UserStore.upsert_google_user(
            google_sub=str(claims["sub"]),
            email=str(claims["email"]),
            display_name=str(claims.get("name") or ""),
            picture_url=claims.get("picture"),
        )
    except PermissionError as exc:
        log_security_event(
            "auth_google_blocked",
            outcome="blocked",
            detail="Sign-in attempted on deactivated account.",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        ) from exc

    raw_session, raw_csrf, _ = SessionStore.create_session(
        user.id,
        user_agent=request.headers.get("user-agent"),
    )
    prefs = PreferencesStore.get_for_user(user.id)

    secure_flag = _is_secure_cookie(request)
    max_age = DEFAULT_SESSION_TTL_HOURS * 3600
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session,
        httponly=True,
        secure=secure_flag,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=raw_csrf,
        httponly=False,
        secure=secure_flag,
        samesite="lax",
        max_age=max_age,
        path="/",
    )

    log_security_event(
        "auth_google_success",
        user_id=user.id,
        outcome="success",
        detail="User signed in via Google OpenID Connect.",
    )

    return AuthMeResponse(
        authenticated=True,
        google_configured=True,
        user=UserStore.to_public(user),
        preferences=prefs,
        csrf_token=raw_csrf,
    )


@router.get("/me", response_model=AuthMeResponse)
async def get_auth_me(request: Request) -> AuthMeResponse:
    client_id = _get_google_client_id()
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        return AuthMeResponse(authenticated=False, google_configured=bool(client_id))

    session = SessionStore.validate_session(raw_token)
    if not session:
        return AuthMeResponse(authenticated=False, google_configured=bool(client_id))

    user = UserStore.get_by_id(session.user_id)
    if not user or user.status != "active":
        return AuthMeResponse(authenticated=False, google_configured=bool(client_id))

    prefs = PreferencesStore.get_for_user(user.id)
    return AuthMeResponse(
        authenticated=True,
        google_configured=bool(client_id),
        user=UserStore.to_public(user),
        preferences=prefs,
        csrf_token=request.cookies.get(CSRF_COOKIE_NAME),
    )


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    auth: Tuple[SessionRecord, UserProfile] = Depends(get_current_session_and_user),
    _: UserProfile = Depends(verify_csrf),
):
    _, user = auth
    raw_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    SessionStore.revoke_session(raw_token)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    log_security_event("auth_logout", user_id=user.id, outcome="success")
    return {"status": "logged_out"}


@router.post("/sessions/revoke-all")
async def revoke_all_sessions(
    response: Response,
    user: UserProfile = Depends(verify_csrf),
):
    revoked = SessionStore.revoke_all_for_user(user.id)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"status": "revoked", "revoked_count": revoked}
