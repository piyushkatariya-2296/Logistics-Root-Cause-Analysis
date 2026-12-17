"""Unit tests for core data models and exceptions."""

from datetime import datetime, timezone
from pathlib import Path

from reproana.exceptions import (
    ConfigurationError,
    DataFileNotFoundError,
    EnvironmentMismatchError,
    ExecutionTimeoutError,
    FileAccessError,
    InvalidRandomSeedError,
    ModelFittingError,
    ReproAnaError,
    StatisticalReportingError,
    TraceabilityViolationError,
)
from reproana.models import (
    AuditLogEntry,
    CellExecutionRecord,
    EnvironmentSpec,
    ExecutionResult,
    NotebookConfig,
    OutputEntry,
    PackageMismatch,
    PhaseConfig,
    StatisticalComparison,
    TransformationRecord,
    ValidationReport,
)


def test_exception_hierarchy():
    assert issubclass(InvalidRandomSeedError, ConfigurationError)
    assert issubclass(ConfigurationError, ReproAnaError)
    assert issubclass(DataFileNotFoundError, ReproAnaError)
    assert issubclass(EnvironmentMismatchError, ReproAnaError)
    assert issubclass(FileAccessError, ReproAnaError)
    assert issubclass(StatisticalReportingError, ReproAnaError)
    assert issubclass(TraceabilityViolationError, ReproAnaError)
    assert issubclass(ExecutionTimeoutError, ReproAnaError)
    assert issubclass(ModelFittingError, ReproAnaError)


def test_core_dataclasses_instantiation():
    phase = PhaseConfig(
        name="analysis",
        cell_tags=["data_loading", "modeling"],
        allowed_paths=["data/*.csv"],
    )
    config = NotebookConfig(
        random_seed=42,
        phases=[phase],
        data_source_declarations={"sales.csv": "real"},
        expected_input_files=[Path("data/sales.csv")],
        output_directory=Path("outputs"),
    )
    assert config.random_seed == 42
    assert config.phases[0].name == "analysis"

    res = ExecutionResult(success=True, execution_time_seconds=1.5, outputs_generated=3)
    assert res.error_message is None

    cell_rec = CellExecutionRecord(
        cell_number=1, cell_tag="data_loading", execution_time_ms=12.0, outputs=[1], errors=None
    )
    assert cell_rec.cell_number == 1

    now = datetime.now(timezone.utc)
    tx = TransformationRecord(
        operation_name="join_sales",
        operation_type="join",
        rows_before=100,
        rows_after=95,
        net_change=-5,
        timestamp=now,
        success=True,
    )
    assert tx.net_change == -5

    out = OutputEntry(
        value=0.456,
        value_type="float",
        source_cells=[1, 2],
        computation_hash="abc",
        timestamp=now,
    )
    assert out.source_cells == [1, 2]

    stat = StatisticalComparison(
        test_type="t-test",
        effect_size=0.5,
        confidence_interval=(0.1, 0.9),
        p_value=0.01,
        source_cell=3,
    )
    assert stat.p_value == 0.01

    audit = AuditLogEntry(
        timestamp=now,
        event_type="start",
        details={"seed": 42},
        previous_hash="0" * 64,
        entry_hash="1" * 64,
    )
    assert audit.event_type == "start"

    spec = EnvironmentSpec(python_version=(3, 11, 9), packages={"numpy": "2.4.6"})
    mismatch = PackageMismatch(package_name="numpy", expected_version="2.4.6", actual_version="2.0.0")
    report = ValidationReport(valid=False, errors=["mismatch"])
    assert spec.python_version == (3, 11, 9)
    assert mismatch.package_name == "numpy"
    assert not report.valid
