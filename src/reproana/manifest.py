"""Output manifest for recording traceable computational results."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from .exceptions import ManifestIntegrityError
from .models import OutputEntry, StatisticalComparison, TransformationRecord


def _compute_entry_hash(value: Any, source_cells: List[int]) -> str:
    payload = json.dumps(
        {"value": value, "source_cells": source_cells},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class OutputManifest:
    """Structured record of all computational outputs with cryptographic integrity."""

    def __init__(
        self,
        notebook_path: str = "",
        random_seed: Optional[int] = None,
    ) -> None:
        self.execution_id: str = str(uuid.uuid4())
        self.notebook_path: str = notebook_path
        self.execution_timestamp: datetime = datetime.now(timezone.utc)
        self.random_seed: Optional[int] = random_seed
        self.outputs: Dict[str, OutputEntry] = {}
        self.transformations: List[TransformationRecord] = []
        self.statistical_comparisons: List[StatisticalComparison] = []
        self.deviations: List[Dict[str, Any]] = []
        self.reparameterized: bool = False
        self._counter: int = 0
        self.manifest_hash: Optional[str] = None

    def record_output(
        self,
        value: Any,
        source_cells: List[int],
        identifier: Optional[str] = None,
        expected_range: Optional[Tuple[float, float]] = None,
    ) -> str:
        """Record a computational output value with source cell traceability."""
        if not source_cells:
            raise ValueError("source_cells must contain at least one cell identifier.")

        if identifier is None:
            self._counter += 1
            identifier = f"out_{self._counter:03d}"

        entry = OutputEntry(
            value=value,
            value_type=type(value).__name__,
            source_cells=list(source_cells),
            computation_hash=_compute_entry_hash(value, source_cells),
            timestamp=datetime.now(timezone.utc),
        )
        self.outputs[identifier] = entry

        if expected_range is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
            low, high = expected_range
            if value < low or value > high:
                self.deviations.append(
                    {
                        "identifier": identifier,
                        "actual_value": value,
                        "expected_range": [low, high],
                        "notation": (
                            f"Result '{identifier}' ({value}) falls outside pre-registered "
                            f"expected range [{low}, {high}]."
                        ),
                    }
                )

        return identifier

    def get_output(self, identifier: str) -> OutputEntry:
        """Retrieve an output entry by its unique identifier."""
        if identifier not in self.outputs:
            raise KeyError(f"Output identifier '{identifier}' not found in manifest.")
        return self.outputs[identifier]

    def contains_numeric_value(
        self, value: Union[int, float], rel_tol: float = 1e-4, abs_tol: float = 1e-9
    ) -> bool:
        """Check whether a numerical value is present in recorded outputs or stats."""
        target = float(value)
        for entry in self.outputs.values():
            if isinstance(entry.value, (int, float)) and not isinstance(entry.value, bool):
                if math.isclose(float(entry.value), target, rel_tol=rel_tol, abs_tol=abs_tol):
                    return True
        for stat in self.statistical_comparisons:
            for candidate in (
                stat.effect_size,
                stat.p_value,
                stat.confidence_interval[0],
                stat.confidence_interval[1],
            ):
                if math.isclose(float(candidate), target, rel_tol=rel_tol, abs_tol=abs_tol):
                    return True
        return False

    def _to_serializable_dict(self, include_hash: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "execution_id": self.execution_id,
            "notebook_path": self.notebook_path,
            "execution_timestamp": self.execution_timestamp.isoformat(),
            "random_seed": self.random_seed,
            "reparameterized": self.reparameterized,
            "outputs": [
                {
                    "id": out_id,
                    "value": entry.value,
                    "value_type": entry.value_type,
                    "source_cells": entry.source_cells,
                    "computation_hash": entry.computation_hash,
                    "timestamp": entry.timestamp.isoformat(),
                }
                for out_id, entry in sorted(self.outputs.items())
            ],
            "transformations": [
                {
                    "operation_name": t.operation_name,
                    "operation_type": t.operation_type,
                    "rows_before": t.rows_before,
                    "rows_after": t.rows_after,
                    "net_change": t.net_change,
                    "timestamp": t.timestamp.isoformat(),
                    "success": t.success,
                    "error_message": t.error_message,
                }
                for t in self.transformations
            ],
            "statistical_comparisons": [
                {
                    "test_type": s.test_type,
                    "effect_size": s.effect_size,
                    "confidence_interval": list(s.confidence_interval),
                    "p_value": s.p_value,
                    "source_cell": s.source_cell,
                }
                for s in self.statistical_comparisons
            ],
            "deviations": self.deviations,
        }
        if include_hash:
            data["manifest_hash"] = self.compute_manifest_hash()
        return data

    def compute_manifest_hash(self) -> str:
        """Compute SHA-256 cryptographic hash of the entire manifest."""
        payload = json.dumps(self._to_serializable_dict(include_hash=False), sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def save_manifest(self, path: Path) -> None:
        """Serialize manifest with cryptographic hash to JSON file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = self._to_serializable_dict(include_hash=True)
        self.manifest_hash = payload["manifest_hash"]
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load_manifest(self, path: Path) -> None:
        """Load manifest from JSON file and verify integrity."""
        source = Path(path)
        if not source.exists():
            raise ManifestIntegrityError(f"Manifest file not found: {source}")
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ManifestIntegrityError(f"Invalid manifest JSON in {source}: {exc}") from exc

        self.execution_id = data["execution_id"]
        self.notebook_path = data.get("notebook_path", "")
        self.execution_timestamp = datetime.fromisoformat(data["execution_timestamp"])
        self.random_seed = data.get("random_seed")
        self.reparameterized = bool(data.get("reparameterized", False))
        self.deviations = data.get("deviations", [])

        self.outputs = {}
        for item in data.get("outputs", []):
            entry = OutputEntry(
                value=item["value"],
                value_type=item["value_type"],
                source_cells=list(item["source_cells"]),
                computation_hash=item["computation_hash"],
                timestamp=datetime.fromisoformat(item["timestamp"]),
            )
            if entry.computation_hash != _compute_entry_hash(entry.value, entry.source_cells):
                raise ManifestIntegrityError(
                    f"Output '{item['id']}' failed computation hash verification."
                )
            self.outputs[item["id"]] = entry

        self._counter = len(self.outputs)

        self.transformations = [
            TransformationRecord(
                operation_name=t["operation_name"],
                operation_type=t["operation_type"],
                rows_before=t["rows_before"],
                rows_after=t["rows_after"],
                net_change=t["net_change"],
                timestamp=datetime.fromisoformat(t["timestamp"]),
                success=t["success"],
                error_message=t.get("error_message"),
            )
            for t in data.get("transformations", [])
        ]

        self.statistical_comparisons = [
            StatisticalComparison(
                test_type=s["test_type"],
                effect_size=s["effect_size"],
                confidence_interval=(s["confidence_interval"][0], s["confidence_interval"][1]),
                p_value=s["p_value"],
                source_cell=s["source_cell"],
            )
            for s in data.get("statistical_comparisons", [])
        ]

        stored_hash = data.get("manifest_hash")
        computed_hash = self.compute_manifest_hash()
        if stored_hash != computed_hash:
            raise ManifestIntegrityError(
                f"Manifest hash mismatch: expected {stored_hash}, computed {computed_hash}."
            )
        self.manifest_hash = stored_hash
