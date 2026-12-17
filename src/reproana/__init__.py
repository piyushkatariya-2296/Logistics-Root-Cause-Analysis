"""
Reproducible Data Analysis Workflow System.

A Python system that ensures Jupyter notebooks run deterministically,
tracks all data transformations, enforces statistical reporting standards,
and prevents common scientific integrity pitfalls.
"""

from .access_control import AccessControlLayer
from .audit_log import ExecutionAuditLog
from .config import ConfigurationManager
from .environment import EnvironmentValidator
from .executor import WorkflowExecutor
from .manifest import OutputManifest
from .reporting import MemoGenerator, ReportGenerator
from .runner import NotebookRunner
from .stat_helpers import OLSFitResult, cohens_d_ttest, fit_ols_model, pearson_correlation
from .statistics import ModelReport, StatisticalValidator
from .transformations import TransformationLogger

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "AccessControlLayer",
    "ConfigurationManager",
    "EnvironmentValidator",
    "ExecutionAuditLog",
    "MemoGenerator",
    "ModelReport",
    "NotebookRunner",
    "OLSFitResult",
    "OutputManifest",
    "ReportGenerator",
    "StatisticalValidator",
    "TransformationLogger",
    "WorkflowExecutor",
    "cohens_d_ttest",
    "fit_ols_model",
    "pearson_correlation",
]
