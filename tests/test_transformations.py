"""Tests for TransformationLogger."""

import pandas as pd
import pytest
from hypothesis import given, settings, strategies as st

from reproana.transformations import TransformationLogger


_op_strategy = st.lists(
    st.tuples(
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz_", min_size=3, max_size=12),
        st.sampled_from(["join", "cleaning"]),
        st.integers(min_value=0, max_value=500),
        st.integers(min_value=0, max_value=500),
        st.booleans(),
    ),
    min_size=1,
    max_size=15,
)


# ---------------------------------------------------------------------------
# Property 11 & 12: Transformation Tracking & Summary (Req 4.1-4.7)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(ops=_op_strategy)
def test_property_11_and_12_transformation_tracking_and_summary(ops):
    """Feature: reproducible-data-analysis, Property 11 & 12: Transformation Tracking & Summary."""
    logger = TransformationLogger()

    for name, op_type, n_before, n_after, should_succeed in ops:
        df = pd.DataFrame({"x": range(n_before)})
        if op_type == "join":
            decorator = logger.track_join(name)
        else:
            decorator = logger.track_cleaning(name)

        @decorator
        def _run(frame: pd.DataFrame, target=n_after, ok=should_succeed) -> pd.DataFrame:
            if not ok:
                raise RuntimeError("simulated failure")
            return pd.DataFrame({"x": range(target)})

        if should_succeed:
            out = _run(df)
            assert len(out) == n_after
        else:
            with pytest.raises(RuntimeError):
                _run(df)

    summary = logger.get_summary_table()
    assert len(summary) == len(ops)
    for i, (name, op_type, n_before, n_after, should_succeed) in enumerate(ops):
        row = summary.iloc[i]
        assert row["operation_name"] == name
        assert row["type"] == op_type
        assert row["rows_before"] == n_before
        assert row["rows_before"] >= 0
        assert row["rows_after"] >= 0
        if should_succeed:
            assert row["rows_after"] == n_after
            assert row["net_change"] == n_after - n_before
            assert row["status"] == "Success"
        else:
            assert row["rows_after"] == n_before
            assert row["net_change"] == 0
            assert row["status"] == "Error"
            assert "simulated failure" in str(row["error_message"])
