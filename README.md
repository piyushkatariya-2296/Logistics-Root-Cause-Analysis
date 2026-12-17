# reproana — Reproducible Data Analysis Workflow System

A Python workflow system that ensures Jupyter notebooks execute deterministically, tracks all data transformations, enforces statistical reporting standards, and prevents scientific integrity pitfalls such as ground-truth data leakage, p-hacking, and untraceable manual numbers.

## Features

- **Deterministic Execution & Seed Management**: Enforces 32-bit signed integer random seeds across `random`, `numpy.random`, and `PYTHONHASHSEED`, and executes cells sequentially.
- **Ground Truth Isolation**: Phase-based file access control (`AccessControlLayer`) blocks access to `ground_truth` paths outside the `validation` phase and logs all file access attempts.
- **Data Transformation Tracking**: `@track_join` and `@track_cleaning` decorators record before/after row counts, net changes, and failure states into `transformation_summary.csv`.
- **Statistical & Model Honesty**: Validates that statistical comparisons report effect sizes and 95% confidence intervals alongside p-values, formats model residuals and unexplained variance `(100 - R²)%`, and blocks threshold-targeted hyperparameter tuning.
- **Output Traceability & Integrity**: Records every output in a SHA-256 hashed `manifest.json` with source cell IDs, rejects manual numerical insertions in Jinja2 report/memo templates, detects stale documents, and injects synthetic data disclosures.
- **Tamper-Evident Audit Log**: Hash-chained `audit.log` recording execution events, file accesses, and parameter changes.
- **Environment Pinning**: Validates exact Python and package versions from `requirements.txt`, `Pipfile.lock`, or `environment.yml`.

## Installation

```bash
pip install -e .
```

## CLI Usage

```bash
# Validate configuration, input files, and environment without executing
reproana validate analysis.ipynb --config config.yaml

# Execute notebook with full reproducibility checks
reproana execute analysis.ipynb --config config.yaml --output-dir outputs/

# Generate a pinned environment specification
reproana freeze -o requirements.txt

# Generate a traceable report from an execution manifest
reproana report outputs/manifest.json --template report_template.md -o outputs/report.md --config config.yaml
```

## Running Tests

```bash
pytest tests/ -v
```
