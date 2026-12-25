"""Unified Provider Rate Limit Registry, Header Parser & Intelligent Error Classifier.

Design rules:
- Never invent or hardcode fake account quotas (e.g., never assume Groq is always 8,000 TPM).
- All limit fields support None (unknown -> displayed as "Not reported by provider").
- Records provenance (`limit_source` / `confidence_level`):
  'verified' (response headers / key metadata), 'documented', 'user_configured', 'estimated', 'unknown'.
- Coordinates state atomically via JSON store + file lock (safe across threads/restarts).
- Never logs or stores API keys, authorization headers, or raw secrets.
"""

from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from ..security.json_store import (
    SECURITY_DATA_DIR,
    get_file_lock,
    read_json_dict,
    write_json_dict,
)

RATE_LIMIT_STATE_FILE: Path = SECURITY_DATA_DIR / "provider_limits.json"

ConfidenceLevel = Literal["verified", "documented", "user_configured", "estimated", "unknown"]
ErrorCategory = Literal[
    "payload_too_large",
    "rate_limited",
    "bad_request",
    "auth_failed",
    "forbidden",
    "payment_required",
    "not_found",
    "server_error",
    "timeout",
    "network_error",
    "unknown",
]


class ProviderModelLimitRecord(BaseModel):
    provider_id: str
    model_id: str
    user_id: Optional[str] = None
    context_window: Optional[int] = None
    max_output_tokens: Optional[int] = None
    requests_per_minute: Optional[int] = None
    requests_per_day: Optional[int] = None
    tokens_per_minute: Optional[int] = None
    tokens_per_day: Optional[int] = None
    input_tokens_per_minute: Optional[int] = None
    output_tokens_per_minute: Optional[int] = None
    current_remaining_tokens: Optional[int] = None
    current_remaining_requests: Optional[int] = None
    cooldown_until: Optional[str] = None
    last_successful_request: Optional[str] = None
    last_error: Optional[str] = None
    last_error_category: Optional[ErrorCategory] = None
    limit_source: str = "unknown"
    confidence_level: ConfidenceLevel = "unknown"
    last_updated: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    in_flight_requests: int = 0


@dataclass(frozen=True)
class ClassifiedProviderError:
    category: ErrorCategory
    http_status: Optional[int]
    retryable: bool
    should_reduce_context: bool
    should_switch_provider: bool
    retry_after_seconds: Optional[float]
    sanitized_message: str
    user_explanation: str


def _parse_optional_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        s = str(value).strip()
        if not s:
            return None
        return int(float(s))
    except (ValueError, TypeError):
        return None


def parse_duration_seconds(value: Any) -> Optional[float]:
    """Parses Retry-After or duration strings like '33.46s', '1m20s', '500ms', or '12'."""
    if value is None:
        return None
    s = str(value).strip().lower()
    if not s:
        return None
    try:
        return max(0.0, float(s))
    except ValueError:
        pass
    total = 0.0
    matched = False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h)", s):
        matched = True
        v = float(num)
        if unit == "ms":
            total += v / 1000.0
        elif unit == "s":
            total += v
        elif unit == "m":
            total += v * 60.0
        elif unit == "h":
            total += v * 3600.0
    return total if matched else None


def sanitize_provider_message(text: str, secrets: Optional[List[str]] = None) -> str:
    cleaned = str(text or "").strip()
    for sec in secrets or []:
        if sec and len(sec) >= 4:
            cleaned = cleaned.replace(sec, "[REDACTED]")
    cleaned = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._\-+/=]+", r"\1[REDACTED]", cleaned)
    cleaned = re.sub(r"(?i)(x-(?:goog-)?api-key\s*[:=]\s*)[A-Za-z0-9._\-+/=]+", r"\1[REDACTED]", cleaned)
    cleaned = re.sub(r"(sk-[A-Za-z0-9_\-]{8,}|gsk_[A-Za-z0-9_\-]{8,}|AIza[A-Za-z0-9_\-]{8,}|hf_[A-Za-z0-9_\-]{8,})", "[REDACTED]", cleaned)
    return cleaned[:480]


def classify_provider_error(
    *,
    provider_id: str,
    status_code: Optional[int],
    body_text: str = "",
    headers: Optional[Dict[str, str]] = None,
    secrets: Optional[List[str]] = None,
) -> ClassifiedProviderError:
    """Classifies upstream provider errors using status code, headers, and sanitized body."""
    hdrs = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    safe_body = sanitize_provider_message(body_text, secrets=secrets)
    lower = safe_body.lower()
    retry_after = parse_duration_seconds(
        hdrs.get("retry-after") or hdrs.get("x-ratelimit-reset-tokens") or hdrs.get("x-ratelimit-reset-requests")
    )

    if status_code == 413 or "request too large" in lower or "payload too large" in lower:
        is_tpm = "tokens per minute" in lower or "tpm" in lower
        return ClassifiedProviderError(
            category="payload_too_large",
            http_status=413,
            retryable=False,
            should_reduce_context=True,
            should_switch_provider=True,
            retry_after_seconds=retry_after,
            sanitized_message=safe_body,
            user_explanation=(
                f"{provider_id} rejected the request as too large for its {'TPM' if is_tpm else 'payload'} limit. "
                "Context reduction or task splitting is required before retrying."
            ),
        )

    if status_code == 402 or "insufficient_credits" in lower or "payment required" in lower:
        return ClassifiedProviderError(
            category="payment_required",
            http_status=402,
            retryable=False,
            should_reduce_context=False,
            should_switch_provider=True,
            retry_after_seconds=None,
            sanitized_message=safe_body,
            user_explanation=f"{provider_id} reported insufficient credits or payment required (HTTP 402).",
        )

    if status_code == 401 or "invalid_api_key" in lower or "api_key_invalid" in lower:
        return ClassifiedProviderError(
            category="auth_failed",
            http_status=401,
            retryable=False,
            should_reduce_context=False,
            should_switch_provider=False,
            retry_after_seconds=None,
            sanitized_message=safe_body,
            user_explanation=f"{provider_id} authentication failed (HTTP 401). Check your saved vault credential.",
        )

    if status_code == 403:
        return ClassifiedProviderError(
            category="forbidden",
            http_status=403,
            retryable=False,
            should_reduce_context=False,
            should_switch_provider=True,
            retry_after_seconds=None,
            sanitized_message=safe_body,
            user_explanation=f"{provider_id} denied access due to budget, permission, or account restrictions (HTTP 403).",
        )

    if status_code == 404 or "model_not_found" in lower or "no longer available" in lower:
        return ClassifiedProviderError(
            category="not_found",
            http_status=404,
            retryable=False,
            should_reduce_context=False,
            should_switch_provider=True,
            retry_after_seconds=None,
            sanitized_message=safe_body,
            user_explanation=f"{provider_id} model or endpoint is unavailable (HTTP 404).",
        )

    if status_code == 429 or "rate limit" in lower or "quota" in lower:
        if retry_after is None:
            m = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s|m|h)", lower)
            if m:
                retry_after = parse_duration_seconds(f"{m.group(1)}{m.group(2)}")
        is_daily_quota = "per day" in lower or "rpd" in lower or "tpd" in lower or "insufficient_quota" in lower
        return ClassifiedProviderError(
            category="rate_limited",
            http_status=429,
            retryable=not is_daily_quota,
            should_reduce_context=("tpm" in lower or "tokens per minute" in lower),
            should_switch_provider=True,
            retry_after_seconds=retry_after,
            sanitized_message=safe_body,
            user_explanation=(
                f"{provider_id} {'daily quota exhausted' if is_daily_quota else 'rate limit reached'} (HTTP 429)."
                + (f" Retry after ~{round(retry_after, 1)}s." if retry_after is not None else "")
            ),
        )

    if status_code == 400:
        return ClassifiedProviderError(
            category="bad_request",
            http_status=400,
            retryable=False,
            should_reduce_context=False,
            should_switch_provider=False,
            retry_after_seconds=None,
            sanitized_message=safe_body,
            user_explanation=f"{provider_id} rejected the request parameters (HTTP 400).",
        )

    if status_code is not None and 500 <= status_code < 600:
        return ClassifiedProviderError(
            category="server_error",
            http_status=status_code,
            retryable=True,
            should_reduce_context=False,
            should_switch_provider=True,
            retry_after_seconds=retry_after,
            sanitized_message=safe_body,
            user_explanation=f"{provider_id} experienced a temporary server error (HTTP {status_code}).",
        )

    if "timeout" in lower or "timed out" in lower:
        return ClassifiedProviderError(
            category="timeout",
            http_status=status_code,
            retryable=True,
            should_reduce_context=False,
            should_switch_provider=True,
            retry_after_seconds=None,
            sanitized_message=safe_body,
            user_explanation=f"Request to {provider_id} timed out.",
        )

    if any(tok in lower for tok in ("connecterror", "connection", "network", "dns")):
        return ClassifiedProviderError(
            category="network_error",
            http_status=status_code,
            retryable=True,
            should_reduce_context=False,
            should_switch_provider=True,
            retry_after_seconds=None,
            sanitized_message=safe_body,
            user_explanation=f"Network error contacting {provider_id}.",
        )

    return ClassifiedProviderError(
        category="unknown",
        http_status=status_code,
        retryable=False,
        should_reduce_context=False,
        should_switch_provider=False,
        retry_after_seconds=retry_after,
        sanitized_message=safe_body,
        user_explanation=f"{provider_id} returned an unexpected error.",
    )


def compute_backoff_seconds(
    attempt: int,
    *,
    retry_after: Optional[float] = None,
    base: float = 1.0,
    cap: float = 60.0,
) -> float:
    """Computes bounded exponential backoff with jitter, respecting Retry-After."""
    if retry_after is not None and retry_after > 0:
        return min(cap, max(0.25, retry_after + random.uniform(0.05, 0.35)))
    exp = min(cap, base * (2 ** max(0, attempt)))
    jitter = random.uniform(0.0, min(1.0, exp * 0.25))
    return min(cap, exp + jitter)


def _key(provider_id: str, model_id: str, user_id: Optional[str] = None) -> str:
    scope = (user_id or "global").strip()
    return f"{scope}::{provider_id.strip().lower()}::{model_id.strip().lower()}"


class ProviderRateLimitManager:
    """Coordinated, file-backed, tenant-isolated provider/model limit & cooldown manager."""

    @classmethod
    def _load_all(cls) -> Dict[str, dict]:
        raw = read_json_dict(RATE_LIMIT_STATE_FILE, allow_missing=True)
        return raw.get("models") if isinstance(raw.get("models"), dict) else {}

    @classmethod
    def _save_all(cls, models: Dict[str, dict]) -> None:
        write_json_dict(
            RATE_LIMIT_STATE_FILE,
            {"updated_at": datetime.now(timezone.utc).isoformat(), "models": models},
            create_backup=False,
        )

    @classmethod
    def get_record(
        cls,
        provider_id: str,
        model_id: str,
        *,
        user_id: Optional[str] = None,
    ) -> ProviderModelLimitRecord:
        k = _key(provider_id, model_id, user_id=user_id)
        raw = cls._load_all().get(k)
        if raw:
            try:
                return ProviderModelLimitRecord.model_validate(raw)
            except Exception:
                pass
        return ProviderModelLimitRecord(provider_id=provider_id, model_id=model_id, user_id=user_id)

    @classmethod
    def list_records(cls, *, user_id: Optional[str] = None) -> List[ProviderModelLimitRecord]:
        out: List[ProviderModelLimitRecord] = []
        for entry in cls._load_all().values():
            try:
                rec = ProviderModelLimitRecord.model_validate(entry)
                if user_id is not None and rec.user_id != user_id:
                    continue
                if user_id is None and rec.user_id is not None:
                    continue
                out.append(rec)
            except Exception:
                continue
        return sorted(out, key=lambda r: (r.provider_id, r.model_id))

    @classmethod
    def is_in_cooldown(
        cls,
        provider_id: str,
        model_id: str,
        *,
        user_id: Optional[str] = None,
    ) -> Tuple[bool, Optional[float]]:
        rec = cls.get_record(provider_id, model_id, user_id=user_id)
        if not rec.cooldown_until:
            return False, None
        try:
            until = datetime.fromisoformat(rec.cooldown_until)
        except ValueError:
            return False, None
        now = datetime.now(timezone.utc)
        if until > now:
            return True, round((until - now).total_seconds(), 2)
        return False, None

    @classmethod
    def update_from_headers(
        cls,
        provider_id: str,
        model_id: str,
        headers: Dict[str, str],
        *,
        user_id: Optional[str] = None,
        mark_success: bool = False,
    ) -> ProviderModelLimitRecord:
        hdrs = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
        k = _key(provider_id, model_id, user_id=user_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        with get_file_lock(RATE_LIMIT_STATE_FILE):
            models = cls._load_all()
            existing = models.get(k)
            rec = (
                ProviderModelLimitRecord.model_validate(existing)
                if existing
                else ProviderModelLimitRecord(provider_id=provider_id, model_id=model_id, user_id=user_id)
            )
            found_any = False

            lim_req = _parse_optional_int(hdrs.get("x-ratelimit-limit-requests"))
            rem_req = _parse_optional_int(hdrs.get("x-ratelimit-remaining-requests"))
            lim_tok = _parse_optional_int(hdrs.get("x-ratelimit-limit-tokens"))
            rem_tok = _parse_optional_int(hdrs.get("x-ratelimit-remaining-tokens"))

            if lim_req is not None:
                rec.requests_per_minute = lim_req
                found_any = True
            if rem_req is not None:
                rec.current_remaining_requests = rem_req
                found_any = True
            if lim_tok is not None:
                rec.tokens_per_minute = lim_tok
                found_any = True
            if rem_tok is not None:
                rec.current_remaining_tokens = rem_tok
                found_any = True

            if found_any:
                rec.limit_source = "response_headers"
                rec.confidence_level = "verified"

            if mark_success:
                rec.last_successful_request = now_iso
                rec.cooldown_until = None
                rec.last_error = None
                rec.last_error_category = None

            rec.last_updated = now_iso
            models[k] = rec.model_dump()
            cls._save_all(models)
            return rec

    @classmethod
    def record_error(
        cls,
        provider_id: str,
        model_id: str,
        classified: ClassifiedProviderError,
        *,
        user_id: Optional[str] = None,
        default_cooldown_seconds: float = 15.0,
    ) -> ProviderModelLimitRecord:
        k = _key(provider_id, model_id, user_id=user_id)
        now = datetime.now(timezone.utc)
        with get_file_lock(RATE_LIMIT_STATE_FILE):
            models = cls._load_all()
            existing = models.get(k)
            rec = (
                ProviderModelLimitRecord.model_validate(existing)
                if existing
                else ProviderModelLimitRecord(provider_id=provider_id, model_id=model_id, user_id=user_id)
            )
            rec.last_error = classified.user_explanation[:300]
            rec.last_error_category = classified.category
            if classified.category in ("rate_limited", "server_error", "payment_required"):
                wait_s = classified.retry_after_seconds if classified.retry_after_seconds is not None else default_cooldown_seconds
                wait_s = min(600.0, max(1.0, wait_s))
                rec.cooldown_until = (now + timedelta(seconds=wait_s)).isoformat()
            rec.last_updated = now.isoformat()
            models[k] = rec.model_dump()
            cls._save_all(models)
            return rec

    @classmethod
    def set_user_configured_limits(
        cls,
        provider_id: str,
        model_id: str,
        *,
        context_window: Optional[int] = None,
        max_output_tokens: Optional[int] = None,
        tokens_per_minute: Optional[int] = None,
        requests_per_minute: Optional[int] = None,
    ) -> ProviderModelLimitRecord:
        k = _key(provider_id, model_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        with get_file_lock(RATE_LIMIT_STATE_FILE):
            models = cls._load_all()
            existing = models.get(k)
            rec = (
                ProviderModelLimitRecord.model_validate(existing)
                if existing
                else ProviderModelLimitRecord(provider_id=provider_id, model_id=model_id)
            )
            if context_window is not None:
                rec.context_window = context_window
            if max_output_tokens is not None:
                rec.max_output_tokens = max_output_tokens
            if tokens_per_minute is not None:
                rec.tokens_per_minute = tokens_per_minute
            if requests_per_minute is not None:
                rec.requests_per_minute = requests_per_minute
            rec.limit_source = "user_configured"
            rec.confidence_level = "user_configured"
            rec.last_updated = now_iso
            models[k] = rec.model_dump()
            cls._save_all(models)
            return rec

    @classmethod
    def format_display(cls, rec: ProviderModelLimitRecord) -> Dict[str, Any]:
        """Formats limit metadata for UI display, never fabricating unavailable quotas."""
        def _val(v: Optional[int]) -> str:
            return str(v) if v is not None else "Not reported by provider"

        in_cd, cd_secs = cls.is_in_cooldown(rec.provider_id, rec.model_id)
        return {
            "provider_id": rec.provider_id,
            "model_id": rec.model_id,
            "context_window": _val(rec.context_window),
            "max_output_tokens": _val(rec.max_output_tokens),
            "requests_per_minute": _val(rec.requests_per_minute),
            "remaining_requests": _val(rec.current_remaining_requests),
            "tokens_per_minute": _val(rec.tokens_per_minute),
            "remaining_tokens": _val(rec.current_remaining_tokens),
            "requests_per_day": _val(rec.requests_per_day),
            "cooldown_active": in_cd,
            "cooldown_seconds_remaining": cd_secs,
            "last_successful_request": rec.last_successful_request,
            "last_error": rec.last_error,
            "last_error_category": rec.last_error_category,
            "limit_source": rec.limit_source,
            "confidence_level": rec.confidence_level,
        }
