# Twelve-purpose grid-model generation experiments

## Question and protocol

Can natural-language research purposes be translated into justified model conditions and verified exported models? Twelve purpose families each have three configurations, plus three combined-purpose requests. Each configuration is a distinct construction seed. PV/load variants share their base network. The model comes from the local `.env`; the recorded live model is qwen3.7-plus. Requests, proposal traces, manifests, native models and solver results are retained. This is a development coverage matrix, not a held-out generalization estimate or a comparison against another generator.

Eight existing purposes are retained. Four construction-focused purposes add topology, spatial load allocation, MV-LV coordination inputs and installation-specific LV equipment. They reuse engineering generators and must not be described as twelve novel algorithms.

## Results

Verified requests: **39/39**. Exported evaluated models: **59**, of which **59** belong to accepted requests. Paired construction baselines are excluded from these model counts.

| Purpose | Requests accepted | Exported cases | Requested bus counts |
|---|---:|---:|---|
| Power flow | 3/3 | 3 | 23, 37, 137 |
| Voltage control | 3/3 | 3 | 23, 37, 61 |
| PV integration | 3/3 | 9 | 23, 37, 61 |
| PV screening | 3/3 | 9 | 23, 37, 61 |
| Phase balancing | 3/3 | 3 | 23, 37, 61 |
| Losses / loading | 3/3 | 9 | 23, 37, 61 |
| Reconfiguration | 3/3 | 3 | 23, 37, 61 |
| Power transfer | 3/3 | 3 | 57, 137, 223 |
| Topology | 3/3 | 3 | 23, 37, 157 |
| Load distribution | 3/3 | 3 | 23, 37, 61 |
| MV-LV coordination | 3/3 | 3 | 31, 53, 79 |
| Line installation | 3/3 | 3 | 31, 53, 79 |
| Combined purposes | 3/3 | 5 | 41, 67, 197 |

## Interpretation

The evidence concerns model generation, original requirement preservation and specific model prerequisites. It does not execute downstream controllers, switching optimizers or security solvers. Hosting-capacity screening is a finite PV-level scan. Actual reverse flow is established by negative source active power. Topology and spatial-policy examples with different networks are coverage examples, not matched causal comparisons. Electrical-response search remains a separate optional capability and is not rebenchmarked by this purpose-only matrix.

MV-LV examples are checked for connected voltage layers and correctly rated explicit transformer endpoints. Installation examples retain conductor impedances, ratings, installation method and catalog provenance. Distribution branch loading uses current/rating; transmission uses apparent-power/rating.

## Data and figures

- `requests.csv`: one row per request, selected evidence path, latency and outcome.
- `measurements.csv`: one row per exported variant, electrical and graph measurements.
- `equipment.csv`: line parameters, installation and current ratings.
- `artifact_audit.json`: exported-model rechecks.
- `selection.json`: exact evidence selected for each request; original attempts remain available.
- `figures/`: five English-labeled PDF/PNG figure groups; the network atlas uses graph layouts.

A sandbox transport failure occurred before any remote model response in the initial three probes; those records are retained separately and are not electrical-model failures. Any additional development failures and repairs are described in `REPAIR_NOTES.md` when present.

Rebuild tables and figures without LLM calls:

```bash
.venv/bin/python scripts/summarize_core_intent_matrix.py --root experiments/core_intent_matrix_20261021
```
