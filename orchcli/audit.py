"""Audit logging.

Every tool execution, approval, and command can be recorded as a JSON line in
``~/.orchcli/audit.log``. This provides an append-only trail of what the agent
did, satisfying the auditability requirement.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from orchcli.config.settings import config_dir


def audit_path() -> Path:
    return config_dir() / "audit.log"


class AuditLog:
    """Append-only JSONL audit trail."""

    def __init__(self, path: Optional[Path] = None, *, enabled: bool = True) -> None:
        self.path = path or audit_path()
        self.enabled = enabled

    def record(self, action: str, **details: Any) -> None:
        if not self.enabled:
            return
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "epoch": time.time(),
            "action": action,
            **_sanitize(details),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
        except OSError:
            # Auditing must never break the main flow.
            pass

    def read(self, limit: Optional[int] = None) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        if limit is not None:
            lines = lines[-limit:]
        out: list[dict[str, Any]] = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()


def _sanitize(details: dict[str, Any], max_len: int = 500) -> dict[str, Any]:
    """Truncate large values so the audit log stays compact."""
    clean: dict[str, Any] = {}
    for key, value in details.items():
        if isinstance(value, str) and len(value) > max_len:
            clean[key] = value[:max_len] + "...[truncated]"
        elif isinstance(value, dict):
            clean[key] = {
                k: (v[:max_len] + "...[truncated]" if isinstance(v, str) and len(v) > max_len else v)
                for k, v in value.items()
            }
        else:
            clean[key] = value
    return clean
