"""Environment specification loading, validation, and generation."""

from __future__ import annotations

import importlib.metadata
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

from .exceptions import ConfigurationError, EnvironmentMismatchError
from .models import EnvironmentSpec, PackageMismatch


def _normalize_pkg_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _parse_python_version_tuple(version_str: str) -> Tuple[int, int, int]:
    parts = version_str.strip().split(".")
    if len(parts) < 2:
        raise ConfigurationError(f"Invalid Python version string: {version_str!r}")
    major = int(parts[0])
    minor = int(parts[1])
    patch = int(parts[2]) if len(parts) >= 3 else 0
    return (major, minor, patch)


class EnvironmentValidator:
    """Validates Python interpreter and package versions against a specification."""

    def load_specification(self, spec_path: Path) -> EnvironmentSpec:
        """Load environment spec from requirements.txt, Pipfile.lock, or environment.yml."""
        path = Path(spec_path)
        if not path.exists():
            raise ConfigurationError(f"Environment specification file not found: {path}")

        name_lower = path.name.lower()
        if name_lower == "pipfile.lock" or path.suffix.lower() == ".lock":
            return self._load_pipfile_lock(path)
        if path.suffix.lower() in {".yml", ".yaml"}:
            return self._load_environment_yml(path)
        return self._load_requirements_txt(path)

    def _load_requirements_txt(self, path: Path) -> EnvironmentSpec:
        python_version: Tuple[int, int, int] = sys.version_info[:3]
        packages: Dict[str, str] = {}

        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#"):
                match = re.match(r"#\s*Python\s+(\d+\.\d+\.\d+)", line, re.IGNORECASE)
                if match:
                    python_version = _parse_python_version_tuple(match.group(1))
                continue

            # Strip inline comments
            line = line.split("#", 1)[0].strip()
            if not line:
                continue

            if "==" not in line or any(op in line for op in (">=", "<=", "~=", "!=", ">", "<")):
                raise ConfigurationError(
                    f"Dependency '{line}' in {path} must use exact '==' version pinning."
                )

            pkg_name, version = line.split("==", 1)
            pkg_name = pkg_name.strip().split("[", 1)[0]
            version = version.strip()
            if not pkg_name or not version:
                raise ConfigurationError(f"Invalid requirement line in {path}: {raw_line!r}")
            packages[pkg_name] = version

        return EnvironmentSpec(python_version=python_version, packages=packages)

    def _load_pipfile_lock(self, path: Path) -> EnvironmentSpec:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigurationError(f"Failed to parse Pipfile.lock {path}: {exc}") from exc

        py_ver_str = (
            data.get("_meta", {}).get("requires", {}).get("python_version")
        )
        python_version = (
            _parse_python_version_tuple(py_ver_str)
            if py_ver_str
            else sys.version_info[:3]
        )

        packages: Dict[str, str] = {}
        for section in ("default", "develop"):
            for pkg_name, info in data.get(section, {}).items():
                if isinstance(info, dict) and "version" in info:
                    ver = info["version"]
                    if not ver.startswith("=="):
                        raise ConfigurationError(
                            f"Dependency '{pkg_name}' in {path} must use exact '==' pinning."
                        )
                    packages[pkg_name] = ver[2:]

        return EnvironmentSpec(python_version=python_version, packages=packages)

    def _load_environment_yml(self, path: Path) -> EnvironmentSpec:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigurationError(f"Failed to parse environment.yml {path}: {exc}") from exc

        if not isinstance(data, dict):
            raise ConfigurationError(f"Invalid environment.yml format in {path}")

        python_version = sys.version_info[:3]
        packages: Dict[str, str] = {}

        for dep in data.get("dependencies", []):
            if isinstance(dep, str):
                if dep.startswith("python="):
                    ver = dep.split("=", 1)[1].lstrip("=")
                    python_version = _parse_python_version_tuple(ver)
                elif "==" in dep:
                    pkg, ver = dep.split("==", 1)
                    packages[pkg.strip()] = ver.strip()
                elif "=" in dep and not any(op in dep for op in (">=", "<=", ">", "<")):
                    pkg, ver = dep.split("=", 1)
                    packages[pkg.strip()] = ver.strip()
                else:
                    raise ConfigurationError(
                        f"Dependency '{dep}' in {path} must use exact version pinning."
                    )
            elif isinstance(dep, dict) and "pip" in dep:
                for pip_dep in dep["pip"]:
                    if "==" not in pip_dep or any(
                        op in pip_dep for op in (">=", "<=", "~=", "!=", ">", "<")
                    ):
                        raise ConfigurationError(
                            f"Pip dependency '{pip_dep}' in {path} must use exact '==' pinning."
                        )
                    pkg, ver = pip_dep.split("==", 1)
                    packages[pkg.strip()] = ver.strip()

        return EnvironmentSpec(python_version=python_version, packages=packages)

    def _get_installed_version(self, package_name: str) -> Optional[str]:
        """Return the installed version of a package, or None if not installed."""
        try:
            return importlib.metadata.version(package_name)
        except importlib.metadata.PackageNotFoundError:
            normalized_target = _normalize_pkg_name(package_name)
            for dist in importlib.metadata.distributions():
                dist_name = dist.metadata.get("Name")
                if dist_name and _normalize_pkg_name(dist_name) == normalized_target:
                    return dist.version
            return None

    def _get_current_python_version(self) -> Tuple[int, int, int]:
        return sys.version_info[:3]

    def validate_environment(self, spec: EnvironmentSpec) -> List[PackageMismatch]:
        """Check current Python and package versions against spec. Returns mismatches."""
        mismatches: List[PackageMismatch] = []

        current_py = self._get_current_python_version()
        if current_py != spec.python_version:
            mismatches.append(
                PackageMismatch(
                    package_name="python",
                    expected_version=".".join(map(str, spec.python_version)),
                    actual_version=".".join(map(str, current_py)),
                )
            )

        for pkg_name, expected_version in spec.packages.items():
            actual_version = self._get_installed_version(pkg_name)
            if actual_version != expected_version:
                mismatches.append(
                    PackageMismatch(
                        package_name=pkg_name,
                        expected_version=expected_version,
                        actual_version=actual_version,
                    )
                )

        return mismatches

    def assert_valid_environment(self, spec: EnvironmentSpec) -> None:
        """Raise EnvironmentMismatchError if any packages or Python version mismatch."""
        mismatches = self.validate_environment(spec)
        if mismatches:
            lines = [
                f"{m.package_name}: expected {m.expected_version}, found {m.actual_version or 'not installed'}"
                for m in mismatches
            ]
            raise EnvironmentMismatchError(
                "Environment validation failed. Mismatched packages:\n" + "\n".join(lines)
            )

    def generate_specification(self, output_path: Optional[Path] = None) -> str:
        """Export current Python version and installed packages with exact '==' pins."""
        py_ver = ".".join(map(str, self._get_current_python_version()))
        lines = [f"# Python {py_ver}"]

        seen: Dict[str, str] = {}
        for dist in importlib.metadata.distributions():
            name = dist.metadata.get("Name")
            if name and dist.version:
                seen[name] = dist.version

        for name in sorted(seen.keys(), key=str.lower):
            lines.append(f"{name}=={seen[name]}")

        content = "\n".join(lines) + "\n"
        if output_path is not None:
            Path(output_path).write_text(content, encoding="utf-8")
        return content
