"""Thread-safe, atomic JSON persistence utilities with backup recovery and corruption detection."""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger("rogers.security.json_store")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SECURITY_DATA_DIR = REPO_ROOT / "data" / "security"

_STORE_LOCKS: Dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def get_file_lock(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with _LOCKS_GUARD:
        if key not in _STORE_LOCKS:
            _STORE_LOCKS[key] = threading.RLock()
        return _STORE_LOCKS[key]


def ensure_secure_dir(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    try:
        # 0o700 is intentional owner-only (rwx------) permission for security store directories.
        os.chmod(directory, 0o700)  # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions
    except OSError:
        pass


def set_restrictive_permissions(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


class JsonStoreCorruptedError(RuntimeError):
    """Raised when both primary and backup JSON files are corrupted."""


def read_json_dict(path: Path, *, allow_missing: bool = True) -> Dict[str, Any]:
    lock = get_file_lock(path)
    with lock:
        if not path.exists():
            if allow_missing:
                return {}
            raise FileNotFoundError(f"Store file not found: {path.name}")

        try:
            raw_text = path.read_text(encoding="utf-8")
            data = json.loads(raw_text) if raw_text.strip() else {}
            if not isinstance(data, dict):
                raise ValueError("Root JSON value must be an object.")
            return data
        except (json.JSONDecodeError, ValueError, OSError) as exc:
            bak_path = path.with_suffix(path.suffix + ".bak")
            if bak_path.exists():
                try:
                    bak_text = bak_path.read_text(encoding="utf-8")
                    bak_data = json.loads(bak_text) if bak_text.strip() else {}
                    if isinstance(bak_data, dict):
                        logger.warning(
                            "Primary store %s corrupted (%s); recovered from backup.",
                            path.name,
                            type(exc).__name__,
                        )
                        return bak_data
                except Exception as bak_exc:
                    logger.warning(
                        "Backup recovery for %s also failed (%s).",
                        path.name,
                        type(bak_exc).__name__,
                    )
            raise JsonStoreCorruptedError(
                f"Security store '{path.name}' is corrupted and could not be recovered."
            ) from exc


def write_json_dict(path: Path, data: Dict[str, Any], *, create_backup: bool = True) -> None:
    lock = get_file_lock(path)
    with lock:
        ensure_secure_dir(path.parent)
        if create_backup and path.exists():
            bak_path = path.with_suffix(path.suffix + ".bak")
            try:
                shutil.copy2(path, bak_path)
                set_restrictive_permissions(bak_path)
            except OSError:
                pass

        tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            payload = json.dumps(data, indent=2, ensure_ascii=False)
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            set_restrictive_permissions(tmp_path)

            for attempt in range(5):
                try:
                    tmp_path.replace(path)
                    set_restrictive_permissions(path)
                    return
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.05 * (attempt + 1))
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
