# Case Studies: Research-Intent-Guided Power Grid Model Generation

Documentation revision: **2026-10-21**. Companion: [Detailed method](METHOD.md). The new model-purpose implementation is `research_intent_v4`. This document integrates the completed twelve-purpose coverage experiment with existing response, revision, baseline and independent-reuse evidence. Updating this document does not imply that every earlier cohort was rerun under the latest source.

## 1. What the case studies must demonstrate

The primary question is whether a researcher can obtain a usable model with the requested properties through the agentic workflow. The paper does not need to argue that an LLM is more accurate than a numerical power-flow solver, or that every optional search component improves success rate.

The case studies should establish five links:

1. **Construction:** natural-language requirements lead to an electrically acceptable exported model.
2. **Research-purpose realization:** the actual model contains the conditions needed for the supported purpose, including compatible combinations.
3. **Revision:** requested changes occur while unamended properties and permissions are preserved.
4. **Response control:** explicit numerical response requirements can be achieved on certified-feasible tasks.
5. **Independent use:** the exports can be loaded and examined by an external electrical analysis.

Recommended manuscript arrangement:

| Subsection | Question answered | Main evidence |
|---|---|---|
| IV-A. Experimental Setup | What was measured and what counts as success? | Task definitions, domains, source versions, solvers and endpoints |
| IV-B. Customized Construction Across Domains and Scales | Can the system generate requested usable networks? | New coverage matrix, representative models and electrical envelope |
| IV-C. Research-Purpose Realization and Controlled Comparisons | Do purposes change inspectable model conditions? | Twelve-purpose properties, PV/load comparisons and combined requests |
| IV-D. Feedback, Revision and Task-Matched Comparison | Can interaction change models without losing requirements? | Saved revision evidence and existing shared-tool baseline results |
| IV-E. Electrical-Response-Conditioned Generation | Can explicit response intervals be realized? | Certified-feasible response cohort and component-level verification |
| IV-F. Independent Exported-Model Analysis | Can the models directly support research analysis? | Independent response recomputation and external static control |

IV-A is the common setup; each following section answers one concrete question. Limits belong beside the corresponding result, not in a separate generic section that replaces electrical feasibility analysis.

## 2. Experimental setup and evaluation units

### 2.1 Evidence cohorts

| Cohort | Unit and size | Current role |
|---|---|---|
| October 21 purpose matrix | 39 natural-language design tasks; 59 exported model variants | New twelve-purpose construction coverage |
| October 21 combined-request checks | Two positive requests and two diagnostic requests | Composition, explicit bounds and conflict handling |
| Existing final-delivery ledger | 30 execution identities over 15 positive requests | Verified construction/revision/research-task examples |
| October 20 shared-tool baselines | 92 runs over applicable methods/tasks | Task-matched comparative evidence |
| Certified response design | 118 tasks on 35 networks; 225 response components | Explicit response controllability |
| Independent export reuse | 12 original/generated pairs; 48 response ratios; 144 static runs | Callable exports and independently measured behavior |

Do not add these rows into one success-rate denominator. They contain different tasks, versions, sampling units and some reused networks. In particular, the 39-request matrix does not retest all conversation-level revision cases, and the 118 response tasks are not 118 new natural-language conversations.

### 2.2 New matrix configuration

The new matrix contains twelve purposes with three configurations each, followed by three combined-purpose requests. There are 39 specified construction seeds/base-network designs. Paired operating variants are not additional independent physical designs.

The real language model was **qwen3.7-plus**, loaded from `.env`. Each task enters `design_from_request`, followed by delivery handling and artifact-level rechecking. This exercises the natural-language design compiler and engineering workflow. It is distinct from a fresh benchmark of every multi-turn outer conversational route.

The live-call timeout was 60 seconds, with a 300-second outer task timeout and up to three worker processes. The experiment used zero automatic provider retries and retained task outcomes. Each OpenDSS execution is process isolated; the supervising threads do not share native solver state.

Current workspace runtime inventory at documentation update:

| Component | Installed version |
|---|---|
| LangChain | 1.4.2 |
| LangChain OpenAI adapter | 1.6.3 |
| LangGraph | 1.2.12 |
| OpenDSSDirect.py | 0.9.4 |
| DSS-Python | 0.15.7 |
| PYPOWER | 5.1.21 |
| NetworkX | 3.7 |
| NumPy | 2.5.3 |
| SciPy | 1.18.1 |

Per-experiment manifests are authoritative for archived executions. This runtime table does not retroactively change older cohort environments.

### 2.3 Domain and scale coverage

The new matrix includes:

- single-voltage urban/rural distribution at 23, 37, 41 and 61 buses;
- explicit MV-transformer-LV-customer models at 31, 53, 67 and 79 total buses;
- transmission at 57, 137, 157, 197 and 223 buses;
- balanced and phase-resolved distribution, single-phase laterals, PV and normally-open ties;
- 6/10/20-kV hierarchy examples with 0.4-kV LV connections;
- aerial-bundle, directly buried and ducted LV equipment.

Two matrix prompts are in Chinese and the remainder in English. This is limited bilingual coverage, not a multilingual accuracy benchmark. Physical graph figures use graph layouts rather than geographic positioning; simulation still uses the actual electrical model lengths and parameters.

### 2.4 Endpoints

For a positive task, define final delivery acceptance as

\[
A_i=H_i\land F_i\land U_i\land J_i,
\]

where \(H_i\) denotes the compiled requested requirements, \(F_i\) the implemented physical checks, \(U_i\) usable saved artifacts, and \(J_i\) the applicable purpose-specific prerequisites/phenomena. For ordinary cases, no extra unrequested research criterion is invented.

The reported delivery fraction is

\[
R_{\mathrm{delivery}}=\frac{\sum_i\mathbf 1[A_i]}{N_{\mathrm{positive\ tasks}}}.
\]

Correctly explaining an unsupported or conflicting request is a diagnostic endpoint. It is not counted as a generated model. A recoverable intermediate exception does not invalidate a correct final model, but a valid initial model cannot stand in for a missing requested final revision.

The new summary reloads saved artifacts, verifies final acceptance, recomputes graph/model descriptors and joins recorded solver measurements. It does not run another fresh AC solve for every model merely to redraw the figures. Independent solver recomputation is addressed explicitly in Section 7.

## 3. Customized construction across domains and scales

### 3.1 Complete purpose matrix

| Purpose | Accepted tasks | Exported variants | Requested bus counts |
|---|---:|---:|---|
| Power flow | 3/3 | 3 | 23, 37, 137 |
| Voltage control inputs | 3/3 | 3 | 23, 37, 61 |
| Static PV integration / reverse flow | 3/3 | 9 | 23, 37, 61 |
| PV hosting-capacity screening | 3/3 | 9 | 23, 37, 61 |
| Phase-balancing inputs | 3/3 | 3 | 23, 37, 61 |
| Losses and loading | 3/3 | 9 | 23, 37, 61 |
| Feeder reconfiguration inputs | 3/3 | 3 | 23, 37, 61 |
| Transmission power transfer inputs | 3/3 | 3 | 57, 137, 223 |
| Topology analysis | 3/3 | 3 | 23, 37, 157 |
| Spatial load distribution | 3/3 | 3 | 23, 37, 61 |
| MV-LV coordination inputs | 3/3 | 3 | 31, 53, 79 |
| Line installation and parameters | 3/3 | 3 | 31, 53, 79 |
| Combined purposes | 3/3 | 5 | 41, 67, 197 |
| **Total** | **39/39** | **59** | **23–223** |

The 59 model variants comprise 46 single-voltage distribution variants, seven hierarchical models and six transmission models. There are 54 variants from the 36 single-purpose tasks and five from the three combined tasks. A paired construction baseline is not counted again as an additional result.

These are final accepted deliveries on a development coverage set. The experiment demonstrates breadth of supported model construction; three configurations per purpose do not establish an unrestricted probability of success or population-level diversity.

![Purpose/configuration coverage](../results/intent_v4/figures/purpose_coverage.png)

### 3.2 Electrical feasibility beyond pass counts

The table gives ranges across the selected model variants. A “minimum voltage range” is the range of per-case minima, not a single system's voltage envelope.

| Domain | Cases | Buses | Per-case minimum voltage (p.u.) | Per-case maximum voltage (p.u.) | Maximum branch loading/rating |
|---|---:|---:|---:|---:|---:|
| Single-voltage distribution | 46 | 23–61 | 0.937681–0.999964 | 0.999223–1.002766 | 0.017596–0.582445 |
| Hierarchical distribution | 7 | 31–79 | 0.960159–0.970546 | 0.999885–0.999968 | 0.522263–0.592602 |
| Transmission | 6 | 57–223 | 0.992065–0.998743 | approximately 1.000000 | 0.128410–0.595491 |

Acceptance uses each model's declared operating limits. The lowest distribution value is not asserted to satisfy a universal 0.95-p.u. lower bound. Distribution loading uses line current/rating; transmission uses branch MVA/rating. The line-loading summary does not replace separate transformer checks in hierarchical models.

Active losses span 0.00816–26.34499 kW in single-voltage distribution, 2.07880–4.64787 kW in the hierarchy models, and 0.12683–2.85049 MW in transmission. They are operating measurements across varied models and demands, not a matched efficiency ranking of the three domains.

![Electrical acceptance measurements](../results/intent_v4/figures/electrical_envelope.png)

### 3.3 A larger transmission example

The new 223-bus case contains 297 active branch connections. Its mean graph degree is 2.6637, maximum degree is five and cycle rank is 75. Minimum voltage is 0.992065 p.u., maximum branch loading/rating is 0.595491 and active losses are 2.85049 MW.

This is a concrete larger meshed AC case. It is not the same model as the earlier 223-bus, 640-MW release example. Bus count alone does not identify a case. Neither example is described as N-1 secure or dynamically stable without the corresponding analysis.

### 3.4 Structural visualization

![Representative actual exported networks](../results/intent_v4/figures/representative_networks.png)

Each panel uses an actual exported model. The gallery exposes chains, branched feeders, physical open alternatives, explicit MV/LV layers and meshed transmission. An explicitly selected open-ring research case remains a simple chain with a physical closing tie; the figure should not imply that this is the typical structure of all urban networks. Topological similarity to real feeders would require separate reference-population comparisons.

## 4. Research-purpose realization and controlled comparisons

### 4.1 Why twelve is useful

The four new purposes add independently inspectable controls: graph structure, spatial load allocation, voltage hierarchy and installation-specific equipment. They complement the existing electrical-use categories. The evidence is the changed model conditions, not the number of names in the catalog.

Purpose-only tasks do not automatically set numerical electrical-response targets. This permits requests such as “prepare an input for my voltage-control algorithm” without forcing the user to specify a derivative or a target ratio. Conversely, requested phenomena such as reverse flow must appear in physical measurements.

### 4.2 Same-network PV comparison

One 61-bus, 900-kW feeder is held physically fixed while three PV ratios are applied:

| PV capacity / original demand | Source active power (kW) | Minimum voltage (p.u.) | Losses (kW) |
|---:|---:|---:|---:|
| 0.0 | 905.8723 | 0.980437 | 5.8723 |
| 0.8 | 180.7732 | 0.991897 | 0.7732 |
| 1.5 | -448.1526 | 0.997876 | 1.8474 |

The sign of source power changes from import to export. Losses decrease as local generation offsets demand and then rise in the exporting condition. The physical model and demand remain fixed, making the comparison interpretable. This is a static capacity comparison, not a time trajectory or a certified maximum-hosting-capacity calculation.

### 4.3 Same-network load comparison

A different 61-bus feeder has 900-kW original demand. Its physical network is fixed while the load multiplier varies:

| Load multiplier | Minimum voltage (p.u.) | Losses (kW) | Maximum line current/rating |
|---:|---:|---:|---:|
| 0.5 | 0.994130 | 1.4572 | 0.152577 |
| 1.0 | 0.988192 | 5.8854 | 0.306467 |
| 1.5 | 0.982184 | 13.3732 | 0.461712 |

Voltage decreases, losses grow and utilization increases under the stated static operating change. These are useful test conditions for a researcher connecting an external algorithm. The generation system is not claiming a new load-flow method.

![Controlled PV and loading comparisons](../results/intent_v4/figures/controlled_comparisons.png)

### 4.4 Spatial demand, voltage layers and equipment

For upstream, uniform and downstream load-allocation examples, normalized load-weighted source hop depths are 0.3187, 0.5125 and 0.6598. The metric is

\[
\bar d_P=\frac{\sum_iP_i\operatorname{dist}_{\mathrm{hop}}(0,i)}
{\sum_iP_i\max_j\operatorname{dist}_{\mathrm{hop}}(0,j)}.
\]

These three examples have different network sizes. They demonstrate that the requested allocation policies are materialized; they are not a controlled estimate of how allocation alone changes losses. The method's within-model policy audit provides the direct check on the chosen transformation.

The 31/53/79-bus hierarchy examples contain explicit MV buses, transformer secondary buses, LV branches and customer connections. Transformer endpoints and voltage bases are rechecked. Installation examples select aerial, direct-burial and ducted products and retain actual impedance/rating records. The equipment plot shows those records rather than arbitrary visualization attributes.

![Construction-specific evidence](../results/intent_v4/figures/construction_evidence.png)

### 4.5 Combined-purpose generation

The three new combined tasks produce:

| Task | Fixed network specification | Combined purpose conditions | Final variants |
|---|---|---|---:|
| Distribution | 41 buses, 360 kW | Voltage/PV research, phase-resolved injections and reconfiguration alternatives | 3 |
| Hierarchical | 67 total buses, 180 kW, three transformers | MV-LV structure, direct-buried LV equipment and voltage-study preparation | 1 |
| Transmission | 197 buses, 900 MW | Topology, power flow and transfer-study preparation | 1 |

All three requests pass final acceptance. Conditions are checked on the same model or the declared frozen-base comparison set, not distributed among unrelated models and described as one successful combined task.

The earlier [combined-request experiment](../results/combined_intents/REPORT.md) supplies additional diagnostic evidence:

- English and Chinese positive combined requests produce six accepted comparison variants in total.
- A restricted low-PV request produces electrically valid models without the requested reverse-flow observation; it remains an unmet phenomenon request.
- A tie prohibition conflicts with the supported reconfiguration preparation and stops without an accepted model.

The latter two are useful evidence that acceptance does not merely report success for every valid AC model. They are not added to the positive-generation numerator.

### 4.6 Implementation corrections revealed by the matrix

The experiment exposed source-scope routing, negated response cues, omitted comparison-axis fields, and differences between requested topology fields and default metadata. Actual single/two-phase supply-edge counts also needed to be observed directly for acceptance. The fixes preserve the intended semantics and declared physical limits.

Eleven affected tasks were rerun. Five already correct models received an acceptance-only refresh, with identical model hashes. Original attempts remain available in the local record. The final targeted regression report contains **319 tests, zero failures and zero errors**. This test count is not an experimental sample size or a claim that the entire repository was tested in that run.

Details: [repair notes](../results/intent_v4/REPAIR_NOTES.md), [verification record](../results/intent_v4/verification.json), and [exact final selection](../results/intent_v4/selection.json).

## 5. Feedback, revision and task-matched baselines

### 5.1 How to test revision

The endpoint should inspect the final requested child model and its parent chain. Verify what changed, what was preserved, whether the action was authorized, whether the native artifact remains usable, and whether the requested final child exists. Intermediate prose or a valid original network is insufficient.

A representative earlier trajectory increases PV capacity from 20% to 40% to 60% on a fixed 23-bus urban feeder while preserving load, topology, geometry and conductors. The second revision uses the first revision as parent. Such a trajectory directly illustrates the value of conversational modification.

The [existing compact final-delivery ledger](../results/final_deliveries.csv) contains 30 accepted execution identities over 15 requests, including ordinary construction, protected revisions and specialized tasks. It is evidence of verified delivered examples, not a substitute for the separate frozen comparison below. The latest twelve-purpose experiment does not independently establish that all outer revision paths are now solved.

### 5.2 Existing shared-tool comparison

The October 20 experiment contains 92 real language-model runs, with two repetitions per applicable task/method. All 15 positive task definitions had feasible witnesses. Repetitions share the physical seed and are not independent networks.

| Method | Ordinary construction | Protected revision | Supported response-task workflow |
|---|---:|---:|---:|
| Single structured plan | 14/16 | Not evaluated | Not evaluated |
| Staged tool workflow | 16/16 | Not evaluated | Not evaluated |
| One-proposal agent | 16/16 | 4/8 | 6/6 |
| Full agent | 16/16 | 4/8 | 6/6 |

The staged workflow is a shared-tool adaptation of staged generation, not a reproduced published method with its original equipment, implementation and reported results. The one-proposal agent can make several internal calls; it is not a one-LLM-call baseline.

The ordinary-construction mean model-call counts are 1.00, 2.00, 4.50 and 4.50 respectively. These results show that shared engineering tools can support usable natural-language construction. They do not demonstrate a success-rate advantage from extra outer orchestration on this task set.

The four failed revision executions per agent arm involved preservation/child-save interpretation and missing final requested artifacts; two full-agent executions timed out. These are interface execution failures despite task feasibility. The current purpose-matrix fixes do not provide a paired retest of those conversation problems. They must not be relabeled successful using unrelated examples.

This comparison is included because it is relevant and already available. No baselines were regenerated for the present documentation update. If the paper claims that the latest implementation improves these revision cases, it needs a new affected-case comparison on both arms under the same updated interpretation/evaluation rules.

Sources: [baseline analysis](../results/baselines/REPORT.md), [numerical summary](../results/baselines/summary.csv), and [method/protocol description](TASK_MATCHED_BASELINES_20261020.md).

### 5.3 Appropriate interpretation for a system paper

The contribution can be useful customizable generation and revision with executable evidence. It does not require a success-rate improvement over every simpler tool workflow. Additional orchestration should be motivated by tasks that need it, and comparisons should expose its cost as well as its capability. The paper should not turn equality on simple tasks into an unsupported superiority claim.

## 6. Explicit electrical-response-conditioned generation

### 6.1 Certified-feasible tasks

The existing response cohort contains 118 tasks on 35 networks with a legal witness certified before search. The hidden witness establishes that an admissible solution exists for the stated construction/response contract; it is not supplied to the search as a candidate or repair action.

The original plan contained 120 tasks on 36 networks. Two tasks failed baseline certification before search. The denominator 118 refers to the certified design set. This is the requested known-feasible evaluation, not a claim that every proposed network or arbitrary language request is feasible.

At least one interval in each task excludes its original reference response. Widths, offsets, action permissions and original conditions remain part of the protocol. Certification does not imply that every task is equally difficult.

### 6.2 Completed response results

| Response | Accepted tasks | Mean search AC calls |
|---|---:|---:|
| Q–voltage | 48/48 | 60.83 |
| P–voltage | 48/48 | 45.83 |
| Transmission power transfer | 22/22 | 33.82 |
| **Total** | **118/118** | Report per response family |

There are 225 response components: 96 Q–voltage, 96 P–voltage and 33 transfer components. All pass full-step and half-step interval checks with protected-property verification. Maximum full/half ratio difference is approximately **1.28953 × 10⁻⁶**.

These results establish the ability of the numerical tools to deliver requested electrical responses on the certified tasks. They are not a fresh 118-task experiment of `research_intent_v4`, and they do not establish 118/118 natural-language conversation success.

The most informative figure places each component's interval and measured ratio beside the original ratio, rather than showing only a bar labeled 100%. Use [component-level data](../results/response_components.csv) and [response-target figure](../results/response_targets.pdf).

### 6.3 What the comparison says about the mechanism

Fixed-compensation and single-action distribution alternatives also attain 48/48 for both P and Q; one-step transmission guidance attains 22/22. Thus this cohort supports response controllability and usable tool capability, but does not isolate a success-rate advantage of conditional compensation.

The conditional mechanism remains meaningful as an explicit construction procedure: joint effects are retained, compensation is conditioned on the primary-modified state, original-reference bounds constrain amplitudes, and AC checks decide acceptance. A manuscript can describe and evaluate this mechanism without claiming that every case requires it.

The separately restricted continuous-subproblem experiment has a different parameterization and should not be mixed into the main 118-task denominator. Its detailed comparison belongs in supplementary material if search efficiency is a paper claim. The present manuscript emphasis remains intent-guided model generation and verified response realization.

Sources: [response experiment analysis](../results/response_comparison.md), [per-task compact records](../results/response_deliveries.csv), and [release evidence summary](../results/summary.json).

## 7. Independent use of exported models

### 7.1 Independent response recomputation

Twelve selected original/generated distribution pairs cover urban/rural cases, 23/37/59/79 buses, 6/10/20 kV and balanced/unbalanced representations. Independent central Q perturbations at full and half steps produce 48 ratios. All satisfy their declared intervals.

The maximum discrepancy from saved response ratios is **4.87066 × 10⁻⁷**. The purpose is to verify that the response is reproducible from callable exported models, rather than existing only in the search program's report.

### 7.2 External static-control experiment

The 24 models are evaluated at load multipliers 0.95, 1.05 and 1.10, with and without the same external static Q controller:

\[
24\ \text{models}\times3\ \text{conditions}\times2\ \text{settings}
=144\ \text{runs}.
\]

All 144 final AC evaluations converge, all 144 saved wrappers reload, and no final voltage/thermal violations occur under those tested settings. Maximum wrapper voltage discrepancy is approximately **2.824 × 10⁻¹¹ p.u.**

Controller outcomes are separate:

| Outcome | Count |
|---|---:|
| Uncontrolled reference runs | 72 |
| Controlled runs reaching the fixed-point criterion | 60 |
| Controlled runs reaching the iteration cap | 12 |
| Controlled runs with actuator saturation | 36 |

Saturation overlaps the controller-status categories; it is not an additional disjoint category. The 12 controller iteration caps do not mean the grid model failed AC convergence. Likewise, a projected fixed point at a bound does not ensure the voltage setpoint is attained.

This evidence establishes callable exports, reproducible response differences and usable external static analysis. It does not establish dynamic stability or that an input response ratio uniquely controls algorithm difficulty.

Sources: [independent ratios](../results/independent_response_ratios.csv), [all static runs](../results/static_reuse_runs.csv), [controller summary](../results/control_summary.csv), and [static-control figure](../results/static_control.pdf).

## 8. Figures, tables and recommended writing

### 8.1 Main-text selection

Use a small number of figures with explicit purposes:

| Figure/table | Message | Data |
|---|---|---|
| Framework diagram | Source-bound intent, domain construction, feedback and delivery | Method Section 3 |
| Representative model gallery | Distribution/hierarchy/transmission and non-round scales | `representative_networks.pdf` |
| Purpose/configuration and electrical table | Actual coverage plus physical acceptance measurements | `requests.csv`, `measurements.csv` |
| Controlled PV/load curves | Research purposes produce useful comparable operating conditions | `controlled_comparisons.pdf` |
| One revision trajectory plus comparison table | Requested change and protected attributes, with actual baseline outcomes | Saved revision and baseline records |
| Response interval plot | Requested versus realized multiport responses | `response_components.csv` |
| Independent reuse plot | Exported models support external analysis | `static_reuse_runs.csv` |

The full twelve-panel atlas, equipment scatter and 39-task table can be supplementary if page limits require. Use actual values and units. A graph-layout figure is a structural illustration, not a geographic authenticity test.

### 8.2 Suggested construction/result paragraph

> The framework was evaluated on 39 natural-language design tasks covering twelve supported research purposes and three combined-purpose requests. The tasks produced 59 evaluated model variants across single-voltage distribution, explicit MV–LV hierarchy and AC transmission networks, with sizes ranging from 23 to 223 buses. All final selected deliveries satisfied their compiled requirements and implemented electrical acceptance checks. Purpose-specific acceptance additionally verified requested phase connections, normally-open alternatives, voltage-layer links, catalog-based equipment or measured reverse flow. The result establishes coverage of these supported constructions; comparison variants share their physical base and are not counted as independent network draws.

### 8.3 Suggested response/reuse paragraph

> Explicit response design was evaluated separately on 118 tasks with pre-certified feasible witnesses. The tool delivered all requested intervals across 225 response components while preserving the applicable original-model constraints. Independent full/half-step recomputation on selected exported pairs reproduced the recorded ratios. The same callable models supported 144 external static-control/reference evaluations with converged final AC solutions. Controller iteration limits and saturation were retained as downstream outcomes rather than conflated with model feasibility.

### 8.4 Claims to retain and claims to avoid

Retain the claims that the system translates supported research purposes into concrete model conditions, provides controllable physical-model outputs, supports authorized modification and explicit response requests, and produces exports with numerical evidence.

Do not state that twelve purpose families imply twelve novel algorithms, that all baseline methods fail where the full agent succeeds, that all real-world language requests are supported, or that these static models automatically execute a complete downstream scientific study. The observed equality of several methods on successful tasks is compatible with a useful open-source tool contribution.

## 9. Data, reproduction and documentation status

The new experiment's primary files are:

- [Experiment report](../results/intent_v4/REPORT.md).
- [39 task records](../results/intent_v4/requests.csv).
- [59 model-variant measurements](../results/intent_v4/measurements.csv).
- [Equipment parameters](../results/intent_v4/equipment.csv).
- [Artifact audit](../results/intent_v4/artifact_audit.json).
- [Source manifest](../results/intent_v4/final_source_manifest.json).
- [Detailed new-matrix supplement](CORE_INTENT_CASE_STUDIES.md).
- [Compact public models and results](../results/intent_v4/README.md).

Rebuild the new figures/tables in the matching workspace without model-provider calls:

```bash
MPLCONFIGDIR=/tmp/gridgen-paper-mpl .venv/bin/python \
  scripts/summarize_core_intent_matrix.py \
  --root experiments/core_intent_matrix_20261021
```

The saved selected records contain original workspace paths. The compact result pack supplies native models and companion files; it is not a standalone installation of the complete software. Fresh live experiments should use a new output directory with the configured local environment. Do not overwrite the evidence used by the paper.

No new provider calls or baseline generation were needed for this documentation revision. Existing results were read and reconciled with the new coverage matrix. The method and case-study entry points are now [METHOD.md](METHOD.md) and this file; older numbered papers and drafts retain their historical status.
