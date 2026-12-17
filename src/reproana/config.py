"""Configuration manager for loading and validating notebook workflow configs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from .exceptions import ConfigurationError, InvalidRandomSeedError
from .models import NotebookConfig, PhaseConfig

INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1


def validate_random_seed(seed: Any) -> int:
    """Validate that seed is a 32-bit signed integer (excluding booleans)."""
    if seed is None or isinstance(seed, bool) or not isinstance(seed, int):
        raise InvalidRandomSeedError(
            f"Random seed must be a 32-bit signed integer in range [{INT32_MIN}, {INT32_MAX}]. "
            f"Found: {seed!r}."
        )
    if not (INT32_MIN <= seed <= INT32_MAX):
        raise InvalidRandomSeedError(
            f"Random seed must be a 32-bit signed integer in range [{INT32_MIN}, {INT32_MAX}]. "
            f"Found: {seed}."
        )
    return seed


class ConfigurationManager:
    """Loads, parses, and validates notebook workflow configurations."""

    def load_config(self, config_or_notebook_path: Path) -> NotebookConfig:
        """Load configuration from a YAML/JSON file or notebook metadata/sidecar."""
        path = Path(config_or_notebook_path)
        if not path.exists():
            raise ConfigurationError(f"Configuration file not found: {path}")

        suffix = path.suffix.lower()
        if suffix in {".yaml", ".yml"}:
            raw = self._load_yaml(path)
        elif suffix == ".json":
            raw = self._load_json(path)
        elif suffix == ".ipynb":
            raw = self._load_from_notebook(path)
        else:
            raise ConfigurationError(
                f"Unsupported configuration file format '{suffix}' for {path}. "
                "Expected .yaml, .yml, .json, or .ipynb."
            )

        if not isinstance(raw, dict):
            raise ConfigurationError(f"Configuration in {path} must be a mapping/object.")

        return self._parse_config_dict(raw)

    def _load_yaml(self, path: Path) -> Any:
        try:
            with path.open("r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise ConfigurationError(f"Failed to parse YAML config {path}: {exc}") from exc

    def _load_json(self, path: Path) -> Any:
        try:
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError as exc:
            raise ConfigurationError(f"Failed to parse JSON config {path}: {exc}") from exc

    def _load_from_notebook(self, notebook_path: Path) -> Dict[str, Any]:
        nb_data = self._load_json(notebook_path)
        metadata = nb_data.get("metadata", {}) if isinstance(nb_data, dict) else {}
        if isinstance(metadata, dict):
            if "reproana" in metadata and isinstance(metadata["reproana"], dict):
                return metadata["reproana"]
            if "config" in metadata and isinstance(metadata["config"], dict):
                return metadata["config"]

        # Fall back to sidecar config file in the same directory
        for candidate_name in ("config.yaml", "config.yml", "config.json"):
            candidate = notebook_path.parent / candidate_name
            if candidate.exists():
                return (
                    self._load_yaml(candidate)
                    if candidate.suffix.lower() in {".yaml", ".yml"}
                    else self._load_json(candidate)
                )

        raise ConfigurationError(
            f"No 'reproana' metadata section or sidecar config file found for {notebook_path}."
        )

    def _parse_config_dict(self, raw: Dict[str, Any]) -> NotebookConfig:
        seed = validate_random_seed(raw.get("random_seed"))

        raw_phases = raw.get("phases", [])
        if not isinstance(raw_phases, list):
            raise ConfigurationError("'phases' must be a list of phase definitions.")

        phases: List[PhaseConfig] = []
        for idx, item in enumerate(raw_phases):
            if not isinstance(item, dict):
                raise ConfigurationError(f"Phase at index {idx} must be a mapping.")
            name = item.get("name")
            if not name or not isinstance(name, str):
                raise ConfigurationError(f"Phase at index {idx} is missing a valid 'name'.")
            cell_tags = item.get("cell_tags", [])
            allowed_paths = item.get("allowed_paths", [])
            if not isinstance(cell_tags, list) or not all(isinstance(t, str) for t in cell_tags):
                raise ConfigurationError(f"Phase '{name}' 'cell_tags' must be a list of strings.")
            if not isinstance(allowed_paths, list) or not all(isinstance(p, str) for p in allowed_paths):
                raise ConfigurationError(f"Phase '{name}' 'allowed_paths' must be a list of strings.")
            phases.append(PhaseConfig(name=name, cell_tags=cell_tags, allowed_paths=allowed_paths))

        data_sources = raw.get("data_sources", raw.get("data_source_declarations", {}))
        if data_sources is None:
            data_sources = {}
        if not isinstance(data_sources, dict):
            raise ConfigurationError("'data_sources' must be a mapping of dataset name to source type.")

        raw_inputs = raw.get("expected_inputs", raw.get("expected_input_files", []))
        if raw_inputs is None:
            raw_inputs = []
        if not isinstance(raw_inputs, list):
            raise ConfigurationError("'expected_inputs' must be a list of file paths.")
        expected_input_files = [Path(p) for p in raw_inputs]

        output_dir_raw = raw.get("output_directory", "outputs")
        if not isinstance(output_dir_raw, str) or not output_dir_raw.strip():
            raise ConfigurationError("'output_directory' must be a non-empty path string.")

        return NotebookConfig(
            random_seed=seed,
            phases=phases,
            data_source_declarations={str(k): str(v) for k, v in data_sources.items()},
            expected_input_files=expected_input_files,
            output_directory=Path(output_dir_raw),
        )

    def validate_config(
        self,
        config: NotebookConfig,
        project_root: Optional[Path] = None,
    ) -> List[str]:
        """Validate configuration structure and return a list of error messages."""
        errors: List[str] = []

        try:
            validate_random_seed(config.random_seed)
        except InvalidRandomSeedError as exc:
            errors.append(str(exc))

        if not config.phases:
            errors.append("Configuration must define at least one execution phase.")
        else:
            seen_names = set()
            for phase in config.phases:
                if not phase.name or not phase.name.strip():
                    errors.append("Phase name cannot be empty.")
                elif phase.name in seen_names:
                    errors.append(f"Duplicate phase name: '{phase.name}'.")
                seen_names.add(phase.name)

        if not str(config.output_directory).strip():
            errors.append("Configuration 'output_directory' cannot be empty.")

        # Requirement 7.5: If ground_truth directories/paths exist, at least one phase must be 'validation'
        has_ground_truth = self._project_has_ground_truth(config, project_root)
        if has_ground_truth:
            has_validation_phase = any(p.name.lower() == "validation" for p in config.phases)
            if not has_validation_phase:
                errors.append(
                    "Ground truth directories or paths detected, but no 'validation' phase "
                    "is defined in configuration."
                )

        return errors

    def _project_has_ground_truth(
        self, config: NotebookConfig, project_root: Optional[Path]
    ) -> bool:
        for p in config.expected_input_files:
            if "ground_truth" in str(p).lower():
                return True
        for phase in config.phases:
            for allowed in phase.allowed_paths:
                if "ground_truth" in allowed.lower():
                    return True
        if project_root is not None and project_root.exists():
            for entry in project_root.rglob("*"):
                if "ground_truth" in entry.name.lower():
                    return True
        return False
