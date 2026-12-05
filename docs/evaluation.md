# Evaluating generated models

`scripts/evaluate_models.py` checks your own generated batches. It does not call an LLM, regenerate cases, run competing generators, or read a manuscript result table.

```bash
python scripts/evaluate_models.py \
  --run-dir workspace/experiments/radial_demo \
  --run-dir workspace/transmission_experiments/transmission_demo \
  --output workspace/audits/models
```

The audit enumerates the **planned** sample count from each manifest. Missing or invalid samples remain failed rows rather than disappearing from the denominator.

## What is checked

| Field | Meaning |
|---|---|
| `solver_converged` | A fresh solver run on the exported model converged. |
| `export_matches_model` | The saved solver export agrees with the structured model. |
| `model_checks_passed` | Family-specific structural, specification, and electrical checks pass. Distribution stress-mode limit violations are reported as failures here. |
| `requirements_satisfied` | All optional caller-supplied observable requirements pass; empty when none were provided. |
| `accepted` | All required export, model, solver, and supplied requirement checks pass together. |

For OpenDSS, the utility compares deterministic exported files against the saved model before executing the saved master file. An edited or mismatched export is rejected. For transmission it parses MATPOWER numeric tables, compares them with `case.json`, and runs PYPOWER on the parsed tables. It does not execute arbitrary MATLAB or generated Python code.

The JSON report includes actual field observations, per-rule checks, selected electrical metrics, and file hashes. The CSV contains one compact row per planned model. Saved `accepted` flags are not trusted as proof of current feasibility.

## Additional requirements

Create a JSON list of checks before evaluating:

```json
[
  {"field": "n_buses", "operator": "eq", "expected": 25},
  {"field": "total_kw", "operator": "eq", "expected": 400, "tolerance": 0.000001}
]
```

```bash
python scripts/evaluate_models.py \
  --run-dir workspace/experiments/radial_demo \
  --requirements my_requirements.json \
  --output workspace/audits/custom
```

Supported operators are `eq`, `ge`, `le`, `contains`, and `excludes`. Use observable field names appropriate to the model family. An unknown field is not evidence of success and fails its check. The JSON report lists observed fields. The same requirement list applies to every batch supplied in one invocation; use separate calls for different specifications.

This generic utility does not replace protected-revision audits, response measurement protocols, or study-specific suitability checks. Those checks are recorded by their corresponding workflows. It does not infer unspecified user intent from a model, and it does not equate a converged power flow with universal engineering validity.

Exit status is zero only when all planned samples pass. A failed model returns status 1; an unreadable batch configuration returns status 2. Runtime audit reports belong under an ignored workspace, not in a source-code pull request.
