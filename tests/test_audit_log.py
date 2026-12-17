"""Tests for ExecutionAuditLog."""

import json
from pathlib import Path

from hypothesis import given, settings, strategies as st

from reproana.audit_log import ExecutionAuditLog


def test_audit_log_valid_chain_and_tamper_detection(tmp_path: Path):
    log_path = tmp_path / "audit.log"
    audit = ExecutionAuditLog(log_path)

    audit.log_event("execution_start", {"notebook": "analysis.ipynb", "seed": 42})
    audit.log_event("file_access", {"path": "data/sales.csv", "allowed": True})
    audit.log_event("execution_end", {"status": "success"})

    assert audit.verify_integrity() is True
    assert len(audit.read_entries()) == 3

    # Tamper with second entry
    lines = log_path.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[1])
    tampered["details"]["allowed"] = False
    lines[1] = json.dumps(tampered)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert audit.verify_integrity() is False


def test_audit_log_append_only_across_instances(tmp_path: Path):
    log_path = tmp_path / "audit.log"
    audit1 = ExecutionAuditLog(log_path)
    audit1.log_event("first", {"step": 1})

    audit2 = ExecutionAuditLog(log_path)
    audit2.log_event("second", {"step": 2})

    assert audit2.verify_integrity() is True
    assert len(audit2.read_entries()) == 2


# ---------------------------------------------------------------------------
# Property 27: Parameter Change Tracking (Validates: Requirements 9.4, 9.5)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    param=st.text(alphabet="abcdefghijklmnopqrstuvwxyz_", min_size=2, max_size=15),
    old_val=st.integers(min_value=-100, max_value=100),
    new_val=st.integers(min_value=-100, max_value=100),
    after_init=st.booleans(),
)
def test_property_27_parameter_change_tracking(tmp_path_factory, param, old_val, new_val, after_init):
    """Feature: reproducible-data-analysis, Property 27: Parameter Change Tracking."""
    tmp_dir = tmp_path_factory.mktemp("audit")
    audit = ExecutionAuditLog(tmp_dir / "audit.log")

    entry = audit.log_parameter_change(
        parameter_name=param,
        old_value=old_val,
        new_value=new_val,
        outcome="updated",
        after_initial_execution=after_init,
    )

    assert entry.event_type == "parameter_change"
    assert entry.details["parameter_name"] == param
    assert entry.details["old_value"] == old_val
    assert entry.details["new_value"] == new_val
    assert audit.reparameterized is after_init
    assert audit.verify_integrity() is True
