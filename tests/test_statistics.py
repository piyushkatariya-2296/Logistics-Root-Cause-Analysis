"""Tests for StatisticalValidator."""

import pytest
from hypothesis import given, settings, strategies as st

from reproana.exceptions import PHackingViolationError, StatisticalReportingError
from reproana.models import StatisticalComparison
from reproana.statistics import ModelReport, StatisticalValidator


# ---------------------------------------------------------------------------
# Property 13 & 14: Statistical Comparison Completeness & Prevention
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    test_type=st.sampled_from(["t-test", "ANOVA", "pearson_r", "chi-square"]),
    effect_size=st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    ci_low=st.floats(min_value=-5.0, max_value=0.0, allow_nan=False, allow_infinity=False),
    ci_high=st.floats(min_value=0.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    p_value=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    cell=st.integers(min_value=1, max_value=50),
)
def test_property_13_statistical_comparison_completeness(
    test_type, effect_size, ci_low, ci_high, p_value, cell
):
    """Feature: reproducible-data-analysis, Property 13: Statistical Comparison Completeness."""
    validator = StatisticalValidator()
    comp = StatisticalComparison(
        test_type=test_type,
        effect_size=effect_size,
        confidence_interval=(ci_low, ci_high),
        p_value=p_value,
        source_cell=cell,
    )
    validator.register_comparison(comp)
    assert validator.validate_completeness() == []

    formatted = validator.format_comparison(comp)
    assert f"{effect_size:.3f}" in formatted
    assert f"{ci_low:.3f}" in formatted
    assert f"{ci_high:.3f}" in formatted
    assert f"p={p_value:.4f}" in formatted
    # Property 29: Null results documented with same detail as significant findings
    if p_value >= 0.05:
        assert "non-significant" in formatted
    else:
        assert "significant" in formatted


@settings(max_examples=100)
@given(
    p_value=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    cell=st.integers(min_value=1, max_value=50),
    missing_ci=st.booleans(),
)
def test_property_14_incomplete_statistical_reporting_prevention(p_value, cell, missing_ci):
    """Feature: reproducible-data-analysis, Property 14: Incomplete Statistical Reporting Prevention."""
    validator = StatisticalValidator()
    comp = StatisticalComparison(
        test_type="t-test",
        effect_size=0.5 if missing_ci else None,  # type: ignore[arg-type]
        confidence_interval=None if missing_ci else (0.1, 0.9),  # type: ignore[arg-type]
        p_value=p_value,
        source_cell=cell,
    )
    with pytest.raises(StatisticalReportingError) as exc_info:
        validator.register_comparison(comp)
    assert "effect size and confidence interval" in str(exc_info.value).lower()


# ---------------------------------------------------------------------------
# Property 15: Model Variance Reporting (Req 6.1, 6.2, 6.3)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    residual=st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
    r2=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    cell=st.integers(min_value=1, max_value=50),
)
def test_property_15_model_variance_reporting(residual, r2, cell):
    """Feature: reproducible-data-analysis, Property 15: Model Variance Reporting."""
    validator = StatisticalValidator()
    report = ModelReport(
        model_name="LinearRegression",
        residual_value=residual,
        residual_type="RMSE",
        r_squared=r2,
        source_cell=cell,
    )
    validator.register_model_fit(report)
    summary = validator.format_model_summary(report)

    assert f"RMSE={residual:.3f}" in summary
    assert f"R2={r2 * 100.0:.1f}%" in summary
    assert f"Unexplained={(1.0 - r2) * 100.0:.1f}%" in summary


# ---------------------------------------------------------------------------
# Property 16: P-Hacking Prevention & AST detection
# ---------------------------------------------------------------------------


def test_ast_detects_statistical_comparisons():
    validator = StatisticalValidator()
    assert validator.is_statistical_comparison("from scipy.stats import ttest_ind\nttest_ind(a, b)")
    assert validator.is_statistical_comparison("r, p = pearsonr(x, y)")
    assert not validator.is_statistical_comparison("x = df['a'].mean()")


def test_property_16_phacking_prevention():
    """Feature: reproducible-data-analysis, Property 16: P-Hacking Prevention."""
    validator = StatisticalValidator()
    bad_code = (
        "from sklearn.model_selection import GridSearchCV\n"
        "r2_threshold = 0.90\n"
        "search = GridSearchCV(estimator, param_grid)\n"
    )
    with pytest.raises(PHackingViolationError):
        validator.check_phacking(bad_code)

    ok_code = (
        "from sklearn.linear_model import LinearRegression\n"
        "model = LinearRegression().fit(X, y)\n"
    )
    validator.check_phacking(ok_code)
