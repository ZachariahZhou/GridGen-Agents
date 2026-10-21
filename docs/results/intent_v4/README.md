# Twelve-purpose generation evidence

Recorded live model: qwen3.7-plus. Research-purpose contract: research_intent_v4.

The matrix contains 39 final accepted natural-language design tasks and 59 accepted model variants: 36 single-purpose tasks plus three combined-purpose tasks. Variants share a base network and are not independent physical-network samples. See [the report](REPORT.md), [measurements](measurements.csv), [task data](requests.csv) and [the paper case studies](../../paper/CASE_STUDIES.md).

This public subset includes all 39 input/plan/final-evaluation records, all 59 metric rows, equipment tables, five PDF/PNG figure groups, and twelve representative callable models indexed in [models/index.json](models/index.json). Full provider traces and intermediate candidates remain outside the repository. Recorded source paths describe provenance; they are not local runtime dependencies. JSON preserves original-language input evidence through Unicode escapes.

The selected model exports are static OpenDSS or MATPOWER cases. Keep each Master.dss with its companion files. Native simulation results were generated during the experiment; the publication verifier checks metrics, model counts, identities and hashes without new provider calls. The current public runtime has English presentation changes, so its fingerprint differs from the recorded research workspace fingerprint.

Rebuild these plots with `python scripts/plot_intent_results.py`. Launch a fresh live matrix with `python scripts/run_core_intent_matrix.py --help` and a new workspace directory after configuring the local provider. The original artifact summarizer expects a complete live-run directory, not this compact public subset.

These are development-set final deliveries, not a universal success guarantee. See [repair provenance](REPAIR_NOTES.md) for the original issue categories and targeted rechecks.
