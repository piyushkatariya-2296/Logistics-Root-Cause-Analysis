"""Tests for ReportGenerator and MemoGenerator."""

import json
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from reproana.exceptions import TraceabilityViolationError
from reproana.manifest import OutputManifest
from reproana.models import NotebookConfig, PhaseConfig
from reproana.reporting import MemoGenerator, ReportGenerator, classify_datasets


def _make_config(data_sources: dict[str, str] | None = None) -> NotebookConfig:
    return NotebookConfig(
        random_seed=42,
        phases=[PhaseConfig(name="analysis", cell_tags=["modeling"], allowed_paths=["data/*.csv"])],
        data_source_declarations=data_sources or {"sales.csv": "real"},
        expected_input_files=[],
        output_directory=Path("outputs"),
    )


# ---------------------------------------------------------------------------
# Property 9: Manual Value Insertion Rejection (Validates: Requirements 3.3, 3.4)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(manual_num=st.integers(min_value=10, max_value=99999))
def test_property_9_manual_value_insertion_rejection(tmp_path_factory, manual_num: int):
    """Feature: reproducible-data-analysis, Property 9: Manual Value Insertion Rejection."""
    tmp_dir = tmp_path_factory.mktemp("rep_manual")
    manifest = OutputManifest()
    manifest.record_output(1.234, source_cells=[1], identifier="metric")

    tpl = tmp_dir / "template.md"
    tpl.write_text(f"# Summary\n\nObserved metric: {{{{ outputs.metric }}}}\nManual value: {manual_num}\n", encoding="utf-8")

    cfg = _make_config()
    with pytest.raises(TraceabilityViolationError):
        ReportGenerator(manifest, cfg).generate_report(tpl, tmp_dir / "report.md")

    with pytest.raises(TraceabilityViolationError):
        MemoGenerator(manifest, cfg).generate_memo(tpl, tmp_dir / "memo.md")


# ---------------------------------------------------------------------------
# Property 22, 23, 24: Synthetic Data Classification & Disclosure
# ---------------------------------------------------------------------------


def test_property_22_and_23_and_24_synthetic_disclosure(tmp_path: Path):
    cfg = _make_config(
        {
            "orders_synthetic.csv": "synthetic",
            "actual_deliveries.csv": "real",
        }
    )
    synth, real = classify_datasets(cfg)
    assert synth == ["orders_synthetic.csv"]
    assert real == ["actual_deliveries.csv"]

    manifest = OutputManifest()
    manifest.record_output(42.5, source_cells=[2], identifier="mean_delay")

    tpl = tmp_path / "tpl.md"
    tpl.write_text("# Report\n\n{{ disclosure }}\n\nMean delay: {{ traceable_outputs.mean_delay }}\n", encoding="utf-8")

    out_report = tmp_path / "report.md"
    rendered = ReportGenerator(manifest, cfg).generate_report(tpl, out_report)

    assert "This analysis uses synthetic data generated for" in rendered
    assert "orders_synthetic.csv" in rendered
    assert "actual_deliveries.csv" in rendered
    assert "[cell 2]" in rendered
    assert rendered.index("This analysis uses synthetic data") < rendered.index("Mean delay")


def test_property_10_document_staleness_detection(tmp_path: Path):
    nb_path = tmp_path / "analysis.ipynb"
    nb_data = {
        "cells": [
            {"cell_type": "code", "source": "x = 10\nrecord_output(x, identifier='x')", "metadata": {"tags": ["modeling"]}, "outputs": []}
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    nb_path.write_text(json.dumps(nb_data), encoding="utf-8")

    manifest = OutputManifest()
    manifest.record_output(10, source_cells=[1], identifier="x")

    tpl = tmp_path / "tpl.md"
    tpl.write_text("# Report\n\nValue: {{ traceable_outputs.x }}\n", encoding="utf-8")
    out_path = tmp_path / "report.md"

    gen = ReportGenerator(manifest, _make_config())
    gen.generate_report(tpl, out_path, notebook_path=nb_path)
    assert gen.is_document_stale(out_path, nb_path) is False

    # Modify referenced cell
    nb_data["cells"][0]["source"] = "x = 999\nrecord_output(x, identifier='x')"
    nb_path.write_text(json.dumps(nb_data), encoding="utf-8")
    assert gen.is_document_stale(out_path, nb_path) is True


def test_property_26_manifest_completeness_in_reports(tmp_path: Path):
    manifest = OutputManifest()
    manifest.record_output(111, source_cells=[1], identifier="first")
    manifest.record_output(222, source_cells=[2], identifier="second")

    tpl = tmp_path / "tpl.md"
    tpl.write_text("# Report\n\nFirst only: {{ traceable_outputs.first }}\n", encoding="utf-8")
    out_path = tmp_path / "report.md"

    rendered = ReportGenerator(manifest, _make_config()).generate_report(tpl, out_path)
    assert "111" in rendered
    assert "222" in rendered
    assert "[cell 2]" in rendered
