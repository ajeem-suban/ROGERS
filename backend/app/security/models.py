"""Pydantic models for ROGERS user identity, sessions, preferences, vault, and privacy."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

SupportedProvider = Literal[
    "openai",
    "gemini",
    "anthropic",
    "huggingface",
    "groq",
    "openrouter",
    "cloudflare",
    "other",
]


class UserProfile(BaseModel):
    id: str = Field(..., description="Internal immutable UUID for the user")
    google_sub: str = Field(..., description="Immutable Google OpenID Connect subject identifier")
    email: str = Field(..., description="User email address from verified ID token")
    display_name: str = Field(default="", description="User display name")
    picture_url: Optional[str] = Field(default=None, description="Profile picture URL")
    status: Literal["active", "deactivated"] = Field(default="active")
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_login_at: Optional[str] = Field(default=None)


class UserProfilePublic(BaseModel):
    id: str
    email: str
    display_name: str
    picture_url: Optional[str] = None
    status: str
    created_at: str
    last_login_at: Optional[str] = None
    connected_providers: List[str] = Field(default_factory=lambda: ["google"])


class UserPreferences(BaseModel):
    user_id: str
    theme: Literal["dark", "light", "system"] = "dark"
    default_ai_provider: str = "builtin-expert"
    default_model: str = "default"
    ai_team: Optional[Dict[str, Any]] = None
    privacy_notice_acknowledged_at: Optional[str] = None
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class UserPreferencesUpdate(BaseModel):
    theme: Optional[Literal["dark", "light", "system"]] = None
    default_ai_provider: Optional[str] = Field(default=None, max_length=64)
    default_model: Optional[str] = Field(default=None, max_length=128)
    ai_team: Optional[Dict[str, Any]] = None
    acknowledge_privacy_notice: Optional[bool] = None


class UserProfileUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=100)


class SessionRecord(BaseModel):
    token_hash: str
    user_id: str
    csrf_token_hash: str
    created_at: str
    expires_at: str
    revoked_at: Optional[str] = None
    user_agent_hash: Optional[str] = None


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=10, description="Google OIDC ID token")


class AuthConfigStatus(BaseModel):
    google_configured: bool
    google_client_id_configured: bool
    session_ttl_hours: int


class AuthMeResponse(BaseModel):
    authenticated: bool
    google_configured: bool
    user: Optional[UserProfilePublic] = None
    preferences: Optional[UserPreferences] = None
    csrf_token: Optional[str] = None


class CredentialCreateRequest(BaseModel):
    provider: SupportedProvider
    label: str = Field(..., min_length=1, max_length=80)
    api_key: str = Field(..., min_length=1, max_length=512)
    account_id: Optional[str] = Field(default=None, max_length=128)
    provider_fields: Optional[Dict[str, str]] = Field(
        default=None,
        description="Optional provider-specific key-value metadata (e.g. base_url, organization_id). Encrypted at rest.",
    )


class CredentialUpdateRequest(BaseModel):
    label: Optional[str] = Field(default=None, min_length=1, max_length=80)
    api_key: Optional[str] = Field(default=None, max_length=512)
    account_id: Optional[str] = Field(default=None, max_length=128)
    provider_fields: Optional[Dict[str, str]] = Field(default=None)


VerificationDiagnostic = Literal[
    "authentication_successful",
    "model_response_successful",
    "invalid_credentials",
    "quota_exceeded",
    "model_unavailable",
    "network_failure",
    "provider_error",
    "unsupported",
]


class CredentialVerificationRecord(BaseModel):
    tested_at: str
    verification_status: Literal["accepted", "rejected", "unknown"]
    diagnostic_code: VerificationDiagnostic = "provider_error"
    check_type: Literal["auth", "model"] = "auth"
    model_id: Optional[str] = None
    response_time_ms: Optional[int] = None
    message: str


class CredentialMetadata(BaseModel):
    id: str
    provider: SupportedProvider
    label: str
    masked_key: str
    has_account_id: bool = False
    provider_field_keys: List[str] = Field(default_factory=list)
    key_version: int = 1
    created_at: str
    updated_at: str
    last_tested_at: Optional[str] = None
    last_verification_status: Optional[Literal["accepted", "rejected", "unknown"]] = None
    last_diagnostic_code: Optional[VerificationDiagnostic] = None
    last_verification_message: Optional[str] = None
    last_verified_model: Optional[str] = None
    last_response_time_ms: Optional[int] = None
    verification_history: List[CredentialVerificationRecord] = Field(default_factory=list)


class CredentialTestRequest(BaseModel):
    verify_model: bool = False
    model: Optional[str] = Field(default=None, max_length=160)


class CredentialTestResponse(BaseModel):
    credential_id: str
    provider: str
    verification_status: Literal["accepted", "rejected", "unknown"]
    diagnostic_code: VerificationDiagnostic = "provider_error"
    check_type: Literal["auth", "model"] = "auth"
    model_id: Optional[str] = None
    response_time_ms: Optional[int] = None
    valid_format: bool
    message: str
    tested_at: str


class PrivacyDataSummary(BaseModel):
    user_id: str
    stored_categories: List[str]
    active_sessions_count: int
    encrypted_credentials_count: int
    owned_projects_count: int
    audit_events_count: int
    backup_retention_policy: str
    legal_notice: str


class AccountDeleteRequest(BaseModel):
    confirm: Literal["DELETE"]
    delete_owned_projects: bool = True
