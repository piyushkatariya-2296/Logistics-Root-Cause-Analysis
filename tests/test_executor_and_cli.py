"""End-to-end integration tests for WorkflowExecutor and CLI."""

import json
from pathlib import Path

import yaml
from click.testing import CliRunner

from reproana.audit_log import ExecutionAuditLog
from reproana.cli import main
from reproana.exceptions import FileAccessError
from reproana.executor import WorkflowExecutor
from reproana.reporting import ReportGenerator


def _create_sample_project(tmp_path: Path, include_gt_violation: bool = False) -> tuple[Path, Path, Path]:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    sales_csv = data_dir / "sales.csv"
    sales_csv.write_text("id,amount\n1,10.0\n2,20.0\n3,30.0\n4,\n", encoding="utf-8")

    gt_dir = data_dir / "ground_truth"
    gt_dir.mkdir()
    (gt_dir / "labels.csv").write_text("id,label\n1,1\n", encoding="utf-8")

    out_dir = tmp_path / "outputs"
    cfg_path = tmp_path / "config.yaml"
    cfg = {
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
                "allowed_paths": ["data/ground_truth/*"],
            },
        ],
        "data_sources": {"sales.csv": "real"},
        "expected_inputs": [str(sales_csv)],
        "output_directory": str(out_dir),
    }
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")

    cells = [
        {
            "cell_type": "code",
            "metadata": {"tags": ["data_loading"]},
            "source": (
                "import pandas as pd\n"
                f"df = pd.read_csv(r'{sales_csv}')\n"
                "@reproana_logger.track_cleaning('drop_na_amount')\n"
                "def clean(d):\n"
                "    return d.dropna(subset=['amount'])\n"
                "df_clean = clean(df)\n"
            ),
            "outputs": [],
        },
        {
            "cell_type": "code",
            "metadata": {"tags": ["modeling"]},
            "source": (
                "from reproana.models import StatisticalComparison\n"
                "mean_amt = float(df_clean['amount'].mean())\n"
                "record_output(mean_amt, identifier='mean_amount')\n"
                "reproana_stats.register_comparison(\n"
                "    StatisticalComparison('t-test', 0.65, (0.2, 1.1), 0.012, 2)\n"
                ")\n"
            ),
            "outputs": [],
        },
    ]
    if include_gt_violation:
        cells.append(
            {
                "cell_type": "code",
                "metadata": {"tags": ["modeling"]},
                "source": f"open(r'{gt_dir / 'labels.csv'}', 'r').read()\n",
                "outputs": [],
            }
        )

    nb_path = tmp_path / "analysis.ipynb"
    nb_path.write_text(
        json.dumps({"cells": cells, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}),
        encoding="utf-8",
    )

    tpl_path = tmp_path / "report_template.md"
    tpl_path.write_text(
        "# Analysis Report\n\nMean Amount: {{ traceable_outputs.mean_amount }}\n",
        encoding="utf-8",
    )

    return nb_path, cfg_path, tpl_path


def test_complete_workflow_execution_and_reproducibility(tmp_path: Path):
    nb_path, cfg_path, tpl_path = _create_sample_project(tmp_path)

    res1 = WorkflowExecutor(nb_path, cfg_path).execute()
    res2 = WorkflowExecutor(nb_path, cfg_path).execute()

    assert res1.success is True
    assert res2.success is True
    assert res1.manifest.get_output("mean_amount").value == 20.0
    assert res2.manifest.get_output("mean_amount").value == 20.0

    out_dir = tmp_path / "outputs"
    assert (out_dir / "manifest.json").exists()
    assert (out_dir / "transformation_summary.csv").exists()
    assert (out_dir / "audit.log").exists()
    assert ExecutionAuditLog(out_dir / "audit.log").verify_integrity() is True

    report_path = out_dir / "report.md"
    from reproana.config import ConfigurationManager

    cfg = ConfigurationManager().load_config(cfg_path)
    rendered = ReportGenerator(res1.manifest, cfg).generate_report(
        tpl_path, report_path, notebook_path=nb_path
    )
    assert "20.0 [cell 2]" in rendered


def test_workflow_blocks_ground_truth_in_analysis_phase(tmp_path: Path):
    nb_path, cfg_path, _ = _create_sample_project(tmp_path, include_gt_violation=True)

    import pytest

    with pytest.raises(FileAccessError):
        WorkflowExecutor(nb_path, cfg_path).execute()

    audit = ExecutionAuditLog(tmp_path / "outputs" / "audit.log")
    assert audit.verify_integrity() is True
    assert any(e["event_type"] == "execution_failed" for e in audit.read_entries())


def test_validate_only_reports_missing_inputs(tmp_path: Path):
    nb_path, cfg_path, _ = _create_sample_project(tmp_path)
    (tmp_path / "data" / "sales.csv").unlink()

    report = WorkflowExecutor(nb_path, cfg_path).validate_only()
    assert report.valid is False
    assert any("sales.csv" in err for err in report.errors)


def test_cli_commands(tmp_path: Path):
    nb_path, cfg_path, tpl_path = _create_sample_project(tmp_path)
    runner = CliRunner()

    val_res = runner.invoke(main, ["validate", str(nb_path), "--config", str(cfg_path)])
    assert val_res.exit_code == 0, val_res.output
    assert "Validation passed" in val_res.output

    exec_res = runner.invoke(main, ["execute", str(nb_path), "--config", str(cfg_path)])
    assert exec_res.exit_code == 0, exec_res.output
    assert "Execution succeeded" in exec_res.output

    manifest_path = tmp_path / "outputs" / "manifest.json"
    report_out = tmp_path / "outputs" / "cli_report.md"
    rep_res = runner.invoke(
        main,
        [
            "report",
            str(manifest_path),
            "--template",
            str(tpl_path),
            "-o",
            str(report_out),
            "--config",
            str(cfg_path),
        ],
    )
    assert rep_res.exit_code == 0, rep_res.output
    assert report_out.exists()

    req_out = tmp_path / "frozen.txt"
    freeze_res = runner.invoke(main, ["freeze", "-o", str(req_out)])
    assert freeze_res.exit_code == 0, freeze_res.output
    assert req_out.exists()
