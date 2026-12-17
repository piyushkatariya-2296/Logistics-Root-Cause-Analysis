"""Tests for AccessControlLayer (ground truth isolation and audit logging)."""

from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from reproana.access_control import AccessControlLayer
from reproana.exceptions import FileAccessError
from reproana.models import NotebookConfig, PhaseConfig


def _make_config() -> NotebookConfig:
    return NotebookConfig(
        random_seed=42,
        phases=[
            PhaseConfig(name="analysis", cell_tags=["data_loading", "modeling"], allowed_paths=["data/*.csv"]),
            PhaseConfig(name="modeling", cell_tags=["modeling"], allowed_paths=["data/*.csv"]),
            PhaseConfig(name="validation", cell_tags=["validation"], allowed_paths=["data/ground_truth/*"]),
        ],
        data_source_declarations={},
        expected_input_files=[],
        output_directory=Path("outputs"),
    )


_gt_variants = st.sampled_from(["ground_truth", "Ground_Truth", "GROUND_TRUTH", "gRoUnD_tRuTh"])
_safe_names = st.text(
    alphabet=st.characters(whitelist_categories=("Ll", "Nd"), whitelist_characters="_-"),
    min_size=1,
    max_size=12,
)


# ---------------------------------------------------------------------------
# Property 18: Ground Truth Access Control (Validates: Requirements 7.1, 7.3)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    prefix=_safe_names,
    gt=_gt_variants,
    suffix=_safe_names,
    phase=st.sampled_from(["analysis", "modeling"]),
)
def test_property_18_ground_truth_access_control(prefix: str, gt: str, suffix: str, phase: str):
    """Feature: reproducible-data-analysis, Property 18: Ground Truth Access Control."""
    acl = AccessControlLayer(_make_config())
    acl.set_current_phase(phase, cell_tag="modeling", cell_id="cell_1")
    target = Path(f"{prefix}/{gt}/{suffix}.csv")

    with pytest.raises(FileAccessError) as exc_info:
        acl.open(target)
    assert "Ground truth access denied outside validation phase" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Property 19: Validation Phase Ground Truth Access (Validates: Requirements 7.2)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(gt=_gt_variants, suffix=_safe_names)
def test_property_19_validation_phase_ground_truth_access(gt: str, suffix: str):
    """Feature: reproducible-data-analysis, Property 19: Validation Phase Ground Truth Access."""
    acl = AccessControlLayer(_make_config())
    acl.set_current_phase("validation", cell_tag="validation", cell_id="cell_val")
    target = Path(f"data/{gt}/{suffix}.csv")
    assert acl.check_access(target) is True


# ---------------------------------------------------------------------------
# Property 21: File Access Audit Logging (Validates: Requirements 7.6)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    filename=_safe_names,
    phase=st.sampled_from(["analysis", "validation"]),
    is_gt=st.booleans(),
)
def test_property_21_file_access_audit_logging(tmp_path_factory, filename: str, phase: str, is_gt: bool):
    """Feature: reproducible-data-analysis, Property 21: File Access Audit Logging."""
    tmp_dir = tmp_path_factory.mktemp("acl")
    acl = AccessControlLayer(_make_config())
    cell_tag = "validation" if phase == "validation" else "modeling"
    acl.set_current_phase(phase, cell_tag=cell_tag, cell_id="cell_42")

    if is_gt:
        target = tmp_dir / "ground_truth" / f"{filename}.txt"
    else:
        target = tmp_dir / f"{filename}.txt"
        target.write_text("ok", encoding="utf-8")

    if is_gt and phase != "validation":
        with pytest.raises(FileAccessError):
            acl.open(target)
        expected_allowed = False
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("ok", encoding="utf-8")
        with acl.open(target, "r") as f:
            assert f.read() == "ok"
        expected_allowed = True

    assert len(acl.access_log) == 1
    entry = acl.access_log[0]
    assert entry["path"] == str(target)
    assert entry["cell_id"] == "cell_42"
    assert entry["phase"] == phase
    assert entry["allowed"] is expected_allowed
    assert "timestamp" in entry


def test_enforce_context_manager_blocks_builtin_open(tmp_path: Path):
    gt_file = tmp_path / "ground_truth" / "labels.csv"
    gt_file.parent.mkdir()
    gt_file.write_text("a,b\n1,2\n", encoding="utf-8")

    acl = AccessControlLayer(_make_config())
    acl.set_current_phase("analysis", cell_tag="modeling", cell_id="cell_3")

    with acl.enforce():
        with pytest.raises(FileAccessError):
            open(gt_file, "r", encoding="utf-8")
