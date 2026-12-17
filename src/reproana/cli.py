"""CLI entry point for the reproducible data analysis workflow system."""

from pathlib import Path
from typing import Optional

import click

from . import __version__
from .config import ConfigurationManager
from .environment import EnvironmentValidator
from .exceptions import ReproAnaError
from .executor import WorkflowExecutor
from .manifest import OutputManifest
from .models import NotebookConfig
from .reporting import ReportGenerator


@click.group()
@click.version_option(version=__version__)
def main() -> None:
    """Reproducible Data Analysis Workflow System (reproana)."""


@main.command()
@click.argument("notebook_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to configuration YAML/JSON file.",
)
@click.option(
    "--env-spec",
    "env_spec_path",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to pinned environment specification.",
)
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    default=None,
    help="Override output directory.",
)
@click.option(
    "--timeout",
    type=int,
    default=3600,
    show_default=True,
    help="Execution timeout in seconds.",
)
def execute(
    notebook_path: Path,
    config_path: Optional[Path],
    env_spec_path: Optional[Path],
    output_dir: Optional[Path],
    timeout: int,
) -> None:
    """Execute a Jupyter notebook with full reproducibility checks."""
    try:
        executor = WorkflowExecutor(
            notebook_path=notebook_path,
            config_path=config_path,
            env_spec_path=env_spec_path,
            output_dir=output_dir,
        )
        result = executor.execute(timeout_seconds=timeout)
        click.echo(
            f"Execution succeeded in {result.execution_time_seconds:.2f}s "
            f"({result.outputs_generated} outputs recorded)."
        )
    except ReproAnaError as exc:
        raise click.ClickException(str(exc)) from exc


@main.command()
@click.argument("notebook_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to configuration YAML/JSON file.",
)
@click.option(
    "--env-spec",
    "env_spec_path",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to pinned environment specification.",
)
def validate(
    notebook_path: Path,
    config_path: Optional[Path],
    env_spec_path: Optional[Path],
) -> None:
    """Validate notebook configuration and environment without executing."""
    executor = WorkflowExecutor(
        notebook_path=notebook_path,
        config_path=config_path,
        env_spec_path=env_spec_path,
    )
    report_obj = executor.validate_only()
    for warn in report_obj.warnings:
        click.echo(f"WARNING: {warn}", err=True)
    if not report_obj.valid:
        for err in report_obj.errors:
            click.echo(f"ERROR: {err}", err=True)
        raise click.ClickException("Validation failed.")
    click.echo("Validation passed.")


@main.command()
@click.option(
    "--output",
    "-o",
    "output_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Write pinned specification to file (prints to stdout if omitted).",
)
def freeze(output_path: Optional[Path]) -> None:
    """Generate a pinned environment specification from the current environment."""
    validator = EnvironmentValidator()
    content = validator.generate_specification(output_path=output_path)
    if output_path is None:
        click.echo(content, nl=False)
    else:
        click.echo(f"Wrote environment specification to {output_path}")


@main.command()
@click.argument("manifest_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--template",
    "template_path",
    type=click.Path(exists=True, path_type=Path),
    required=True,
    help="Path to Jinja2 report template.",
)
@click.option(
    "--output",
    "-o",
    "output_path",
    type=click.Path(path_type=Path),
    required=True,
    help="Output report file path.",
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to configuration YAML/JSON file.",
)
def report(
    manifest_path: Path,
    template_path: Path,
    output_path: Path,
    config_path: Optional[Path],
) -> None:
    """Generate a traceable report from an execution manifest."""
    try:
        manifest = OutputManifest()
        manifest.load_manifest(manifest_path)

        if config_path is not None:
            config = ConfigurationManager().load_config(config_path)
        else:
            config = NotebookConfig(
                random_seed=manifest.random_seed or 0,
                phases=[],
                data_source_declarations={},
                expected_input_files=[],
                output_directory=output_path.parent,
            )

        gen = ReportGenerator(manifest=manifest, config=config)
        gen.generate_report(template_path=template_path, output_path=output_path)
        click.echo(f"Report generated at {output_path}")
    except ReproAnaError as exc:
        raise click.ClickException(str(exc)) from exc


if __name__ == "__main__":
    main()
