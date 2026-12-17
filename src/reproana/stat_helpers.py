"""Automatic statistical test and model-fitting helpers with built-in reporting."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence

import numpy as np

from .exceptions import ModelFittingError
from .models import StatisticalComparison
from .statistics import ModelReport, StatisticalValidator

_Z_95 = 1.959963984540054


def _two_sided_t_pvalue(t_stat: float, df: float) -> float:
    """Compute a two-sided p-value for a t-statistic (uses scipy if available)."""
    try:
        from scipy import stats as scipy_stats  # type: ignore

        return float(2.0 * scipy_stats.t.sf(abs(t_stat), df=df))
    except ImportError:
        # Wallace approximation to map Student-t to standard normal z
        abs_t = abs(t_stat)
        if df <= 0:
            return 1.0
        z = (
            abs_t
            * (1.0 - 1.0 / (4.0 * df))
            / math.sqrt(1.0 + (abs_t * abs_t) / (2.0 * df))
        )
        return float(math.erfc(z / math.sqrt(2.0)))


@dataclass
class OLSFitResult:
    """Result of an OLS linear regression fit with honest variance reporting."""

    model_name: str
    coefficients: np.ndarray
    intercept: float
    ssr: float
    rmse: float
    r_squared: float
    unexplained_pct: float
    report: ModelReport


def cohens_d_ttest(
    group_a: Sequence[float],
    group_b: Sequence[float],
    source_cell: int = 1,
    validator: Optional[StatisticalValidator] = None,
) -> StatisticalComparison:
    """Compute two-sample t-test, Cohen's d, and 95% CI, registering with validator."""
    a = np.asarray(group_a, dtype=float)
    b = np.asarray(group_b, dtype=float)
    a = a[~np.isnan(a)]
    b = b[~np.isnan(b)]

    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        raise ModelFittingError(
            f"Insufficient data for t-test in cell {source_cell}: "
            f"group sizes ({n1}, {n2}) must each be at least 2."
        )

    mean1, mean2 = float(np.mean(a)), float(np.mean(b))
    var1, var2 = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))

    pooled_var = ((n1 - 1) * var1 + (n2 - 1) * var2) / (n1 + n2 - 2)
    if pooled_var <= 0.0:
        raise ModelFittingError(
            f"Zero pooled variance in t-test (cell {source_cell}); cannot compute Cohen's d."
        )

    pooled_sd = math.sqrt(pooled_var)
    d = (mean1 - mean2) / pooled_sd
    se_d = math.sqrt((n1 + n2) / (n1 * n2) + (d * d) / (2.0 * (n1 + n2)))
    ci_low = d - _Z_95 * se_d
    ci_high = d + _Z_95 * se_d

    se_diff = pooled_sd * math.sqrt(1.0 / n1 + 1.0 / n2)
    t_stat = (mean1 - mean2) / se_diff
    p_val = _two_sided_t_pvalue(t_stat, df=n1 + n2 - 2)

    comparison = StatisticalComparison(
        test_type="t-test",
        effect_size=round(d, 3),
        confidence_interval=(round(ci_low, 3), round(ci_high, 3)),
        p_value=p_val,
        source_cell=source_cell,
    )
    if validator is not None:
        validator.register_comparison(comparison)
    return comparison


def pearson_correlation(
    x: Sequence[float],
    y: Sequence[float],
    source_cell: int = 1,
    validator: Optional[StatisticalValidator] = None,
) -> StatisticalComparison:
    """Compute Pearson r, 95% Fisher-z CI, and p-value, registering with validator."""
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    if len(x_arr) != len(y_arr):
        raise ValueError("x and y must have the same length.")

    mask = ~(np.isnan(x_arr) | np.isnan(y_arr))
    x_arr = x_arr[mask]
    y_arr = y_arr[mask]
    n = len(x_arr)
    if n < 4:
        raise ModelFittingError(
            f"Insufficient data for Pearson correlation with 95% CI in cell {source_cell}: "
            f"need at least 4 paired observations, got {n}."
        )

    dx = x_arr - np.mean(x_arr)
    dy = y_arr - np.mean(y_arr)
    denom = math.sqrt(float(np.sum(dx * dx)) * float(np.sum(dy * dy)))
    if denom <= 0.0:
        raise ModelFittingError(
            f"Zero variance in Pearson correlation (cell {source_cell})."
        )

    r = max(-1.0, min(1.0, float(np.sum(dx * dy)) / denom))
    if abs(r) >= 1.0 - 1e-12:
        ci_low, ci_high = r, r
        p_val = 0.0
    else:
        z = math.atanh(r)
        se_z = 1.0 / math.sqrt(n - 3)
        ci_low = math.tanh(z - _Z_95 * se_z)
        ci_high = math.tanh(z + _Z_95 * se_z)
        t_stat = r * math.sqrt((n - 2) / (1.0 - r * r))
        p_val = _two_sided_t_pvalue(t_stat, df=n - 2)

    comparison = StatisticalComparison(
        test_type="pearson_r",
        effect_size=round(r, 3),
        confidence_interval=(round(ci_low, 3), round(ci_high, 3)),
        p_value=p_val,
        source_cell=source_cell,
    )
    if validator is not None:
        validator.register_comparison(comparison)
    return comparison


def fit_ols_model(
    X: Any,
    y: Sequence[float],
    model_name: str = "OLS",
    add_intercept: bool = True,
    source_cell: int = 1,
    validator: Optional[StatisticalValidator] = None,
) -> OLSFitResult:
    """Fit an OLS regression model and register RMSE, R², and unexplained variance."""
    X_arr = np.asarray(X, dtype=float)
    if X_arr.ndim == 1:
        X_arr = X_arr.reshape(-1, 1)
    y_arr = np.asarray(y, dtype=float)

    n = len(y_arr)
    if X_arr.shape[0] != n:
        raise ValueError("X and y must have the same number of rows.")

    design = np.column_stack([np.ones(n), X_arr]) if add_intercept else X_arr
    if n <= design.shape[1]:
        raise ModelFittingError(
            f"Insufficient data for {model_name} in cell {source_cell}: "
            f"{n} observations for {design.shape[1]} parameters."
        )

    try:
        beta, _, rank, _ = np.linalg.lstsq(design, y_arr, rcond=None)
    except np.linalg.LinAlgError as exc:
        raise ModelFittingError(
            f"Model fitting failed: singular matrix in {model_name} (cell {source_cell}). Details: {exc}"
        ) from exc

    if rank < design.shape[1]:
        raise ModelFittingError(
            f"Model fitting failed: singular/rank-deficient design matrix in {model_name} "
            f"(rank {rank} < {design.shape[1]} parameters)."
        )

    y_hat = design @ beta
    residuals = y_arr - y_hat
    ssr = float(np.sum(residuals * residuals))
    rmse = math.sqrt(ssr / n)

    sst = float(np.sum((y_arr - np.mean(y_arr)) ** 2))
    r_squared = 1.0 - (ssr / sst) if sst > 0.0 else 0.0
    r_squared = max(0.0, min(1.0, r_squared))
    unexplained_pct = round((1.0 - r_squared) * 100.0, 1)

    report = ModelReport(
        model_name=model_name,
        residual_value=round(rmse, 3),
        residual_type="RMSE",
        r_squared=r_squared,
        source_cell=source_cell,
    )
    if validator is not None:
        validator.register_model_fit(report)

    intercept = float(beta[0]) if add_intercept else 0.0
    coefs = beta[1:] if add_intercept else beta

    return OLSFitResult(
        model_name=model_name,
        coefficients=coefs,
        intercept=intercept,
        ssr=round(ssr, 3),
        rmse=round(rmse, 3),
        r_squared=r_squared,
        unexplained_pct=unexplained_pct,
        report=report,
    )
