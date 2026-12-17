"""Data transformation logger for tracking joins and cleaning operations."""

from __future__ import annotations

import functools
import threading
from datetime import datetime, timezone
from typing import Any, Callable, List, Literal, Optional, TypeVar

import pandas as pd

from .models import TransformationRecord

F = TypeVar("F", bound=Callable[..., Any])


def _extract_input_df(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Optional[Any]:
    if args:
        return args[0]
    for key in ("df", "left", "data"):
        if key in kwargs:
            return kwargs[key]
    return None


class TransformationLogger:
    """Tracks data volume changes across join and cleaning operations."""

    def __init__(self) -> None:
        self._records: List[TransformationRecord] = []
        self._lock = threading.Lock()

    @property
    def records(self) -> List[TransformationRecord]:
        with self._lock:
            return list(self._records)

    def record_transformation(
        self,
        operation_name: str,
        operation_type: Literal["join", "cleaning"],
        rows_before: int,
        rows_after: int,
        success: bool = True,
        error_message: Optional[str] = None,
    ) -> TransformationRecord:
        """Record a transformation operation directly."""
        if rows_before < 0 or rows_after < 0:
            raise ValueError("Row counts must be non-negative integers.")
        record = TransformationRecord(
            operation_name=operation_name,
            operation_type=operation_type,
            rows_before=int(rows_before),
            rows_after=int(rows_after),
            net_change=int(rows_after) - int(rows_before),
            timestamp=datetime.now(timezone.utc),
            success=success,
            error_message=error_message,
        )
        with self._lock:
            self._records.append(record)
        return record

    def _make_decorator(
        self, name: str, op_type: Literal["join", "cleaning"]
    ) -> Callable[[F], F]:
        def decorator(func: F) -> F:
            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                input_obj = _extract_input_df(args, kwargs)
                rows_before = len(input_obj) if input_obj is not None and hasattr(input_obj, "__len__") else 0
                try:
                    result = func(*args, **kwargs)
                    rows_after = len(result) if result is not None and hasattr(result, "__len__") else rows_before
                    self.record_transformation(
                        operation_name=name,
                        operation_type=op_type,
                        rows_before=rows_before,
                        rows_after=rows_after,
                        success=True,
                    )
                    return result
                except Exception as exc:
                    self.record_transformation(
                        operation_name=name,
                        operation_type=op_type,
                        rows_before=rows_before,
                        rows_after=rows_before,
                        success=False,
                        error_message=str(exc),
                    )
                    raise

            return wrapper  # type: ignore[return-value]

        return decorator

    def track_join(self, name: str) -> Callable[[F], F]:
        """Decorator to track row counts before and after a join operation."""
        return self._make_decorator(name, "join")

    def track_cleaning(self, name: str) -> Callable[[F], F]:
        """Decorator to track row counts before and after a cleaning rule."""
        return self._make_decorator(name, "cleaning")

    def get_summary_table(self) -> pd.DataFrame:
        """Return a summary DataFrame with one row per tracked transformation."""
        columns = [
            "operation_name",
            "type",
            "rows_before",
            "rows_after",
            "net_change",
            "status",
            "timestamp",
            "error_message",
        ]
        with self._lock:
            rows = [
                {
                    "operation_name": r.operation_name,
                    "type": r.operation_type,
                    "rows_before": r.rows_before,
                    "rows_after": r.rows_after,
                    "net_change": r.net_change,
                    "status": "Success" if r.success else "Error",
                    "timestamp": r.timestamp.isoformat(),
                    "error_message": r.error_message,
                }
                for r in self._records
            ]
        return pd.DataFrame(rows, columns=columns)
