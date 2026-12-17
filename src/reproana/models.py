"""
Core data models for the reproducible data analysis workflow system.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple, Literal
from datetime import datetime


@dataclass
class PhaseConfig:
    """Configuration for an analysis phase with access control rules."""
    name: str
    cell_tags: List[str]
    allowed_paths: List[str]


@dataclass
class NotebookConfig:
    """Complete configuration for notebook execution."""
    random_seed: int
    phases: List[PhaseConfig]
    data_source_declarations: Dict[str, str]
    expected_input_files: List[Path]
    output_directory: Path


@dataclass
class ExecutionResult:
    """Result of workflow execution."""
    success: bool
    execution_time_seconds: float
    outputs_generated: int
    error_message: Optional[str] = None
    manifest: Optional[Any] = None
    transformation_summary: Optional[Any] = None


@dataclass
class CellExecutionRecord:
    """Record of a single cell execution."""
    cell_number: int
    cell_tag: Optional[str]
    execution_time_ms: float
    outputs: List[Any]
    errors: Optional[str]


@dataclass
class TransformationRecord:
    """Record of a data transformation operation."""
    operation_name: str
    operation_type: Literal["join", "cleaning"]
    rows_before: int
    rows_after: int
    net_change: int
    timestamp: datetime
    success: bool
    error_message: Optional[str] = None


@dataclass
class OutputEntry:
    """Entry in the output manifest."""
    value: Any
    value_type: str
    source_cells: List[int]
    computation_hash: str
    timestamp: datetime


@dataclass
class StatisticalComparison:
    """Record of a statistical comparison with required measures."""
    test_type: str
    effect_size: float
    confidence_interval: Tuple[float, float]
    p_value: float
    source_cell: int


@dataclass
class AuditLogEntry:
    """Entry in the execution audit log."""
    timestamp: datetime
    event_type: str
    details: Dict[str, Any]
    previous_hash: str
    entry_hash: str


@dataclass
class PackageMismatch:
    """Record of a package version mismatch."""
    package_name: str
    expected_version: str
    actual_version: Optional[str]


@dataclass
class EnvironmentSpec:
    """Environment specification with Python and package versions."""
    python_version: Tuple[int, int, int]
    packages: Dict[str, str]  # package_name -> exact_version


@dataclass
class ValidationReport:
    """Report from pre-execution validation."""
    valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
