"""Custom exception hierarchy for the reproducible data analysis workflow system."""


class ReproAnaError(Exception):
    """Base exception for all reproana workflow errors."""


class ConfigurationError(ReproAnaError):
    """Raised when configuration is missing or invalid."""


class InvalidRandomSeedError(ConfigurationError):
    """Raised when random_seed is missing or not a valid 32-bit signed integer."""


class DataFileNotFoundError(ReproAnaError):
    """Raised when required input data files are missing or inaccessible."""


class DataValidationError(ReproAnaError):
    """Raised when input data files contain invalid or corrupted data."""


class EnvironmentMismatchError(ReproAnaError):
    """Raised when the current Python environment does not match specification."""


class FileAccessError(ReproAnaError):
    """Raised when file access is denied by phase-based access control policy."""


class StatisticalReportingError(ReproAnaError):
    """Raised when statistical comparisons omit required effect size or CI."""


class TraceabilityViolationError(ReproAnaError):
    """Raised when a report or memo contains unverified numerical values."""


class StaleDocumentError(ReproAnaError):
    """Raised when a generated report or memo references modified/deleted cells."""


class ExecutionTimeoutError(ReproAnaError):
    """Raised when notebook execution exceeds the configured timeout."""


class ModelFittingError(ReproAnaError):
    """Raised when a statistical model fails to fit."""


class PHackingViolationError(ReproAnaError):
    """Raised when automated tuning targets a predetermined performance threshold."""


class ManifestIntegrityError(ReproAnaError):
    """Raised when an output manifest or audit log fails integrity verification."""
