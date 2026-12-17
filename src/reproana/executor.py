"""Main workflow orchestrator coordinating validation, execution, and outputs."""

from __future__ import annotations

import time
from pathlib import Path
from typing import List, Optional

from .access_control import AccessControlLayer
from .audit_log import ExecutionAuditLog
from .config import ConfigurationManager
from .environment import EnvironmentValidator
from .exceptions import ConfigurationError, StatisticalReportingError
from .manifest import OutputManifest
from .models import ExecutionResult, NotebookConfig, ValidationReport
from .runner import NotebookRunner
from .statistics import StatisticalValidator
from .transformations import TransformationLogger


class WorkflowExecutor:
    """Orchestrates the reproducible data analysis workflow from validation to outputs."""

    def __init__(
        self,
        notebook_path: Path,
        config_path: Optional[Path] = None,
        env_spec_path: Optional[Path] = None,
        output_dir: Optional[Path] = None,
    ) -> None:
        self.notebook_path = Path(notebook_path)
        self.config_path = Path(config_path) if config_path else None
        self.env_spec_path = Path(env_spec_path) if env_spec_path else None
        self.output_dir_override = Path(output_dir) if output_dir else None

        self.config_manager = ConfigurationManager()
        self.env_validator = EnvironmentValidator()

    def _load_and_prepare_config(self) -> NotebookConfig:
        source = self.config_path if self.config_path is not None else self.notebook_path
        config = self.config_manager.load_config(source)
        if self.output_dir_override is not None:
            config.output_directory = self.output_dir_override
        return config

    def _resolve_env_spec_path(self) -> Optional[Path]:
        if self.env_spec_path is not None:
            return self.env_spec_path
        for name in ("requirements.txt", "Pipfile.lock", "environment.yml"):
            candidate = self.notebook_path.parent / name
            if candidate.exists():
                return candidate
        return None

    def validate_only(self) -> ValidationReport:
        """Validate configuration, input files, and environment without executing."""
        errors: List[str] = []
        warnings: List[str] = []

        try:
            config = self._load_and_prepare_config()
        except Exception as exc:
            return ValidationReport(valid=False, errors=[str(exc)])

        errors.extend(
            self.config_manager.validate_config(config, project_root=self.notebook_path.parent)
        )

        for req_file in config.expected_input_files:
            if not Path(req_file).exists():
                errors.append(f"Missing required input file: {req_file}")

        spec_path = self._resolve_env_spec_path()
        if spec_path is not None:
            try:
                spec = self.env_validator.load_specification(spec_path)
                mismatches = self.env_validator.validate_environment(spec)
                for m in mismatches:
                    errors.append(
                        f"Package mismatch '{m.package_name}': expected {m.expected_version}, "
                        f"found {m.actual_version or 'not installed'}"
                    )
            except Exception as exc:
                errors.append(str(exc))
        else:
            warnings.append("No environment specification file found; skipping version check.")

        return ValidationReport(valid=len(errors) == 0, errors=errors, warnings=warnings)

    def execute(self, timeout_seconds: int = 3600) -> ExecutionResult:
        """Execute the full workflow with reproducibility and integrity guarantees."""
        start_time = time.monotonic()
        config = self._load_and_prepare_config()

        config_errors = self.config_manager.validate_config(
            config, project_root=self.notebook_path.parent
        )
        if config_errors:
            raise ConfigurationError("; ".join(config_errors))

        spec_path = self._resolve_env_spec_path()
        if spec_path is not None:
            spec = self.env_validator.load_specification(spec_path)
            self.env_validator.assert_valid_environment(spec)

        out_dir = Path(config.output_directory)
        out_dir.mkdir(parents=True, exist_ok=True)

        audit_log = ExecutionAuditLog(out_dir / "audit.log")
        manifest = OutputManifest(
            notebook_path=str(self.notebook_path),
            random_seed=config.random_seed,
        )
        tx_logger = TransformationLogger()
        acl = AccessControlLayer(config, audit_log=audit_log)
        stats_validator = StatisticalValidator()

        audit_log.log_event(
            "execution_start",
            {
                "notebook_path": str(self.notebook_path),
                "random_seed": config.random_seed,
                "output_directory": str(out_dir),
            },
        )

        runner = NotebookRunner(
            notebook_path=self.notebook_path,
            config=config,
            manifest=manifest,
            transformation_logger=tx_logger,
            access_control=acl,
            statistical_validator=stats_validator,
            audit_log=audit_log,
        )

        try:
            runner.execute_all_cells(timeout_seconds=timeout_seconds)

            stat_errors = stats_validator.validate_completeness()
            if stat_errors:
                raise StatisticalReportingError("; ".join(stat_errors))

            manifest.save_manifest(out_dir / "manifest.json")
            summary_df = tx_logger.get_summary_table()
            summary_df.to_csv(out_dir / "transformation_summary.csv", index=False)

            elapsed = time.monotonic() - start_time
            audit_log.log_event(
                "execution_end",
                {
                    "status": "success",
                    "outputs_generated": len(manifest.outputs),
                    "execution_time_seconds": elapsed,
                },
            )
            return ExecutionResult(
                success=True,
                execution_time_seconds=elapsed,
                outputs_generated=len(manifest.outputs),
                manifest=manifest,
                transformation_summary=summary_df,
            )
        except Exception as exc:
            elapsed = time.monotonic() - start_time
            audit_log.log_event(
                "execution_failed",
                {"error_type": type(exc).__name__, "error": str(exc)},
            )
            raise
