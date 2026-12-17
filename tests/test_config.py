"""Tests for ConfigurationManager and random seed validation."""

import json
from pathlib import Path

import pytest
import yaml
from hypothesis import given, settings, strategies as st

from reproana.config import ConfigurationManager, INT32_MAX, INT32_MIN, validate_random_seed
from reproana.exceptions import ConfigurationError, InvalidRandomSeedError
from reproana.models import NotebookConfig, PhaseConfig


# ---------------------------------------------------------------------------
# Property 7: Random Seed Validation (Validates: Requirements 2.5)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(seed=st.integers(min_value=INT32_MIN, max_value=INT32_MAX))
def test_property_7_valid_random_seed(seed: int):
    """Feature: reproducible-data-analysis, Property 7: Random Seed Validation."""
    assert validate_random_seed(seed) == seed


@settings(max_examples=100)
@given(
    bad_seed=st.one_of(
        st.integers(max_value=INT32_MIN - 1),
        st.integers(min_value=INT32_MAX + 1),
        st.text(),
        st.floats(allow_nan=True, allow_infinity=True),
        st.booleans(),
        st.none(),
    )
)
def test_property_7_invalid_random_seed(bad_seed):
    """Feature: reproducible-data-analysis, Property 7: Random Seed Validation."""
    with pytest.raises(InvalidRandomSeedError) as exc_info:
        validate_random_seed(bad_seed)
    assert "32-bit signed integer" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Unit tests for ConfigurationManager
# ---------------------------------------------------------------------------


def _sample_config_dict() -> dict:
    return {
        "random_seed": 42,
        "phases": [
            {
                "name": "analysis",
                "cell_tags": ["data_loading", "modeling"],
                "allowed_paths": ["data/*.csv"],
            },
            {
                "name": "validation",
                "cell_tags": ["validation"],
                "allowed_paths": ["data/*.csv", "data/ground_truth/*"],
            },
        ],
        "data_sources": {
            "sales.csv": "real",
            "sim_synthetic.csv": "synthetic",
        },
        "expected_inputs": ["data/sales.csv"],
        "output_directory": "outputs/",
    }


def test_load_valid_yaml_config(tmp_path: Path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.safe_dump(_sample_config_dict()), encoding="utf-8")

    manager = ConfigurationManager()
    config = manager.load_config(cfg_path)

    assert config.random_seed == 42
    assert len(config.phases) == 2
    assert config.phases[0].name == "analysis"
    assert config.phases[1].name == "validation"
    assert config.data_source_declarations["sim_synthetic.csv"] == "synthetic"
    assert config.expected_input_files == [Path("data/sales.csv")]
    assert config.output_directory == Path("outputs/")


def test_load_valid_json_config(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(_sample_config_dict()), encoding="utf-8")

    manager = ConfigurationManager()
    config = manager.load_config(cfg_path)
    assert config.random_seed == 42
    assert len(config.phases) == 2


def test_load_from_notebook_metadata(tmp_path: Path):
    nb_path = tmp_path / "analysis.ipynb"
    nb_data = {
        "cells": [],
        "metadata": {"reproana": _sample_config_dict()},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    nb_path.write_text(json.dumps(nb_data), encoding="utf-8")

    manager = ConfigurationManager()
    config = manager.load_config(nb_path)
    assert config.random_seed == 42


def test_load_from_notebook_sidecar(tmp_path: Path):
    nb_path = tmp_path / "analysis.ipynb"
    nb_path.write_text(json.dumps({"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}), encoding="utf-8")
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(_sample_config_dict()), encoding="utf-8")

    manager = ConfigurationManager()
    config = manager.load_config(nb_path)
    assert config.random_seed == 42


def test_load_missing_config_raises(tmp_path: Path):
    manager = ConfigurationManager()
    with pytest.raises(ConfigurationError):
        manager.load_config(tmp_path / "nonexistent.yaml")


def test_validate_config_requires_validation_phase_for_ground_truth(tmp_path: Path):
    gt_dir = tmp_path / "data" / "ground_truth"
    gt_dir.mkdir(parents=True)

    config = NotebookConfig(
        random_seed=42,
        phases=[PhaseConfig(name="analysis", cell_tags=["modeling"], allowed_paths=["data/*.csv"])],
        data_source_declarations={},
        expected_input_files=[],
        output_directory=Path("outputs"),
    )

    manager = ConfigurationManager()
    errors = manager.validate_config(config, project_root=tmp_path)
    assert len(errors) == 1
    assert "validation" in errors[0].lower()


def test_validate_config_passes_when_validation_phase_present(tmp_path: Path):
    gt_dir = tmp_path / "data" / "ground_truth"
    gt_dir.mkdir(parents=True)

    config = NotebookConfig(
        random_seed=42,
        phases=[
            PhaseConfig(name="analysis", cell_tags=["modeling"], allowed_paths=["data/*.csv"]),
            PhaseConfig(name="validation", cell_tags=["validation"], allowed_paths=["data/ground_truth/*"]),
        ],
        data_source_declarations={},
        expected_input_files=[],
        output_directory=Path("outputs"),
    )

    manager = ConfigurationManager()
    assert manager.validate_config(config, project_root=tmp_path) == []
