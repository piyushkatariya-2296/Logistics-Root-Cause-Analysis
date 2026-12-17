# Error Reference & Troubleshooting

| Error Type | Cause | Remediation |
|---|---|---|
| `InvalidRandomSeedError` | `random_seed` is missing, boolean/non-integer, or outside `[-2147483648, 2147483647]`. | Set `random_seed` to a valid 32-bit signed integer in `config.yaml` or notebook metadata. |
| `EnvironmentMismatchError` | Installed Python or package versions do not match `requirements.txt` / `Pipfile.lock` / `environment.yml`. | Install the exact pinned versions or regenerate the spec with `reproana freeze -o requirements.txt`. |
| `DataFileNotFoundError` | One or more `expected_inputs` files are missing. | Verify paths in `config.yaml` and ensure data files exist before execution. |
| `FileAccessError` | Code attempted to open a `ground_truth` path outside the `validation` phase. | Move validation logic to a cell tagged `validation` under a `validation` phase. |
| `StatisticalReportingError` | A statistical comparison was registered without `effect_size` or `confidence_interval`. | Include Cohen's d / Pearson r and a 95% confidence interval with every p-value. |
| `PHackingViolationError` | Automated hyperparameter tuning targets a pre-specified R², accuracy, or error threshold. | Remove threshold-targeted tuning loops and report honest model metrics. |
| `TraceabilityViolationError` | Report/memo template contains hardcoded numerical values not found in `manifest.json`. | Replace manual numbers with Jinja2 references such as `{{ traceable_outputs.my_metric }}`. |
| `StaleDocumentError` | Notebook cells referenced by a generated report were modified or deleted. | Re-run `reproana execute` and regenerate the report. |
| `ManifestIntegrityError` | `manifest.json` failed SHA-256 hash verification. | Re-run the notebook to regenerate a fresh, untampered manifest. |
