# Combined research-intent evidence

Date: 2026-10-21.

## Purpose and protocol

These checks test whether combined purposes affect one generated network, whether parameter origins remain explicit, and whether actual models provide the stated research prerequisites. OPF and time-series generation were not added to the experiment scope. The live model was **qwen3.7-plus**, configured through `.env`.

The English input requests a 31-bus, 10 kV, 180 kW rural unbalanced feeder with single-phase laterals, PV comparisons, voltage-control and phase-balancing purposes, and reconfiguration options. The Chinese input requests a 29-bus, 10 kV, 180 kW urban PV/voltage/reconfiguration comparison. Two further inputs test a fixed low-PV range and a tie prohibition incompatible with the supported reconfiguration preparation.

## Results

| Input | Status | Verified model handoff | Model cases | Expected-behavior checks |
|---|---|---|---:|---|
| combined_en | completed | True | 3 | True |
| combined_zh | completed | True | 3 | True |
| reverse_bounds | completed_unaccepted | False | 3 | True |
| conflict | unsupported | False | 0 | True |

The two positive generation requests deliver **6 accepted comparison models**. Comparison baselines are not counted again. The low-PV request yields electrically valid models but no observed export; it is not a successful reverse-flow delivery. The incompatible request stops before delivering a model. Passing a diagnostic test is not counted as a generation success.

Targeted regression suite: **172 tests**, 0 failures, 0 errors. Coverage includes combined purposes, source negation, provenance, frozen quantities, per-base reverse-flow checks, samples beyond the display limit, mixed-phase ties, ordinary generation and the existing Agent/UI paths.

## Problems exposed and repairs

1. A partial LLM purpose list could omit another stated purpose. Current source cues now supplement that list; all associated supported prerequisites are checked together.
2. A missing preserve-list entry could hide an explicit demand/PV-capacity freeze. Common source-level freeze clauses now remain binding independently of that list. Tie prohibitions likewise prevent inferred tie installation.
3. The first English combined run had converged AC results but failed the old tie validator: it required three conductor-status entries for every active line. The validator now uses each line's actual phase count. Missing, fabricated and partially open states still fail.
4. An English retry repeated a nonliteral purpose quote containing an ellipsis. When that same family is independently present in the current source, its evidence can now bind to the exact existing span, preserving the original proposed quote. Absent or negated intentions remain rejected. Prompt guidance also distinguishes top-level factor arrays from assignments.

The original English electrical rejection remains under `live/combined_en`; the quote-binding failure remains under `mixed_phase_fix/combined_en`. Only that affected input was repeated. `summary.json` identifies selected final records. The last artifact check uses current verification code and retains the two different diagnostic outcomes.

## Interpretation

This is development integration evidence on four requests, not a held-out success-rate estimate. Phase consistency and alternate switching paths establish modeling prerequisites; they do not establish control performance or post-switch AC feasibility. Explicit electrical-response targets still use their existing specialized workflow. Older benchmark and baseline records were not rerun or overwritten.

Raw requests, structured proposal traces, brief files, English research-design records, exported models and solver results are stored under each selected input. `measurements.csv` supports numerical tables/plots; `results.csv` contains per-request results; `artifact_recheck.json` contains the current artifact-level audit.

Reproduce live requests with `scripts/run_combined_intent_examples.py --output <fresh-folder>`. Rebuild this report without an LLM call with:

```bash
.venv/bin/python experiments/combined_intents_20261021/summarize.py
```

Method and scope (retained in the full research workspace).
