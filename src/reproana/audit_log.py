"""Tamper-evident hash-chained execution audit log."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .models import AuditLogEntry

GENESIS_HASH = "0" * 64


def _compute_entry_hash(
    timestamp_iso: str,
    event_type: str,
    details: Dict[str, Any],
    previous_hash: str,
) -> str:
    payload = json.dumps(
        {
            "timestamp": timestamp_iso,
            "event_type": event_type,
            "details": details,
            "previous_hash": previous_hash,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ExecutionAuditLog:
    """Append-only, SHA-256 hash-chained audit log for workflow events."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._last_hash: str = self._load_last_hash()
        self.reparameterized: bool = False

    def _load_last_hash(self) -> str:
        if not self.log_path.exists():
            return GENESIS_HASH
        lines = [ln for ln in self.log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return GENESIS_HASH
        try:
            last = json.loads(lines[-1])
            return str(last.get("entry_hash", GENESIS_HASH))
        except json.JSONDecodeError:
            return GENESIS_HASH

    def log_event(self, event_type: str, details: Dict[str, Any]) -> AuditLogEntry:
        """Append an event to the audit log with timestamp and SHA-256 hash chain."""
        now = datetime.now(timezone.utc)
        timestamp_iso = now.isoformat()
        # Normalize details through JSON round-trip so hash matches what is read back
        normalized_details = json.loads(json.dumps(details, default=str))
        entry_hash = _compute_entry_hash(
            timestamp_iso=timestamp_iso,
            event_type=event_type,
            details=normalized_details,
            previous_hash=self._last_hash,
        )
        entry = AuditLogEntry(
            timestamp=now,
            event_type=event_type,
            details=normalized_details,
            previous_hash=self._last_hash,
            entry_hash=entry_hash,
        )
        record = {
            "timestamp": timestamp_iso,
            "event_type": event_type,
            "details": normalized_details,
            "previous_hash": self._last_hash,
            "entry_hash": entry_hash,
        }
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
        self._last_hash = entry_hash
        return entry

    def log_parameter_change(
        self,
        parameter_name: str,
        old_value: Any,
        new_value: Any,
        outcome: str,
        after_initial_execution: bool = False,
    ) -> AuditLogEntry:
        """Record a parameter modification and flag re-parameterization if applicable."""
        if after_initial_execution:
            self.reparameterized = True
        return self.log_event(
            "parameter_change",
            {
                "parameter_name": parameter_name,
                "old_value": old_value,
                "new_value": new_value,
                "outcome": outcome,
                "reparameterized": after_initial_execution,
            },
        )

    def read_entries(self) -> List[Dict[str, Any]]:
        """Read all raw entries from the log file."""
        if not self.log_path.exists():
            return []
        lines = [ln for ln in self.log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        return [json.loads(ln) for ln in lines]

    def verify_integrity(self) -> bool:
        """Verify the SHA-256 hash chain from the first entry to the last."""
        if not self.log_path.exists():
            return False
        lines = [ln for ln in self.log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        expected_prev = GENESIS_HASH
        for line in lines:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                return False
            if record.get("previous_hash") != expected_prev:
                return False
            recomputed = _compute_entry_hash(
                timestamp_iso=record["timestamp"],
                event_type=record["event_type"],
                details=record["details"],
                previous_hash=record["previous_hash"],
            )
            if record.get("entry_hash") != recomputed:
                return False
            expected_prev = recomputed
        return True
