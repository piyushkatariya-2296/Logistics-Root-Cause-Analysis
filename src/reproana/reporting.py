"""Report and Memo generators with strict output traceability and synthetic data disclosure."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from jinja2 import Environment, StrictUndefined

from .exceptions import StaleDocumentError, StatisticalReportingError, TraceabilityViolationError
from .manifest import OutputManifest
from .models import NotebookConfig
from .statistics import StatisticalValidator

_JINJA_TAG_RE = re.compile(r"(\{\{.*?\}\}|\{%.*?%\})", re.DOTALL)
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?)(?![A-Za-z0-9_])")


def classify_datasets(config: NotebookConfig) -> Tuple[List[str], List[str]]:
    """Classify datasets into (synthetic_datasets, real_datasets)."""
    synthetic: List[str] = []
    real: List[str] = []

    seen = set()
    candidates = list(config.data_source_declarations.keys()) + [
        p.name for p in config.expected_input_files
    ]

    for name in candidates:
        if name in seen:
            continue
        seen.add(name)
        declared = config.data_source_declarations.get(name, "").lower()
        name_lower = name.lower()
        is_synth = (
            declared == "synthetic"
            or fnmatch.fnmatch(name_lower, "*_synthetic.*")
            or fnmatch.fnmatch(name_lower, "*_simulated.*")
        )
        if is_synth:
            synthetic.append(name)
        else:
            real.append(name)

    return synthetic, real


def _hash_notebook_cells(notebook_path: Path) -> Dict[str, str]:
    nb = json.loads(notebook_path.read_text(encoding="utf-8"))
    hashes: Dict[str, str] = {}
    for idx, cell in enumerate(nb.get("cells", []), start=1):
        src = cell.get("source", "")
        src_text = "".join(src) if isinstance(src, list) else str(src)
        hashes[str(idx)] = hashlib.sha256(src_text.encode("utf-8")).hexdigest()
    return hashes


class _BaseDocumentGenerator:
    """Shared traceability, disclosure, and Jinja2 rendering for Reports and Memos."""

    def __init__(
        self,
        manifest: OutputManifest,
        config: NotebookConfig,
        statistical_validator: Optional[StatisticalValidator] = None,
    ) -> None:
        self.manifest = manifest
        self.config = config
        self.statistical_validator = statistical_validator

    def inject_disclosure_statements(
        self,
        synthetic_datasets: List[str],
        real_datasets: Optional[List[str]] = None,
        purpose: str = "analysis validation",
    ) -> str:
        """Generate synthetic data disclosure statement for the first section."""
        if not synthetic_datasets:
            return ""
        synth_list = ", ".join(synthetic_datasets)
        statement = (
            f"This analysis uses synthetic data generated for {purpose}. "
            f"Results may not reflect real-world conditions. "
            f"Synthetic datasets: {synth_list}."
        )
        if real_datasets:
            real_list = ", ".join(real_datasets)
            statement += f" Real (non-synthetic) datasets: {real_list}."
        return statement

    def _validate_no_manual_numbers(
        self, template_text: str, extra_context: Optional[Dict[str, Any]] = None
    ) -> None:
        # Strip Jinja expressions/statements and markdown heading lines (# 1. ...)
        stripped = _JINJA_TAG_RE.sub(" ", template_text)
        for line in stripped.splitlines():
            if line.lstrip().startswith("#"):
                continue
            for match in _NUMBER_RE.finditer(line):
                num_str = match.group(1)
                num_val = float(num_str) if "." in num_str else int(num_str)
                if not self.manifest.contains_numeric_value(num_val):
                    raise TraceabilityViolationError(
                        f"Cannot generate report: numerical value {num_str} in template "
                        "not found in execution manifest. All numbers must come from "
                        "notebook computations."
                    )

        if extra_context:
            for key, val in extra_context.items():
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    if not self.manifest.contains_numeric_value(val):
                        raise TraceabilityViolationError(
                            f"Cannot generate report: numerical value {val} (key '{key}') "
                            "not found in execution manifest. All numbers must come from "
                            "notebook computations."
                        )

    def _render_document(
        self,
        template_path: Path,
        output_path: Path,
        purpose: str = "analysis validation",
        extra_context: Optional[Dict[str, Any]] = None,
        notebook_path: Optional[Path] = None,
    ) -> str:
        if self.statistical_validator is not None:
            stat_errors = self.statistical_validator.validate_completeness()
            if stat_errors:
                raise StatisticalReportingError("; ".join(stat_errors))

        template_text = Path(template_path).read_text(encoding="utf-8")
        self._validate_no_manual_numbers(template_text, extra_context=extra_context)

        synthetic_datasets, real_datasets = classify_datasets(self.config)
        disclosure = self.inject_disclosure_statements(
            synthetic_datasets, real_datasets=real_datasets, purpose=purpose
        )

        # Build traceable output mapping with cell references
        outputs_ctx: Dict[str, Any] = {}
        traceable_outputs: Dict[str, str] = {}
        for out_id, entry in self.manifest.outputs.items():
            outputs_ctx[out_id] = entry.value
            cells_ref = ", ".join(f"cell {c}" for c in entry.source_cells)
            traceable_outputs[out_id] = f"{entry.value} [{cells_ref}]"

        env = Environment(undefined=StrictUndefined)
        template = env.from_string(template_text)
        context: Dict[str, Any] = {
            "outputs": outputs_ctx,
            "traceable_outputs": traceable_outputs,
            "transformations": self.manifest.transformations,
            "statistical_comparisons": self.manifest.statistical_comparisons,
            "deviations": self.manifest.deviations,
            "disclosure": disclosure,
            "execution_id": self.manifest.execution_id,
            "random_seed": self.manifest.random_seed,
        }
        if extra_context:
            context.update(extra_context)

        rendered = template.render(**context)

        # Ensure disclosure appears at the top before any results if synthetic data is used
        if disclosure and disclosure not in rendered:
            rendered = f"> **Disclosure:** {disclosure}\n\n{rendered}"

        # Ensure all manifest outputs are represented (Property 26)
        missing_section_lines = []
        for out_id, entry in sorted(self.manifest.outputs.items()):
            val_str = str(entry.value)
            if val_str not in rendered:
                cells_ref = ", ".join(f"cell {c}" for c in entry.source_cells)
                missing_section_lines.append(f"- {out_id}: {val_str} [{cells_ref}]")
        if missing_section_lines:
            rendered += "\n\n## Additional Manifest Outputs\n" + "\n".join(missing_section_lines) + "\n"

        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(rendered, encoding="utf-8")

        if notebook_path is not None and Path(notebook_path).exists():
            referenced_cells = sorted(
                {c for entry in self.manifest.outputs.values() for c in entry.source_cells}
            )
            all_hashes = _hash_notebook_cells(Path(notebook_path))
            meta = {
                "notebook_path": str(notebook_path),
                "cell_hashes": {str(c): all_hashes.get(str(c)) for c in referenced_cells},
            }
            meta_path = out_file.with_suffix(out_file.suffix + ".meta.json")
            meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

        return rendered

    @staticmethod
    def is_document_stale(document_path: Path, notebook_path: Path) -> bool:
        """Return True if any notebook cell referenced by the document was modified or deleted."""
        meta_path = Path(document_path).with_suffix(Path(document_path).suffix + ".meta.json")
        if not meta_path.exists():
            return False
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        current_hashes = _hash_notebook_cells(Path(notebook_path))
        for cell_id, expected_hash in meta.get("cell_hashes", {}).items():
            if current_hashes.get(cell_id) != expected_hash:
                return True
        return False

    @staticmethod
    def assert_not_stale(document_path: Path, notebook_path: Path) -> None:
        if _BaseDocumentGenerator.is_document_stale(document_path, notebook_path):
            raise StaleDocumentError(
                f"Document {document_path} is stale because referenced cells in "
                f"{notebook_path} were modified or deleted. Regeneration required."
            )


class ReportGenerator(_BaseDocumentGenerator):
    """Generates final traceable reports from execution manifests."""

    def generate_report(
        self,
        template_path: Path,
        output_path: Path,
        purpose: str = "analysis validation",
        extra_context: Optional[Dict[str, Any]] = None,
        notebook_path: Optional[Path] = None,
    ) -> str:
        """Generate a final report from a Jinja2 template using manifest data."""
        return self._render_document(
            template_path=template_path,
            output_path=output_path,
            purpose=purpose,
            extra_context=extra_context,
            notebook_path=notebook_path,
        )


class MemoGenerator(_BaseDocumentGenerator):
    """Generates intermediate traceable memos from execution manifests."""

    def generate_memo(
        self,
        template_path: Path,
        output_path: Path,
        purpose: str = "analysis validation",
        extra_context: Optional[Dict[str, Any]] = None,
        notebook_path: Optional[Path] = None,
    ) -> str:
        """Generate an intermediate memo from a Jinja2 template using manifest data."""
        return self._render_document(
            template_path=template_path,
            output_path=output_path,
            purpose=purpose,
            extra_context=extra_context,
            notebook_path=notebook_path,
        )
