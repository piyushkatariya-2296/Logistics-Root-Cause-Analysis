"""Tests for OutputManifest."""

import json
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from reproana.exceptions import ManifestIntegrityError
from reproana.manifest import OutputManifest


# ---------------------------------------------------------------------------
# Property 8 & 25: Output Traceability & Integrity (Req 3.1, 3.2, 3.5, 3.6, 9.1, 9.2)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    items=st.lists(
        st.tuples(
            st.one_of(
                st.integers(min_value=-10000, max_value=10000),
                st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
            ),
            st.lists(st.integers(min_value=1, max_value=50), min_size=1, max_size=5),
        ),
        min_size=1,
        max_size=10,
    )
)
def test_property_8_and_25_output_traceability_and_integrity(tmp_path_factory, items):
    """Feature: reproducible-data-analysis, Property 8 & 25: Output Traceability & Integrity."""
    tmp_dir = tmp_path_factory.mktemp("manifest")
    manifest = OutputManifest(notebook_path="analysis.ipynb", random_seed=42)

    recorded_ids = []
    for value, cells in items:
        out_id = manifest.record_output(value=value, source_cells=cells)
        recorded_ids.append(out_id)
        entry = manifest.get_output(out_id)
        assert entry.source_cells == cells
        assert len(entry.computation_hash) == 64

    manifest_path = tmp_dir / "manifest.json"
    manifest.save_manifest(manifest_path)
    assert manifest_path.exists()

    loaded = OutputManifest()
    loaded.load_manifest(manifest_path)
    assert len(loaded.outputs) == len(items)
    assert loaded.manifest_hash == manifest.compute_manifest_hash()
    for out_id, (value, cells) in zip(recorded_ids, items):
        entry = loaded.get_output(out_id)
        assert entry.value == value
        assert entry.source_cells == cells


def test_tampered_manifest_raises_integrity_error(tmp_path: Path):
    manifest = OutputManifest(notebook_path="analysis.ipynb", random_seed=42)
    manifest.record_output(123.45, source_cells=[2])
    path = tmp_path / "manifest.json"
    manifest.save_manifest(path)

    data = json.loads(path.read_text(encoding="utf-8"))
    data["outputs"][0]["value"] = 999.99
    path.write_text(json.dumps(data), encoding="utf-8")

    loaded = OutputManifest()
    with pytest.raises(ManifestIntegrityError):
        loaded.load_manifest(path)


def test_expected_range_records_deviation():
    manifest = OutputManifest()
    out_id = manifest.record_output(0.95, source_cells=[4], expected_range=(0.1, 0.5))
    assert out_id == "out_001"
    assert len(manifest.deviations) == 1
    assert "outside pre-registered expected range" in manifest.deviations[0]["notation"]
