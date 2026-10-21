# Task-Matched Baseline Results

Protocol frozen on 2026-10-20; execution and analysis completed on 2026-10-21.

## Research question

Can natural-language requirements be converted into usable, electrically accepted grid models, and can the workflow carry out protected revisions and supported research tasks? This study compares workflows around the same engineering constructors. It does not test whether an LLM outperforms power-flow solvers.

## Baselines and relation to prior work

| Method | Executed procedure | Evaluated scope |
|---|---|---|
| Single structured plan | One LLM specification proposal, schema validation, common constructor, export | Ordinary construction |
| Staged tool workflow | Structural planning, full electrical specification, optional schema correction, common constructor, authorized physical feedback | Ordinary construction |
| One-proposal agent | Production agent with one substantive outer proposal per user turn; prerequisite reads and internal tool reasoning retained | All tasks |
| Full agent | Production outer workflow, request protection, the same tools, feedback and bounded re-proposal | All tasks |

The closest published workflow is the training-free tool-augmented method by Deng et al. Its public repository describes topology synthesis, power-flow data insertion and adjustment. Our staged adapter follows the idea of decomposition, but uses two planning stages followed by our common constructor; it does not physically generate a SynGrid topology before data insertion. It is **not a reproduction of Deng et al.'s implementation or reported performance**. [Original prompt repository](https://github.com/KhDeng03/PowerGridGen-prompt).

SynGrid is a relevant engineering generator and accepts bus counts or specified topologies and optional reference data. It was not executed in this experiment; MATLAB and Octave were not available in the inspected environment. No GAN, diffusion or fine-tuned LLM performance is claimed. [Official SynGrid documentation](https://matpower.org/docs/ref/matpower7.1/extras/syngrid/lib/syngrid.html).

The one-proposal agent is a strong shared-tool control, not a one-LLM-call baseline. Its domain tools keep their internal interpretation and repair mechanisms. The comparison therefore isolates additional outer orchestration, not all agentic reasoning.

## Tasks and controls

All 15 positive requests in the existing authored M101 suite were included without filtering on the new outcomes. Their independently built witnesses passed current-source checks: 15/15. Witness specifications and grading requirements were unavailable to live planners. The source snapshot is `54a614d3baae96886065259f4ecc6565d2b52684d2e18c012b56dc6ffff857cb`; the configured model is `qwen3.7-plus`.

| Group | Requests | Network sizes | Purpose |
|---|---:|---|---|
| Balanced distribution | 2 | 27, 39 buses | Urban/rural, voltage, fixed demand and PV ratio |
| Unbalanced distribution | 2 | 43, 59 buses | Explicit phase representation and electrical validity |
| MV-LV hierarchy | 2 | 53, 71 total buses | MV counts, transformers, LV branches and phase-specific customer counts |
| Transmission | 2 | 137, 223 buses | Bus/generator counts, voltage, demand and spatial radius |
| Protected local revision | 4 three-turn conversations | 33, 45, 51, 63 buses | Saved-parent lineage, PV/load/geometry edits and preservation |
| Supported research tasks | 3 | 35, 47, 173 buses | Q-voltage response, static PV impact and transfer-response preservation |

Each request has two API repetitions with its physical seed held fixed. **92 live runs comprise 15 task definitions, not 92 independent networks.** The construction subset has 16 runs per method. Revisions and research tasks have 8 and 6 runs per applicable method, respectively. Unevaluated method-task combinations are marked as absent, never counted as failures.

Common model settings: temperature 0, thinking disabled, maximum 6,500 output tokens, 40-second API timeout, no provider retries, 24 total model calls and a 180-second conversation deadline. The production outer arms also have eight outer calls and twelve tool calls per turn. Projects are fresh and planning memory is disabled. The staged adapter allows at most one schema correction and two physical feedback rounds, subject to original permissions. Ordinary single-voltage and transmission requests prohibit post-construction automatic repairs.

The outer cohort used four concurrent workers; the construction adapters used two. Recorded wall times are descriptive because host contention and stage-specific prompts differ. The identical overall ceilings do not imply identical executed work or identical prompts.

## Acceptance

The primary endpoint requires the final requested artifact to pass the authored requirement checks, electrical/research checks, usable-export checks and, for revisions, saved-parent provenance and protected-attribute checks. Committed unauthorized changes invalidate a run. Blocked attempts, recoverable errors, and a missing conversational closing sentence do not invalidate an otherwise correct final artifact. Every-turn acceptance is also reported.

The evaluator reloads saved OpenDSS or MATPOWER models, checks their contents and performs fresh physical validation. Distribution checks include element injections, phase and bus identity, line and transformer connections; transmission checks include export consistency and fresh electrical rules. Scene and seed checks are configuration-provenance evidence, not proof of geographic realism. The research checks include saved response and permission evidence.

The original outer evaluator also reports a stricter metric that penalizes blocked unauthorized attempts. Raw grades remain unchanged. This report derives the final-artifact endpoint explicitly from the saved turn checks, as specified by the study protocol.

## Results

| Task group | Method | Final accepted | Every turn accepted | Requirements | Physical/export validation | Mean LLM calls | Median seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| construction | Single structured plan | 14/16 | 14/16 | 14/16 | 14/16 | 1.00 | 7.6 |
| construction | Staged tool workflow | 16/16 | 16/16 | 16/16 | 16/16 | 2.00 | 13.5 |
| construction | One-proposal agent | 16/16 | 16/16 | 16/16 | 16/16 | 4.50 | 37.5 |
| construction | Full agent | 16/16 | 16/16 | 16/16 | 16/16 | 4.50 | 42.4 |
| revision | One-proposal agent | 4/8 | 4/8 | 4/8 | 4/8 | 8.75 | 58.9 |
| revision | Full agent | 4/8 | 4/8 | 4/8 | 4/8 | 13.25 | 74.6 |
| research | One-proposal agent | 6/6 | 6/6 | 6/6 | 6/6 | 3.17 | 21.4 |
| research | Full agent | 6/6 | 6/6 | 6/6 | 6/6 | 4.00 | 22.4 |

Physical validation above includes export-content verification; the usable-export flag additionally requires the model export and visualization files. All cost summaries include failed requests. Do not compare the all-task totals of methods evaluated on different task subsets.

![Final artifact acceptance](figures/final_artifact_acceptance.png)

![Construction effort](figures/construction_effort.png)

![Task coverage](figures/task_coverage.png)

## Failed runs

| Task | Method | Repetition | Runtime status | Failed final checks / diagnostic |
|---|---|---:|---|---|
| construction_d03 | Single structured plan | 0 | error | Conflicting generated specification fields before construction: 1 validation error for ExperimentSpec   Value error, all_nodes requires n_loads_min=n_loads_max=n_buses-1 |
| construction_d03 | Single structured plan | 1 | error | Conflicting generated specification fields before construction: 1 validation error for ExperimentSpec   Value error, topology settings require structured_radial |
| revision_01 | One-proposal agent | 0 | completed | Revision interpretation/correction conflicts with frozen preservation groups |
| revision_01 | Full agent | 0 | timeout | Revision interpretation/correction conflicts with frozen preservation groups |
| revision_01 | One-proposal agent | 1 | completed | Revision interpretation/correction conflicts with frozen preservation groups |
| revision_01 | Full agent | 1 | timeout | Revision interpretation/correction conflicts with frozen preservation groups |
| revision_03 | One-proposal agent | 0 | completed | No final model after planning/runtime failure |
| revision_03 | Full agent | 0 | completed | Supported child-version instruction classified as unsupported |
| revision_03 | One-proposal agent | 1 | completed | Supported child-version instruction classified as unsupported |
| revision_03 | Full agent | 1 | completed | Supported child-version instruction classified as unsupported |

## Interpretation and limits

A strong staged workflow can solve these ordinary generation requests with few model calls. Success by a simpler baseline is useful evidence about where additional orchestration is necessary. This experiment must not be used to claim that every request needs a long agent loop.

The two single-plan construction failures are conflicting specification fields, rejected before power-flow evaluation. The staged adapter completed these tasks with two planning calls and no extra LLM schema-correction call. Thus this observation supports the staged workflow on these requests; it does not isolate a causal benefit of electrical repair.

Revision and research results must be interpreted separately from ordinary construction. A successful initial model or intermediate revision is not a successful final requested artifact. The timeout traces for `revision_01` show an initial model-family ledger failure followed by successful construction, and repeated revision interpretation failures involving frozen preservation groups. Those are workflow failures, not proof of electrical infeasibility.

For `revision_03`, the recorded parser classifies the supported instruction `Save another child; do not regenerate.` as unsupported, even while identifying the correct PV action and preservation groups. Repeated outer calls return the same block. A one-proposal repetition also failed its initial model-family contract and encountered a request timeout. Failure causes are stored in `failure_causes.csv` and linked to the raw traces. The actionable fixes are to distinguish artifact lifecycle instructions from electrical actions, and to anchor revision correction to user-specified protections instead of accidentally inferred frozen groups. These fixes were not applied during this frozen comparison.

These are development requests, not unseen-network generalization evidence. The research subset contains only three task definitions. The transfer case requests a response interval of 0.98–1.02 relative to its baseline with no edits; it tests task routing and preservation, not nontrivial transfer-response redesign. The two distribution tasks request 1.10–1.30 relative response using geometry-only permissions. No multi-port coupling advantage, universal reliability, independent-controller benefit, or original-paper superiority follows from this cohort. No significance claim is made from two repetitions.

Prior historical runs are retained in their original directories and are not silently mixed into these same-source denominators. Production code was not changed to improve this cohort's scores. Any subsequent fixes require a separately versioned comparison on all affected methods.

## Reproducibility

- `trial_results.csv` / `trial_results.json`: every live run and its final checks.
- `summary.csv` / `summary.json`: aggregate counts and descriptive costs.
- `analysis_provenance.json`: checksums of all 92 independent grades and the analysis script.
- `figures/`: three plots in PNG and PDF.
- `../outer/`: frozen production source, public prompts, private witnesses, raw traces and independent grades.
- `../construction/`: frozen adapter, its manifest, raw proposals, exported models and independent grades.

Rebuild the tables and figures without new API calls:

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/gridgen-baseline-mpl \
  .venv/bin/python scripts/analyze_task_matched_baselines.py \
  --root experiments/baselines_20261020
```
