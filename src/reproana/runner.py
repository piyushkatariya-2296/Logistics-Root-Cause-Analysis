"""Sequential, deterministic Jupyter notebook runner with instrumentation."""

from __future__ import annotations

import ast
import io
import json
import os
import random
import time
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .access_control import AccessControlLayer
from .audit_log import ExecutionAuditLog
from .config import validate_random_seed
from .exceptions import (
    DataFileNotFoundError,
    ExecutionTimeoutError,
    ModelFittingError,
    ReproAnaError,
)
from .manifest import OutputManifest
from .models import CellExecutionRecord, NotebookConfig
from .stat_helpers import cohens_d_ttest, fit_ols_model, pearson_correlation
from .statistics import StatisticalValidator
from .transformations import TransformationLogger


class NotebookRunner:
    """Executes Jupyter notebook cells sequentially with reproducibility instrumentation."""

    def __init__(
        self,
        notebook_path: Path,
        config: NotebookConfig,
        manifest: Optional[OutputManifest] = None,
        transformation_logger: Optional[TransformationLogger] = None,
        access_control: Optional[AccessControlLayer] = None,
        statistical_validator: Optional[StatisticalValidator] = None,
        audit_log: Optional[ExecutionAuditLog] = None,
    ) -> None:
        self.notebook_path = Path(notebook_path)
        self.config = config
        self.manifest = manifest or OutputManifest(
            notebook_path=str(self.notebook_path),
            random_seed=config.random_seed,
        )
        self.transformation_logger = transformation_logger or TransformationLogger()
        self.access_control = access_control or AccessControlLayer(config, audit_log=audit_log)
        self.statistical_validator = statistical_validator or StatisticalValidator()
        self.audit_log = audit_log

    def set_random_seed(self, seed: int) -> None:
        """Initialize all random number generators with the validated seed."""
        validated = validate_random_seed(seed)
        os.environ["PYTHONHASHSEED"] = str(validated)
        random.seed(validated)
        # numpy.random.seed requires an unsigned 32-bit integer [0, 2**32 - 1]
        np.random.seed(validated & 0xFFFFFFFF)

    def _validate_expected_inputs(self) -> None:
        missing = [str(p) for p in self.config.expected_input_files if not Path(p).exists()]
        if missing:
            raise DataFileNotFoundError(
                f"Required input files not found: {missing}. Check notebook configuration."
            )

    def _resolve_phase_for_tag(self, cell_tag: Optional[str]) -> str:
        if cell_tag:
            for phase in self.config.phases:
                if cell_tag in phase.cell_tags:
                    return phase.name
        if self.config.phases:
            return self.config.phases[0].name
        return "analysis"

    def execute_all_cells(self, timeout_seconds: int = 3600) -> List[CellExecutionRecord]:
        """Execute all code cells in the notebook sequentially from top to bottom."""
        if not self.notebook_path.exists():
            raise DataFileNotFoundError(f"Notebook file not found: {self.notebook_path}")

        self._validate_expected_inputs()
        self.set_random_seed(self.config.random_seed)

        nb_data = json.loads(self.notebook_path.read_text(encoding="utf-8"))
        cells = nb_data.get("cells", [])

        namespace: Dict[str, Any] = {
            "__name__": "__main__",
            "RANDOM_SEED": self.config.random_seed,
            "reproana_manifest": self.manifest,
            "reproana_logger": self.transformation_logger,
            "reproana_stats": self.statistical_validator,
            "reproana_acl": self.access_control,
            "record_output": lambda val, cells_list=None, identifier=None, cell_num_ref=None: None,
        }

        records: List[CellExecutionRecord] = []
        start_time = time.monotonic()

        with self.access_control.enforce():
            for idx, cell in enumerate(cells, start=1):
                if cell.get("cell_type") != "code":
                    continue

                elapsed = time.monotonic() - start_time
                if elapsed > timeout_seconds:
                    raise ExecutionTimeoutError(
                        f"Notebook execution exceeded timeout of {timeout_seconds} seconds. "
                        f"Last completed cell: {idx - 1}."
                    )

                raw_source = cell.get("source", "")
                source = "".join(raw_source) if isinstance(raw_source, list) else str(raw_source)
                tags = cell.get("metadata", {}).get("tags", [])
                cell_tag = tags[0] if tags else None

                phase_name = self._resolve_phase_for_tag(cell_tag)
                self.access_control.set_current_phase(
                    phase_name, cell_tag=cell_tag, cell_id=f"cell_{idx}"
                )

                # Static p-hacking check before executing cell
                self.statistical_validator.check_phacking(source)

                namespace["record_output"] = (
                    lambda val, _c=idx, identifier=None, expected_range=None: self.manifest.record_output(
                        val, source_cells=[_c], identifier=identifier, expected_range=expected_range
                    )
                )
                namespace["cohens_d_ttest"] = (
                    lambda a, b, _c=idx: cohens_d_ttest(
                        a, b, source_cell=_c, validator=self.statistical_validator
                    )
                )
                namespace["pearson_correlation"] = (
                    lambda x, y, _c=idx: pearson_correlation(
                        x, y, source_cell=_c, validator=self.statistical_validator
                    )
                )
                namespace["fit_ols_model"] = (
                    lambda X, y, model_name="OLS", add_intercept=True, _c=idx: fit_ols_model(
                        X,
                        y,
                        model_name=model_name,
                        add_intercept=add_intercept,
                        source_cell=_c,
                        validator=self.statistical_validator,
                    )
                )

                cell_start = time.monotonic()
                stdout_buf = io.StringIO()
                cell_outputs: List[Any] = []

                try:
                    with redirect_stdout(stdout_buf):
                        last_val = self._exec_cell_source(source, namespace)
                    if stdout_buf.getvalue():
                        cell_outputs.append(stdout_buf.getvalue())
                    if last_val is not None:
                        cell_outputs.append(last_val)
                        if isinstance(last_val, (int, float)) and not isinstance(last_val, bool):
                            self.manifest.record_output(last_val, source_cells=[idx])
                except ReproAnaError:
                    raise
                except np.linalg.LinAlgError as exc:
                    raise ModelFittingError(
                        f"Model fitting failed: singular matrix in cell {idx}. Details: {exc}"
                    ) from exc
                except Exception as exc:
                    if self.audit_log is not None:
                        self.audit_log.log_event(
                            "cell_error",
                            {"cell_number": idx, "phase": phase_name, "error": str(exc)},
                        )
                    raise RuntimeError(
                        f"Error executing cell {idx} (phase='{phase_name}'): {exc}"
                    ) from exc

                cell_ms = (time.monotonic() - cell_start) * 1000.0
                records.append(
                    CellExecutionRecord(
                        cell_number=idx,
                        cell_tag=cell_tag,
                        execution_time_ms=cell_ms,
                        outputs=cell_outputs,
                        errors=None,
                    )
                )

        self.manifest.transformations = self.transformation_logger.records
        self.manifest.statistical_comparisons = list(self.statistical_validator.comparisons)
        return records

    @staticmethod
    def _exec_cell_source(source: str, namespace: Dict[str, Any]) -> Any:
        """Execute cell source, returning the value of a trailing expression if present."""
        if not source.strip():
            return None
        tree = ast.parse(source, mode="exec")
        if tree.body and isinstance(tree.body[-1], ast.Expr):
            last_expr = ast.Expression(body=tree.body[-1].value)
            exec_body = ast.Module(body=tree.body[:-1], type_ignores=[])
            if exec_body.body:
                exec(compile(exec_body, "<notebook-cell>", "exec"), namespace)
            return eval(compile(last_expr, "<notebook-cell>", "eval"), namespace)
        exec(compile(tree, "<notebook-cell>", "exec"), namespace)
        return None
