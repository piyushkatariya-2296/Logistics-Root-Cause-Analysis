"""Statistical reporting validator, model variance reporting, and p-hacking prevention."""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .exceptions import PHackingViolationError, StatisticalReportingError
from .models import StatisticalComparison

_STAT_TEST_NAMES = {
    "ttest_ind",
    "ttest_rel",
    "ttest_1samp",
    "f_oneway",
    "anova_lm",
    "pearsonr",
    "spearmanr",
    "kendalltau",
    "chi2_contingency",
    "chisquare",
    "mannwhitneyu",
    "wilcoxon",
    "kruskal",
    "corr",
}

_TUNING_CALLS = {
    "GridSearchCV",
    "RandomizedSearchCV",
    "HalvingGridSearchCV",
    "HalvingRandomSearchCV",
}

_THRESHOLD_NAMES = {
    "r2_threshold",
    "accuracy_target",
    "error_rate_threshold",
    "target_r2",
    "target_accuracy",
    "min_r2",
    "min_accuracy",
}


@dataclass
class ModelReport:
    """Summary of a fitted statistical model with residual and variance explained."""

    model_name: str
    residual_value: float
    residual_type: str  # e.g., "RMSE" or "SSR"
    r_squared: float  # proportion in [0.0, 1.0]
    source_cell: int


class StatisticalValidator:
    """Validates statistical comparisons, model variance reporting, and p-hacking rules."""

    def __init__(self) -> None:
        self.comparisons: List[StatisticalComparison] = []
        self.models: List[ModelReport] = []

    def is_statistical_comparison(self, cell_code: str) -> bool:
        """Detect if cell code contains a statistical comparison via AST analysis."""
        try:
            tree = ast.parse(cell_code)
        except SyntaxError:
            return False

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func_name = self._extract_call_name(node.func)
                if func_name in _STAT_TEST_NAMES:
                    return True
        return False

    def check_phacking(self, cell_code: str) -> None:
        """Raise PHackingViolationError if cell performs threshold-targeted tuning."""
        try:
            tree = ast.parse(cell_code)
        except SyntaxError:
            return

        has_tuning_call = False
        has_threshold_var = False

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func_name = self._extract_call_name(node.func)
                if func_name in _TUNING_CALLS:
                    has_tuning_call = True
                for kw in node.keywords:
                    if kw.arg and kw.arg.lower() in _THRESHOLD_NAMES:
                        has_threshold_var = True
            elif isinstance(node, ast.Name) and node.id.lower() in _THRESHOLD_NAMES:
                has_threshold_var = True
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id.lower() in _THRESHOLD_NAMES:
                        has_threshold_var = True

        if has_tuning_call and has_threshold_var:
            raise PHackingViolationError(
                "Automated hyperparameter tuning or model selection targeting a predetermined "
                "R², accuracy, or error rate threshold is prohibited."
            )

    @staticmethod
    def _extract_call_name(func_node: ast.AST) -> Optional[str]:
        if isinstance(func_node, ast.Name):
            return func_node.id
        if isinstance(func_node, ast.Attribute):
            return func_node.attr
        return None

    def register_comparison(self, comparison: StatisticalComparison) -> None:
        """Register a statistical comparison, requiring effect size and 95% CI."""
        if (
            comparison.effect_size is None
            or comparison.confidence_interval is None
            or len(comparison.confidence_interval) != 2
            or any(v is None or math.isnan(float(v)) for v in comparison.confidence_interval)
            or math.isnan(float(comparison.effect_size))
        ):
            raise StatisticalReportingError(
                f"Statistical comparison in cell {comparison.source_cell} computed p-value "
                "without effect size and confidence interval. All statistical tests must "
                "report effect size, confidence interval, and p-value."
            )
        if comparison.p_value is None or math.isnan(float(comparison.p_value)):
            raise StatisticalReportingError(
                f"Statistical comparison in cell {comparison.source_cell} is missing a valid p-value."
            )
        self.comparisons.append(comparison)

    def validate_completeness(self) -> List[str]:
        """Validate all registered comparisons have complete measures."""
        errors: List[str] = []
        for comp in self.comparisons:
            if comp.effect_size is None or comp.confidence_interval is None:
                errors.append(
                    f"Statistical comparison in cell {comp.source_cell} ({comp.test_type}) "
                    "is missing effect size or confidence interval."
                )
        return errors

    @staticmethod
    def format_comparison(comparison: StatisticalComparison) -> str:
        """Format statistical comparison with 3-decimal precision in one row."""
        ci_low, ci_high = comparison.confidence_interval
        significance = "significant" if comparison.p_value < 0.05 else "non-significant (null)"
        return (
            f"{comparison.test_type}: effect_size={comparison.effect_size:.3f}, "
            f"95% CI=[{ci_low:.3f}, {ci_high:.3f}], p={comparison.p_value:.4f} "
            f"[{significance}] (cell {comparison.source_cell})"
        )

    def register_model_fit(self, model_report: ModelReport) -> None:
        """Register a fitted statistical model with residual and variance explained."""
        if not (0.0 <= model_report.r_squared <= 1.0):
            raise ValueError(f"r_squared must be in [0.0, 1.0], got {model_report.r_squared}")
        self.models.append(model_report)

    @staticmethod
    def format_model_summary(model_report: ModelReport) -> str:
        """Format model summary with residual (3 decimals), R² (1 decimal %), and unexplained %."""
        r2_pct = model_report.r_squared * 100.0
        unexplained_pct = (1.0 - model_report.r_squared) * 100.0
        return (
            f"{model_report.model_name}: {model_report.residual_type}={model_report.residual_value:.3f}, "
            f"R2={r2_pct:.1f}%, Unexplained={unexplained_pct:.1f}% (cell {model_report.source_cell})"
        )
