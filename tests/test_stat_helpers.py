"""Tests for automatic statistical test and OLS model-fitting helpers."""

import json
import math
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from reproana.exceptions import ModelFittingError
from reproana.models import NotebookConfig, PhaseConfig
from reproana.runner import NotebookRunner
from reproana.stat_helpers import cohens_d_ttest, fit_ols_model, pearson_correlation
from reproana.statistics import StatisticalValidator


@settings(max_examples=100)
@given(
    shift=st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    n=st.integers(min_value=5, max_value=50),
)
def test_property_cohens_d_ttest_bounds_and_registration(shift: float, n: int):
    rng = np.random.default_rng(42)
    a = rng.normal(loc=shift, scale=1.0, size=n)
    b = rng.normal(loc=0.0, scale=1.0, size=n)

    validator = StatisticalValidator()
    comp = cohens_d_ttest(a, b, source_cell=3, validator=validator)

    assert comp.test_type == "t-test"
    assert comp.source_cell == 3
    assert comp.confidence_interval[0] <= comp.effect_size <= comp.confidence_interval[1]
    assert 0.0 <= comp.p_value <= 1.0
    assert len(validator.comparisons) == 1


@settings(max_examples=100)
@given(
    slope=st.floats(min_value=-3.0, max_value=3.0, allow_nan=False, allow_infinity=False).filter(
        lambda v: abs(v) > 0.2
    ),
    n=st.integers(min_value=10, max_value=60),
)
def test_property_pearson_correlation_bounds_and_registration(slope: float, n: int):
    rng = np.random.default_rng(7)
    x = np.linspace(0.0, 10.0, n)
    y = slope * x + rng.normal(0.0, 0.5, size=n)

    validator = StatisticalValidator()
    comp = pearson_correlation(x, y, source_cell=4, validator=validator)

    assert comp.test_type == "pearson_r"
    assert -1.0 <= comp.effect_size <= 1.0
    assert comp.confidence_interval[0] <= comp.effect_size <= comp.confidence_interval[1]
    assert 0.0 <= comp.p_value <= 1.0
    assert len(validator.comparisons) == 1


def test_fit_ols_model_accuracy_and_variance_honesty():
    rng = np.random.default_rng(123)
    x = np.linspace(1.0, 20.0, 40)
    y = 2.5 * x + 3.0 + rng.normal(0.0, 1.0, size=40)

    validator = StatisticalValidator()
    res = fit_ols_model(x, y, model_name="DeliveryDelayOLS", source_cell=5, validator=validator)

    assert math.isclose(float(res.coefficients[0]), 2.5, abs_tol=0.25)
    assert math.isclose(res.intercept, 3.0, abs_tol=1.5)
    assert 0.9 <= res.r_squared <= 1.0
    assert math.isclose(res.r_squared * 100.0 + res.unexplained_pct, 100.0, abs_tol=0.2)
    assert len(validator.models) == 1
    formatted = validator.format_model_summary(res.report)
    assert "DeliveryDelayOLS" in formatted
    assert "RMSE=" in formatted
    assert "Unexplained=" in formatted


def test_helpers_raise_model_fitting_error_on_bad_inputs():
    with pytest.raises(ModelFittingError):
        cohens_d_ttest([1.0], [2.0, 3.0])

    with pytest.raises(ModelFittingError):
        pearson_correlation([1.0, 2.0, 3.0], [4.0, 5.0, 6.0])

    # Singular matrix (collinear columns)
    X_singular = np.array([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0], [4.0, 8.0]])
    y = np.array([1.0, 2.0, 3.0, 4.0])
    with pytest.raises(ModelFittingError):
        fit_ols_model(X_singular, y)


def test_notebook_runner_injects_statistical_helpers(tmp_path: Path):
    nb_path = tmp_path / "stats_nb.ipynb"
    nb_data = {
        "cells": [
            {
                "cell_type": "code",
                "metadata": {"tags": ["modeling"]},
                "outputs": [],
                "source": (
                    "import numpy as np\n"
                    "a = [10.0, 12.0, 11.0, 13.0, 12.5]\n"
                    "b = [7.0, 8.0, 7.5, 8.5, 9.0]\n"
                    "comp = cohens_d_ttest(a, b)\n"
                    "corr = pearson_correlation([1, 2, 3, 4, 5], [2, 4, 6, 8, 10])\n"
                    "ols = fit_ols_model([1, 2, 3, 4, 5], [2, 4, 6, 8, 10], model_name='LineFit')\n"
                    "record_output(comp.effect_size, identifier='d')\n"
                    "record_output(ols.rmse, identifier='rmse')\n"
                ),
            }
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    nb_path.write_text(json.dumps(nb_data), encoding="utf-8")

    cfg = NotebookConfig(
        random_seed=42,
        phases=[PhaseConfig(name="analysis", cell_tags=["modeling"], allowed_paths=[])],
        data_source_declarations={},
        expected_input_files=[],
        output_directory=tmp_path / "outputs",
    )
    runner = NotebookRunner(nb_path, cfg)
    runner.execute_all_cells()

    assert len(runner.manifest.statistical_comparisons) == 2
    assert len(runner.statistical_validator.models) == 1
    assert runner.manifest.get_output("rmse").value == 0.0
