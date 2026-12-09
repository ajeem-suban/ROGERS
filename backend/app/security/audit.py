"""Privacy-preserving security event logger.

Never logs secrets, API keys, encryption keys, Google ID tokens, or session cookies.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .json_store import SECURITY_DATA_DIR, ensure_secure_dir, set_restrictive_permissions

logger = logging.getLogger("rogers.security.audit")

AUDIT_LOG_FILE = SECURITY_DATA_DIR / "audit.log.jsonl"
_AUDIT_LOCK = threading.RLock()

_FORBIDDEN_KEY_FRAGMENTS = (
    "key",
    "secret",
    "token",
    "password",
    "credential",
    "cookie",
    "authorization",
    "dek",
)


def _sanitize_metadata(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not meta:
        return {}
    clean: Dict[str, Any] = {}
    for k, v in meta.items():
        k_lower = str(k).lower()
        if any(frag in k_lower for frag in _FORBIDDEN_KEY_FRAGMENTS):
            clean[str(k)] = "[REDACTED]"
        elif isinstance(v, (str, int, float, bool)) or v is None:
            text = str(v) if v is not None else None
            clean[str(k)] = text[:200] if text is not None else None
        else:
            clean[str(k)] = str(type(v).__name__)
    return clean


def log_security_event(
    event_type: str,
    *,
    user_id: Optional[str] = None,
    outcome: str = "success",
    detail: str = "",
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "user_id": user_id,
        "outcome": outcome,
        "detail": detail[:300],
        "metadata": _sanitize_metadata(metadata),
    }
    line = json.dumps(record, ensure_ascii=False)
    with _AUDIT_LOCK:
        ensure_secure_dir(AUDIT_LOG_FILE.parent)
        with open(AUDIT_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
        set_restrictive_permissions(AUDIT_LOG_FILE)


def get_user_audit_events(user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    if not AUDIT_LOG_FILE.exists():
        return []
    events: List[Dict[str, Any]] = []
    with _AUDIT_LOCK:
        try:
            with open(AUDIT_LOG_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                        if item.get("user_id") == user_id:
                            events.append(item)
                    except json.JSONDecodeError:
                        continue
        except OSError:
            return []
    return events[-limit:]


def purge_user_audit_events(user_id: str) -> int:
    """Removes user-identifying audit lines upon account deletion while preserving anonymized count."""
    if not AUDIT_LOG_FILE.exists():
        return 0
    removed = 0
    kept_lines: List[str] = []
    with _AUDIT_LOCK:
        try:
            with open(AUDIT_LOG_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    raw = line.strip()
                    if not raw:
                        continue
                    try:
                        item = json.loads(raw)
                        if item.get("user_id") == user_id:
                            removed += 1
                            continue
                        kept_lines.append(raw)
                    except json.JSONDecodeError:
                        continue
            tmp = AUDIT_LOG_FILE.with_suffix(".jsonl.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                for kl in kept_lines:
                    f.write(kl + "\n")
                f.flush()
                os.fsync(f.fileno())
            tmp.replace(AUDIT_LOG_FILE)
            set_restrictive_permissions(AUDIT_LOG_FILE)
        except OSError:
            return 0
    return removed
