# M97 response tool capability and auxiliary diagnostics

The frozen full response tool delivered 118/118 independently certified feasible response requests across 35 valid networks. Each accepted result satisfies the declared response targets, physical requirements, protected fields and final perturbation-consistency checks. This supports the response tool's ability to execute and verify structured generation/modification requirements within the tested scope.

The research focus is an agentic system that translates natural-language requirements into tool calls for construction, modification and acceptance. This experiment supplies evidence for the numerical tool capability used by that workflow. It executes frozen structured plans without live LLM calls; natural-language interpretation and tool orchestration require their separate end-to-end evidence. The method comparisons below are auxiliary diagnostics, not a requirement that conditional compensation outperform every baseline.

The frozen M97 v2 run completed 806 trials on 118/120 certified response tasks and 24/24 certified continuous tasks. Response search covers 35 independently seeded valid networks. The general response and continuous comparisons are analyzed separately; no LLM calls or M96 outcomes enter these estimates.

All 36 planned networks were constructed. One 139-bus corridor transmission baseline converged but failed the post-solve generator reactive-power limits, so its one-probe and two-probe tasks were not certified. Those two failed certificates remain in the 120-task construction denominator. They are excluded from the known-feasible search denominator; this is explicit feasibility screening before search, not removal of search failures.

## Supported response tool capability

| Requirement family | Delivered / certified tasks | Independent networks | Mean search / verification / total AC |
|---|---:|---:|---:|
| Distribution Q–voltage | 48/48 | 24 | 60.8 / 5.0 / 72.8 |
| Distribution P–voltage | 48/48 | 24 | 45.8 / 5.0 / 57.8 |
| Transmission: one transfer probe | 11/11 | 11 | 24.0 / 3.0 / 30.0 |
| Transmission: two transfer probes | 11/11 | 11 | 43.6 / 5.0 / 53.6 |

The 118/118 result is conditional on the explicitly certified task cohort and the 160-search-AC cap. It establishes completion on these known-feasible requests; it does not promise completion for arbitrary requirements or certify natural-language understanding. Full and fixed/single-edit comparisons share this tool-level evaluation boundary.

## Auxiliary method diagnostics at the 160-search-AC cap

| Task family | Method | Tasks / networks | Raw successful trials | Network mean success [95% CI] | Mean search / verification / total AC |
|---|---|---:|---:|---:|---:|
| Distribution Q–voltage | Fixed compensation | 48 / 24 | 48/48 | 100.0% [100.0, 100.0] | 61.7 / 5.0 / 73.7 |
| Distribution Q–voltage | Full | 48 / 24 | 48/48 | 100.0% [100.0, 100.0] | 60.8 / 5.0 / 72.8 |
| Distribution Q–voltage | Random (seed mean) | 48 / 24 | 45/144 | 31.2% [22.9, 40.3] | 137.2 / 5.0 / 149.2 |
| Distribution Q–voltage | Single edit | 48 / 24 | 48/48 | 100.0% [100.0, 100.0] | 74.6 / 5.0 / 86.6 |
| Distribution P–voltage | Fixed compensation | 48 / 24 | 48/48 | 100.0% [100.0, 100.0] | 45.0 / 5.0 / 57.0 |
| Distribution P–voltage | Full | 48 / 24 | 48/48 | 100.0% [100.0, 100.0] | 45.8 / 5.0 / 57.8 |
| Distribution P–voltage | Random (seed mean) | 48 / 24 | 41/144 | 28.5% [19.4, 38.2] | 141.1 / 5.0 / 153.1 |
| Distribution P–voltage | Single edit | 48 / 24 | 48/48 | 100.0% [100.0, 100.0] | 59.0 / 5.0 / 71.0 |
| Transmission: one transfer probe | Full | 11 / 11 | 11/11 | 100.0% [100.0, 100.0] | 24.0 / 3.0 / 30.0 |
| Transmission: one transfer probe | Greedy | 11 / 11 | 11/11 | 100.0% [100.0, 100.0] | 24.0 / 3.0 / 30.0 |
| Transmission: one transfer probe | Random (seed mean) | 11 / 11 | 27/33 | 81.8% [60.6, 100.0] | 72.7 / 3.0 / 78.7 |
| Transmission: two transfer probes | Full | 11 / 11 | 11/11 | 100.0% [100.0, 100.0] | 43.6 / 5.0 / 53.6 |
| Transmission: two transfer probes | Greedy | 11 / 11 | 11/11 | 100.0% [100.0, 100.0] | 43.6 / 5.0 / 53.6 |
| Transmission: two transfer probes | Random (seed mean) | 11 / 11 | 26/33 | 78.8% [54.5, 100.0] | 86.1 / 5.0 / 96.1 |
| Continuous two-subtree Q–voltage | COBYQA | 24 / 24 | 18/24 | 75.0% [58.3, 91.7] | 83.3 / 5.0 / 94.3 |
| Continuous two-subtree Q–voltage | Guided | 24 / 24 | 20/24 | 83.3% [66.7, 95.8] | 76.0 / 5.0 / 88.0 |
| Continuous two-subtree Q–voltage | Uniform (seed mean) | 24 / 24 | 34/72 | 47.2% [34.7, 59.7] | 116.8 / 5.0 / 127.8 |

For Distribution Q–voltage, full succeeds on 48/48 tasks and matches fixed compensation (48/48) in aggregate success. Single edit (48/48) matches full. No incremental endpoint success-rate benefit from conditional compensation is demonstrated by these ties; this does not change the demonstrated request-completion capability.
For Distribution P–voltage, full succeeds on 48/48 tasks and matches fixed compensation (48/48) in aggregate success. Single edit (48/48) matches full. No incremental endpoint success-rate benefit from conditional compensation is demonstrated by these ties; this does not change the demonstrated request-completion capability.

The random and uniform methods have three independent proposal seeds per task. Every seed remains in the raw denominator. Their primary score is the mean across the three trials for each task, followed by the mean across tasks within each network and then across networks. No best-of-three selection is used. Deterministic arms use the same task/network aggregation.

## Auxiliary paired comparisons

| Family | Contrast | Difference [95% CI], percentage points | Networks: left better / tied / right better |
|---|---|---:|---:|
| Continuous two-subtree Q–voltage | Guided − COBYQA | 8.3 [-8.3, 25.0] | 3 / 20 / 1 |
| Continuous two-subtree Q–voltage | Guided − Uniform (seed mean) | 36.1 [22.2, 50.0] | 18 / 5 / 1 |
| Continuous two-subtree Q–voltage | COBYQA − Uniform (seed mean) | 27.8 [12.5, 43.1] | 16 / 5 / 3 |
| Transmission: one transfer probe | Full − Greedy | 0.0 [0.0, 0.0] | 0 / 11 / 0 |
| Transmission: one transfer probe | Full − Random (seed mean) | 18.2 [0.0, 39.4] | 3 / 8 / 0 |
| Transmission: two transfer probes | Full − Greedy | 0.0 [0.0, 0.0] | 0 / 11 / 0 |
| Transmission: two transfer probes | Full − Random (seed mean) | 21.2 [0.0, 45.5] | 3 / 8 / 0 |
| Distribution P–voltage | Full − Fixed compensation | 0.0 [0.0, 0.0] | 0 / 24 / 0 |
| Distribution P–voltage | Full − Single edit | 0.0 [0.0, 0.0] | 0 / 24 / 0 |
| Distribution P–voltage | Full − Random (seed mean) | 71.5 [61.8, 80.6] | 24 / 0 / 0 |
| Distribution Q–voltage | Full − Fixed compensation | 0.0 [0.0, 0.0] | 0 / 24 / 0 |
| Distribution Q–voltage | Full − Single edit | 0.0 [0.0, 0.0] | 0 / 24 / 0 |
| Distribution Q–voltage | Full − Random (seed mean) | 68.8 [59.7, 77.1] | 24 / 0 / 0 |

Intervals use 10,000 paired resamples of whole independently seeded networks with fixed analysis seed 971011. Each resample retains all tasks and all random-seed averages for the selected network. They describe between-network variation in this designed cohort, conditional on its three proposal seeds, and do not establish calibrated population coverage. All-success strata have degenerate empirical bootstrap intervals [100%, 100%]; these do not imply certainty on new networks. Likewise, an all-tied paired interval [0, 0] is not proof of general algorithmic equivalence. Stratum analyses are exploratory, with no multiplicity correction; strata containing fewer than five networks are flagged in the CSV.

### Auxiliary continuous task-level disagreements

| Guided / COBYQA outcome | Certified tasks | Task IDs |
|---|---:|---|
| Guided miss / COBYQA success | 1 | `d23_79_rural_20kv_continuous` |
| Guided success / COBYQA miss | 3 | `d10_37_rural_10kv_continuous`, `d14_59_urban_20kv_continuous`, `d18_79_urban_6kv_continuous` |
| Both succeed | 17 | `d00_23_urban_6kv_continuous`, `d01_23_urban_10kv_continuous`, `d02_23_urban_20kv_continuous`, `d03_23_rural_6kv_continuous`, `d04_23_rural_10kv_continuous`, `d05_23_rural_20kv_continuous`, `d06_37_urban_6kv_continuous`, `d08_37_urban_20kv_continuous`, `d09_37_rural_6kv_continuous`, `d11_37_rural_20kv_continuous`, `d12_59_urban_6kv_continuous`, `d15_59_rural_6kv_continuous`, `d16_59_rural_10kv_continuous`, `d19_79_urban_10kv_continuous`, `d20_79_urban_20kv_continuous`, `d21_79_rural_6kv_continuous`, `d22_79_rural_10kv_continuous` |
| Both miss | 3 | `d07_37_urban_10kv_continuous`, `d13_59_urban_10kv_continuous`, `d17_59_rural_20kv_continuous` |

All 24 continuous tasks have independently certified witnesses within the common continuous domain. A miss by either optimizer, including a task missed by both, is a failure to recover a known-feasible target within this bounded run. It is not evidence of infeasibility. `continuous_task_pairs.csv` records every pairing and the uniform method's three-seed mean.

## Actual work and verified completion curves

Pre-search construction and certification used 2,282 actual AC calls: 0 for initial model construction, 1,922 in response-task certificates, and 360 in continuous-task certificates. Certificate work includes each reference measurement and every attempted witness at full and half perturbation steps. These nested meters are not added twice.

| Trial phase | Actual AC calls |
|---|---:|
| search | 75,693 |
| verification | 3,920 |
| baseline | 3,920 |
| export | 1,296 |
| construction | 0 |
| other | 0 |

All trial phases total 84,829 AC calls; adding construction/certification gives 87,111. The 160-call cap applies only to actual search calls. Baseline, model construction, final half-step verification and export are counted separately, outside that cap. Summed per-trial wall time is 4452.5 seconds across parallel workers, not elapsed batch time.

The curves retain every observed successful completion cost and include the reference budgets 0, 20, 40, 80, 120 and 160. A trial counts only when its final model passed verification and its recorded total search work is within the plotted threshold. This is a conservative verified-completion work CDF, not an independent rerun at each lower budget and not an unverified first-hit curve. Earlier candidate successes are not relabeled as verified deliveries.

## Target displacement and interval width

| Family | Target components | Components containing baseline | Median absolute center displacement [min, max] | Median interval width [min, max] |
|---|---:|---:|---:|---:|
| Distribution Q–voltage | 96 | 10 | 2.121 [2.881e-06, 20.08] | 0.6362 [0.1, 6.025] |
| Distribution P–voltage | 96 | 10 | 3.794 [4.968e-07, 22.82] | 1.138 [0.1, 6.846] |
| Transmission: one transfer probe | 11 | 0 | 0.2099 [0.06289, 1.726] | 0.1 [0.1, 0.5177] |
| Transmission: two transfer probes | 22 | 5 | 0.08271 [0.003556, 1.889] | 0.1 [0.1, 0.5668] |
| Continuous two-subtree Q–voltage | 48 | 0 | 3.539 [0.2822, 16.34] | 1.062 [0.1, 4.903] |

The table units are percentage points of the baseline response ratio. Targets follow the frozen witness rule: half-width max(0.0005, 0.15 × absolute witness displacement from one), with a nonnegative lower bound. At least one target per task excludes the baseline. These descriptors quantify requested response changes and tolerances, not universal algorithmic difficulty. Their witness-based construction conditions the task distribution; arbitrary independent targets are outside this cohort.

## Coverage, failures and interpretation

There are 263 unsuccessful raw search trials and 0 recorded execution errors. Every such row is retained in `derived/failure_ledger.csv`; no search failure was dropped. `stratified_success.csv` and `paired_network_differences.csv` separate size, scene/mesh family, coupling, witness family, voltage and phase representation. Voltage/phase and transmission size/voltage partly co-vary, so their stratum differences are not isolated causal effects.

The low/high coupling names are topology-based port-selection labels. Actual shared-path fractions range from 0 to 0.8233 for low (median 0.3432) and 0.733 to 0.9744 for high (median 0.9439). The two labels select identical port pairs on 0/24 distribution networks. Structural overlap is shared path length divided by the shorter port path; it does not itself measure electrical cross-coupling. `coupling_descriptors.csv` retains the actual ports and overlaps.

The transmission comparison gives all methods one complete circuit edit per preview. Full uses two-step DC lookahead, greedy uses one-step lookahead, and random samples legal moves without response ranking. Two-circuit witnesses certify the final allowed design space; they do not guarantee that bounded sequential search can traverse a feasible intermediate state.

The continuous comparison restricts every method to the same two topology-selected subtree-scale coordinates, [0.5, 1.5] bounds, original geometry limits, physical requirements and targets. Its findings apply to that continuous subproblem, not to unrestricted equipment or topology search. Final acceptance requires physical validity, protected fields, full-step target attainment and independent half-step/component agreement.

A higher local response is not itself evidence of harder control, hosting capacity, dynamic stability or N−1 security. Search misses on this certified cohort establish failure of the tested bounded search to recover a known-feasible target, not global infeasibility.

## Artifacts and reproducibility

Frozen source hash: `7ff22bb87e8029b83f157da1fdca89d7195bba8bd7b97c0f3e34f1766e5a988d`. Analysis script hash: `c2b66fb19c698da4fbe0d07c59d04441c4573a4b098243a4ffef44724a29f68f`. The frozen runner summary validates full task/certificate/job bindings and all selected core-artifact hashes. This analysis additionally checks actual solver events and exact raw denominators.

Tables and English PDF/PNG figures are under `m97_response_v2/derived/`: `task_means.csv`, `stratified_success.csv`, `paired_network_differences.csv`, `verified_completion.csv`, `target_components.csv`, `target_task_descriptors.csv`, `target_distribution_summary.csv`, `work_accounting.json`, `failure_ledger.csv`, and `analysis_integrity.json`. Raw evidence and frozen files are unchanged.
