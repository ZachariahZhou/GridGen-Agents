# Twelve-purpose model-generation coverage: method and case-study writing

Current paper entry points: [detailed method](METHOD.md) and [integrated case studies](CASE_STUDIES.md). This document remains the focused twelve-purpose experiment supplement.

Date: 2026-10-21. Development implementation: `research_intent_v4`.

## 1. Why twelve purposes

Eight purposes already covered common electrical-study inputs. Extending to twelve adds four supported construction questions: topology, spatial load distribution, explicit MV-LV layers, and installation-specific line equipment. These additions change inspectable model conditions; they do not merely rename voltage-control or PV examples.

The catalog is an interface between research language and engineering procedures. Its size is not a novelty measure. In particular, PV integration and hosting-capacity screening share the paired PV engine, and MV-LV coordination and line-installation preparation share the hierarchical generator. The paper should claim broad, verifiable customization, not twelve distinct generation algorithms or twelve autonomous downstream solvers.

The seven excluded advanced families remain outside the core: state estimation, OPF/dispatch, contingency analysis, time-series synthesis, EV/storage studies, protection and dynamic stability. A researcher can still use an ordinary exported model as an input to their external work.

## 2. Experiment questions and design

The matrix answers three concrete questions:

1. Can each supported purpose result in an actual exported model rather than a prose-only plan?
2. Do the generated artifacts contain the requested study conditions, while preserving explicit model requirements?
3. Can multiple purposes constrain one compatible model or one controlled comparison set?

Each of the twelve purposes has three configurations. Three additional requests combine purposes, producing 39 natural-language tasks. The inputs include urban/rural distribution, explicit three-phase injections, single-phase laterals, MV-transformer-LV-customer models, overhead and underground equipment, and 57/137/157/197/223-bus transmission models. Distribution examples use 23/37/41/61 buses; hierarchical examples use 31/53/67/79 buses. Two configuration prompts are in Chinese; the remainder are in English. Explanations and figures are written in English.

The live model is **qwen3.7-plus**, read from `.env`. Each configuration uses a specified construction seed and one generated base network. The Agent selects unspecified supported parameters and comparison levels. PV and load-level tasks each produce three variants of their own frozen base network. Ordinary tasks produce one model. These configurations are a development coverage set, not an estimate of unrestricted semantic accuracy or a large repeated-sampling benchmark.

Each remote model call has a 60-second timeout, with a 300-second outer task limit. Up to three subprocesses run concurrently. The supervising threads never execute OpenDSS; each solver runs in its own worker process. No baseline experiments were rerun.

## 3. What is verified

The outer entry is `design_from_request`, followed by normal delivery handling and independent artifact reload. The acceptance record includes electrical feasibility, source-backed compiled requirements, intended purpose coverage, traceable decisions and no invented numerical response target. Actual graph sizes are checked again when building the result tables.

Model-level suitability uses concrete evidence:

- phase studies: bus/phase injection consistency and actual single/two-phase lateral counts;
- reconfiguration inputs: a radial energized graph and compatible normally-open alternatives;
- PV reverse flow: measured negative source active power, with original demand and user limits preserved;
- MV-LV coordination inputs: explicit transformer links and matching primary/secondary voltage bases;
- installation studies: actual LV conductors with impedance matrices, current ratings, installation metadata and catalog provenance;
- topology and load-distribution inputs: supported design controls validated against model objects, with graph and demand-depth statistics exported for interpretation.

The overall claim remains bounded. It is not a claim of controller performance, maximum hosting capacity, optimal switching, calibrated population realism or universal scientific suitability. A missing response target is intentional for these purpose-only tasks.

## 4. Final delivered outcomes

| Purpose | Accepted tasks | Evaluated model variants | Requested bus counts |
|---|---:|---:|---|
| Power flow | 3/3 | 3 | 23, 37, 137 |
| Voltage control inputs | 3/3 | 3 | 23, 37, 61 |
| Static PV integration / reverse flow | 3/3 | 9 | 23, 37, 61 |
| PV hosting-capacity screening | 3/3 | 9 | 23, 37, 61 |
| Three-phase balancing inputs | 3/3 | 3 | 23, 37, 61 |
| Losses and loading | 3/3 | 9 | 23, 37, 61 |
| Feeder reconfiguration inputs | 3/3 | 3 | 23, 37, 61 |
| Transmission power transfer inputs | 3/3 | 3 | 57, 137, 223 |
| Topology benchmarking | 3/3 | 3 | 23, 37, 157 |
| Spatial load distribution | 3/3 | 3 | 23, 37, 61 |
| MV-LV coordination inputs | 3/3 | 3 | 31, 53, 79 |
| Line installation and parameters | 3/3 | 3 | 31, 53, 79 |
| Combined purposes | 3/3 | 5 | 41, 67, 197 |
| **Total** | **39/39** | **59** | **23–223** |

The 59 cases comprise 46 single-voltage distribution variants, seven hierarchical models and six transmission models. They correspond to 39 selected base-network designs. Comparison construction baselines are not counted again. This is 100% final delivery on this stated development set, not proof of 100% success on arbitrary future language or network requirements. Original attempts and exact final evidence paths remain available locally.

The final targeted regression suite passed **319 tests**. The source fixes concern requirement interpretation and observation, rather than weakening electrical limits. Existing models used for acceptance-only refresh retained identical model hashes.

## 5. Electrical and structural evidence beyond pass counts

Across all accepted single-voltage distribution variants, the minimum-voltage values span 0.937681–0.999964 p.u. and the maximum-voltage values span 0.999223–1.002766 p.u. Maximum line current/rating spans 0.017596–0.582445. Acceptance uses each model's declared voltage limits; the minimum is not claimed to satisfy a universal 0.95-p.u. bound.

Hierarchical models have minimum voltages of 0.960159–0.970546 p.u. and maximum line current/rating of 0.522263–0.592602. The common line-loading statistic excludes transformers; transformer acceptance remains part of hierarchical electrical validation.

Transmission models have minimum voltages of 0.992065–0.998743 p.u. and maximum branch apparent-power/rating of 0.128410–0.595491. These are valid base cases, not deliberately near-collapse or N-1-secure cases. Distribution current ratios and transmission apparent-power ratios should not be treated as identical physical statistics.

### Same-network PV behavior

The 61-bus, 900-kW PV example retains its physical network and load while the Agent selects three capacity ratios:

| PV / original demand | Source active power (kW) | Minimum voltage (p.u.) | Losses (kW) |
|---:|---:|---:|---:|
| 0.0 | 905.8723 | 0.980437 | 5.8723 |
| 0.8 | 180.7732 | 0.991897 | 0.7732 |
| 1.5 | -448.1526 | 0.997876 | 1.8474 |

The sign reversal establishes actual export. Losses decrease and then rise as the injection passes local demand; this is a measured operating contrast on one physical network, not a time trajectory or a maximum-capacity result.

### Same-network loading behavior

A different 61-bus base has 900-kW original demand. Its load-level comparison gives:

| Load multiplier | Minimum voltage (p.u.) | Losses (kW) | Maximum line current/rating |
|---:|---:|---:|---:|
| 0.5 | 0.994130 | 1.4572 | 0.152577 |
| 1.0 | 0.988192 | 5.8854 | 0.306467 |
| 1.5 | 0.982184 | 13.3732 | 0.461712 |

This supports controlled operating comparisons: the physical model is fixed while injections vary as declared. It does not establish a new load-flow algorithm.

### Construction-oriented purposes

The upstream, uniform and downstream load-distribution examples have normalized load-weighted source depths of 0.3187, 0.5125 and 0.6598. This descriptor is the demand-weighted hop distance divided by maximum source hop distance. The examples differ in size and geometry, so the numbers illustrate the selected policies; they cannot isolate a causal loss difference between policies.

The hierarchy examples contain 31, 53 and 79 total buses, including all MV, transformer-secondary, LV branch and customer connection buses. The line-installation examples select overhead, directly buried and ducted products, retaining catalog evidence rather than inventing a single constant impedance ratio.

The 223-bus transmission example contains 297 active branch connections, mean node degree 2.6637, maximum degree five and cycle rank 75. Its voltage range is 0.992065–1.000000 p.u.; maximum branch loading/rating is 0.595491 and active losses are 2.85049 MW. This provides a concrete larger model beyond small feeder examples.

## 6. Figures and recommended paper placement

Five figure groups are available in PDF and PNG:

1. `purpose_coverage`: twelve purposes by three configurations, with actual model counts and bus counts.
2. `electrical_envelope`: voltage extrema and loading versus network size, separated by domain.
3. `controlled_comparisons`: measured PV and load-level effects on frozen networks.
4. `representative_networks`: twelve actual exported models, rendered with graph layouts rather than geographic constraints.
5. `construction_evidence`: demand-depth descriptors, explicit voltage layers and selected equipment parameters.

A concise paper can use three case-study subsections: broad generation coverage and physical feasibility; research-conditioned properties and controlled comparisons; combined-intent generation. Optional numerical response design should retain its own earlier dedicated evidence rather than being inferred from this matrix. Put the full 39-request table and native models in supplementary material.

The strongest conclusion is that common research requests can be turned into checkable model conditions and usable exports across different physical representations. A fair baseline comparison remains necessary for a claim of superiority over another method. More category labels alone do not establish that superiority.

## 7. Data and reproduction

[Full experiment report](../results/intent_v4/REPORT.md), [request table](../results/intent_v4/requests.csv), [electrical/graph data](../results/intent_v4/measurements.csv), [equipment data](../results/intent_v4/equipment.csv), and [repair notes](../results/intent_v4/REPAIR_NOTES.md).

Live runner: `scripts/run_core_intent_matrix.py`. Artifact-only summary and figures: `scripts/summarize_core_intent_matrix.py`. Existing-model acceptance refresh: `scripts/recheck_core_intent_cases.py`. The project `.env` is required only for fresh live calls and is never included in the result package.
