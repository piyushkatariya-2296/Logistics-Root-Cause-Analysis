"""Phase-based file access control layer for ground truth isolation."""

from __future__ import annotations

import builtins
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, IO, Iterator, List, Optional, Union

from .exceptions import FileAccessError
from .models import NotebookConfig

_BUILTIN_OPEN = builtins.open


class AccessControlLayer:
    """Mediates file system access based on current execution phase and cell tags."""

    def __init__(self, config: NotebookConfig, audit_log: Optional[Any] = None) -> None:
        self.config = config
        self.audit_log = audit_log
        self.current_phase: Optional[str] = None
        self.current_cell_id: str = "unknown"
        self.current_cell_tag: Optional[str] = None
        self.access_log: List[Dict[str, Any]] = []

    def set_current_phase(
        self,
        phase_name: str,
        cell_tag: Optional[str] = None,
        cell_id: Optional[str] = None,
    ) -> None:
        """Set the current execution phase (and optionally cell tag/id)."""
        self.current_phase = phase_name
        if cell_tag is not None:
            self.current_cell_tag = cell_tag
        if cell_id is not None:
            self.current_cell_id = cell_id

    def set_current_cell(self, cell_id: str, cell_tag: Optional[str] = None) -> None:
        """Update the current requesting cell identifier and tag."""
        self.current_cell_id = cell_id
        self.current_cell_tag = cell_tag

    def check_access(self, path: Union[str, Path]) -> bool:
        """Return True if access to path is allowed in the current phase and cell."""
        path_str = str(path).lower()
        if "ground_truth" in path_str:
            if self.current_phase is None or self.current_phase.lower() != "validation":
                return False
            if self.current_cell_tag is not None and self.current_cell_tag.lower() != "validation":
                return False
            return True
        return True

    def log_access_attempt(
        self, path: Union[str, Path], allowed: bool, cell_id: Optional[str] = None
    ) -> None:
        """Record a file access attempt to the access log and optional audit log."""
        resolved_cell_id = cell_id if cell_id is not None else self.current_cell_id
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "path": str(path),
            "cell_id": resolved_cell_id,
            "phase": self.current_phase,
            "cell_tag": self.current_cell_tag,
            "allowed": allowed,
        }
        self.access_log.append(entry)
        if self.audit_log is not None:
            self.audit_log.log_event("file_access", entry)

    def open(self, path: Union[str, Path], mode: str = "r", **kwargs: Any) -> IO[Any]:
        """Open a file with phase-based access control enforcement."""
        allowed = self.check_access(path)
        self.log_access_attempt(path, allowed=allowed, cell_id=self.current_cell_id)
        if not allowed:
            raise FileAccessError(
                f"Ground truth access denied outside validation phase. "
                f"Attempted path: {path}, Current phase: {self.current_phase}."
            )
        return _BUILTIN_OPEN(path, mode, **kwargs)

    @contextmanager
    def enforce(self) -> Iterator[AccessControlLayer]:
        """Temporarily intercept builtins.open with this AccessControlLayer."""
        previous_open = builtins.open

        def guarded_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> IO[Any]:
            if isinstance(file, (str, Path)):
                allowed = self.check_access(file)
                self.log_access_attempt(file, allowed=allowed, cell_id=self.current_cell_id)
                if not allowed:
                    raise FileAccessError(
                        f"Ground truth access denied outside validation phase. "
                        f"Attempted path: {file}, Current phase: {self.current_phase}."
                    )
            return previous_open(file, mode, *args, **kwargs)

        builtins.open = guarded_open  # type: ignore[assignment]
        try:
            yield self
        finally:
            builtins.open = previous_open
