# Task-Matched Baselines for Natural-Language Grid Generation

The same-source experiment is complete: 92 live runs, 15 existing positive task definitions, two API repetitions per task and applicable method. The model configured in `.env` for this study was `qwen3.7-plus`. Repetitions use the same physical seed and are not independent networks.

The main endpoint is the correctness and usability of the final requested saved artifact. Recoverable intermediate errors do not invalidate a correct delivery. All failed runs remain in the data.

| Method | Ordinary construction | Protected multi-turn revision | Supported research task |
|---|---:|---:|---:|
| Single structured plan | 14/16 | Not evaluated | Not evaluated |
| Staged tool workflow | 16/16 | Not evaluated | Not evaluated |
| One-proposal agent | 16/16 | 4/8 | 6/6 |
| Full agent | 16/16 | 4/8 | 6/6 |

Construction covers urban/rural balanced and unbalanced feeders, MV-LV networks, and 137/223-bus transmission models. The three research tasks cover Q-voltage response design, static PV impact, and transfer-response preservation. The transfer task does not require a nontrivial change in response.

The staged workflow is a shared-tool adaptation inspired by the decomposition in [Deng et al.'s public prompt repository](https://github.com/KhDeng03/PowerGridGen-prompt), not a reproduction of their original tools or reported results. It plans structural and electrical parameters before calling the shared constructor. The one-proposal agent retains internal tool reasoning and is not limited to one LLM call.

These results support customized construction with engineering tools. They do not demonstrate a success-rate benefit from additional outer orchestration: the full and one-proposal agents passed the same 26/30 conversations. Ordinary construction required 2.00 mean LLM calls in the staged adapter and 4.50 in each agent arm.

The failed revision tasks expose actionable interface problems. English preservation instructions caused correction conflicts, and the supported instruction “Save another child; do not regenerate.” was classified as unsupported. Two full-agent conversations timed out while retrying. The final requested revisions were absent; correct initial or intermediate models were not substituted for successful final delivery. Failures were not evidence that the electrical tasks lacked feasible solutions: all 15 private witnesses passed before the live runs.

The next implementation priority is revision intent handling, followed by a paired rerun of the affected methods under a new frozen version. These development-task results should not be described as unseen-network generalization or proof of superiority over the original published methods.

- [Complete experimental report](../results/baselines/REPORT.md)
- [Every trial and final checks](../results/baselines/trial_results.csv)
- [Summary statistics](../results/baselines/summary.csv)
- [Failure causes and trace evidence](../results/baselines/failure_causes.csv)
- [Acceptance plot](../results/baselines/figures/final_artifact_acceptance.pdf)
- [Calls and recorded wall time](../results/baselines/figures/construction_effort.pdf)
- [Task-level result matrix](../results/baselines/figures/task_coverage.pdf)
- [Frozen experiment protocol](../results/baselines/protocol.json)
- [Baseline runner](../../scripts/run_task_matched_baselines.py)
- [Offline analysis and figure generator](../../scripts/analyze_task_matched_baselines.py)
