"""Tests for NotebookRunner."""

import json
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from reproana.exceptions import DataFileNotFoundError
from reproana.models import NotebookConfig, PhaseConfig
from reproana.runner import NotebookRunner


def _write_notebook(path: Path, code_cells: list[tuple[str, list[str]]]) -> Path:
    cells = [
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {"tags": tags},
            "outputs": [],
            "source": src,
        }
        for src, tags in code_cells
    ]
    nb = {"cells": cells, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
    path.write_text(json.dumps(nb), encoding="utf-8")
    return path


def _make_config(seed: int = 42, expected_inputs: list[Path] | None = None) -> NotebookConfig:
    return NotebookConfig(
        random_seed=seed,
        phases=[
            PhaseConfig(name="analysis", cell_tags=["modeling"], allowed_paths=["data/*.csv"]),
            PhaseConfig(name="validation", cell_tags=["validation"], allowed_paths=["data/ground_truth/*"]),
        ],
        data_source_declarations={},
        expected_input_files=expected_inputs or [],
        output_directory=Path("outputs"),
    )


# ---------------------------------------------------------------------------
# Property 1 & 6: Deterministic Re-execution & Random Seed Application
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(seed=st.integers(min_value=-(2**31), max_value=2**31 - 1))
def test_property_1_and_6_deterministic_reexecution_and_seed(tmp_path_factory, seed: int):
    """Feature: reproducible-data-analysis, Property 1 & 6: Deterministic Re-execution & Seed."""
    tmp_dir = tmp_path_factory.mktemp("runner_det")
    nb_path = _write_notebook(
        tmp_dir / "analysis.ipynb",
        [
            ("import random\nimport numpy as np\na = random.random()", ["modeling"]),
            ("b = float(np.random.rand())\nrecord_output(a, identifier='py_rand')\nrecord_output(b, identifier='np_rand')", ["modeling"]),
        ],
    )
    cfg = _make_config(seed=seed)

    runner1 = NotebookRunner(nb_path, cfg)
    runner1.execute_all_cells()
    runner2 = NotebookRunner(nb_path, cfg)
    runner2.execute_all_cells()

    assert runner1.manifest.get_output("py_rand").value == runner2.manifest.get_output("py_rand").value
    assert runner1.manifest.get_output("np_rand").value == runner2.manifest.get_output("np_rand").value


# ---------------------------------------------------------------------------
# Property 2: Sequential Cell Execution (Validates: Requirements 1.4)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(n_cells=st.integers(min_value=1, max_value=15))
def test_property_2_sequential_cell_execution(tmp_path_factory, n_cells: int):
    """Feature: reproducible-data-analysis, Property 2: Sequential Cell Execution."""
    tmp_dir = tmp_path_factory.mktemp("runner_seq")
    cells = [("order = []", ["modeling"])]
    for i in range(1, n_cells + 1):
        cells.append((f"order.append({i})", ["modeling"]))
    cells.append(("record_output(order, identifier='exec_order')", ["modeling"]))

    nb_path = _write_notebook(tmp_dir / "seq.ipynb", cells)
    runner = NotebookRunner(nb_path, _make_config())
    records = runner.execute_all_cells()

    assert [r.cell_number for r in records] == list(range(1, len(cells) + 1))
    assert runner.manifest.get_output("exec_order").value == list(range(1, n_cells + 1))


# ---------------------------------------------------------------------------
# Property 3: Missing Input Detection (Validates: Requirements 1.5)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    missing_names=st.lists(
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=10).map(lambda s: f"{s}.csv"),
        min_size=1,
        max_size=5,
        unique=True,
    )
)
def test_property_3_missing_input_detection(tmp_path_factory, missing_names: list[str]):
    """Feature: reproducible-data-analysis, Property 3: Missing Input Detection."""
    tmp_dir = tmp_path_factory.mktemp("runner_missing")
    nb_path = _write_notebook(tmp_dir / "analysis.ipynb", [("x = 1", ["modeling"])])
    missing_paths = [tmp_dir / name for name in missing_names]
    runner = NotebookRunner(nb_path, _make_config(expected_inputs=missing_paths))

    with pytest.raises(DataFileNotFoundError) as exc_info:
        runner.execute_all_cells()
    msg = str(exc_info.value)
    for name in missing_names:
        assert name in msg
