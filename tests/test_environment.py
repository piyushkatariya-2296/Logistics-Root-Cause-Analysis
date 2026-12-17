"""Tests for EnvironmentValidator."""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest
import yaml
from hypothesis import given, settings, strategies as st

from reproana.environment import EnvironmentValidator
from reproana.exceptions import ConfigurationError, EnvironmentMismatchError
from reproana.models import EnvironmentSpec


_pkg_names = st.text(
    alphabet=st.characters(whitelist_categories=("Ll", "Nd"), whitelist_characters="-"),
    min_size=2,
    max_size=15,
).filter(lambda s: s[0].isalpha() and not s.endswith("-") and "--" not in s)

_versions = st.tuples(
    st.integers(0, 10), st.integers(0, 20), st.integers(0, 50)
).map(lambda t: f"{t[0]}.{t[1]}.{t[2]}")


# ---------------------------------------------------------------------------
# Property 31: Environment Validation (Validates: Requirements 10.5, 10.6)
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    expected=st.dictionaries(_pkg_names, _versions, min_size=1, max_size=8),
    actual=st.dictionaries(_pkg_names, _versions, min_size=0, max_size=8),
)
def test_property_31_environment_validation(expected, actual):
    """Feature: reproducible-data-analysis, Property 31: Environment Validation."""
    validator = EnvironmentValidator()
    spec = EnvironmentSpec(python_version=sys.version_info[:3], packages=expected)

    with mock.patch.object(
        validator, "_get_installed_version", side_effect=lambda p: actual.get(p)
    ):
        mismatches = validator.validate_environment(spec)

    expected_mismatches = {
        pkg for pkg, ver in expected.items() if actual.get(pkg) != ver
    }
    assert {m.package_name for m in mismatches} == expected_mismatches
    for m in mismatches:
        assert m.expected_version == expected[m.package_name]
        assert m.actual_version == actual.get(m.package_name)


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------


def test_load_requirements_txt_and_reject_ranges(tmp_path: Path):
    req = tmp_path / "requirements.txt"
    req.write_text("# Python 3.11.9\nnumpy==2.4.6\npandas==3.0.3\n", encoding="utf-8")

    validator = EnvironmentValidator()
    spec = validator.load_specification(req)
    assert spec.python_version == (3, 11, 9)
    assert spec.packages == {"numpy": "2.4.6", "pandas": "3.0.3"}

    bad_req = tmp_path / "bad_requirements.txt"
    bad_req.write_text("numpy>=1.24.0\n", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        validator.load_specification(bad_req)


def test_load_pipfile_lock(tmp_path: Path):
    lock = tmp_path / "Pipfile.lock"
    lock.write_text(
        json.dumps(
            {
                "_meta": {"requires": {"python_version": "3.11.9"}},
                "default": {"numpy": {"version": "==2.4.6"}},
                "develop": {"pytest": {"version": "==7.4.4"}},
            }
        ),
        encoding="utf-8",
    )
    validator = EnvironmentValidator()
    spec = validator.load_specification(lock)
    assert spec.python_version == (3, 11, 9)
    assert spec.packages == {"numpy": "2.4.6", "pytest": "7.4.4"}


def test_load_environment_yml(tmp_path: Path):
    yml = tmp_path / "environment.yml"
    yml.write_text(
        yaml.safe_dump(
            {
                "name": "repro",
                "dependencies": [
                    "python=3.11.9",
                    "numpy=2.4.6",
                    {"pip": ["pytest==7.4.4"]},
                ],
            }
        ),
        encoding="utf-8",
    )
    validator = EnvironmentValidator()
    spec = validator.load_specification(yml)
    assert spec.python_version == (3, 11, 9)
    assert spec.packages == {"numpy": "2.4.6", "pytest": "7.4.4"}


def test_assert_valid_environment_raises_with_details():
    validator = EnvironmentValidator()
    spec = EnvironmentSpec(python_version=(3, 99, 0), packages={"nonexistent-pkg-xyz": "1.0.0"})
    with pytest.raises(EnvironmentMismatchError) as exc_info:
        validator.assert_valid_environment(spec)
    msg = str(exc_info.value)
    assert "python: expected 3.99.0" in msg
    assert "nonexistent-pkg-xyz: expected 1.0.0, found not installed" in msg


def test_generate_specification_and_validate_self(tmp_path: Path):
    validator = EnvironmentValidator()
    out = tmp_path / "requirements.txt"
    content = validator.generate_specification(out)
    assert out.exists()
    assert f"# Python {sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}" in content

    spec = validator.load_specification(out)
    assert validator.validate_environment(spec) == []
