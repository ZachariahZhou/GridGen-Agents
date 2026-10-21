# Core research intents for grid-model generation

Updated: 2026-10-21. Development-workspace scope: `research_intent_v4`.

The active catalog contains **twelve common model-generation purposes**. Eight concern common electrical-analysis inputs; four concern topology, spatial demand, voltage hierarchy and documented line installation. The goal is to deliver a grid with the structure, parameters, injections and verified operating conditions needed for a study. These are twelve application labels, not twelve independent algorithms. A generated model is not a completed downstream research algorithm.

Research intent is optional. Ordinary customized generation remains available without a purpose. Specified electrical responses are an optional advanced requirement, not something inferred automatically from every research question. The [combined-purpose mechanism](COMBINED_RESEARCH_INTENTS.md) retains source evidence, decision provenance and model-level suitability checks.

## Retained purposes and concrete deliveries

| Core purpose | Model conditions and output | What remains external |
|---|---|---|
| Power-flow analysis | Distribution or transmission model; requested size and injections; verified base-state electrical results | Benchmarking a researcher's own solver |
| Voltage and reactive-power control | Appropriate voltage/phase representation and loading; voltage measurements; optional explicitly specified Q-voltage response | Control law, actuator implementation and controller performance evaluation |
| Static PV integration and reverse flow | PV-equipped models; supported distribution PV-capacity comparisons on a common network; measured voltage, loading and import/export | PV-location sweeps and time-varying inverter operation |
| PV hosting-capacity screening | A disclosed finite set of PV levels with voltage and loading checks | A certified maximum capacity across operating conditions |
| Three-phase imbalance and balancing | Phase-resolved distribution topology and load/PV injections; applicable imbalance observations | Reassignment/control optimization; a guaranteed imbalance target unless separately supported and specified |
| Losses and equipment loading | Reasonable equipment and demand; losses and branch-loading measurements; supported distribution load-level comparisons | Loss-minimizing dispatch or equipment optimization |
| Feeder reconfiguration | Radial energized network and compatible normally-open tie branches, verified in generated objects | Switching optimization and service-restoration execution |
| Transmission power transfer | Meshed static transmission model, generator/load placement and branch limits; optional explicitly specified transfer response | Transfer-capacity certification and security-constrained dispatch |
| Topology and structural benchmarking | Supported radial/meshed topology, explicit node count, exported connectivity and degree statistics | External graph algorithms; matched controls for causal topology comparisons |
| Spatial load-distribution effects | Uniform/upstream/downstream distribution loads or dispersed/concentrated transmission demand; exact requested total | An optimization of load placement or a paired spatial-policy sweep |
| MV-LV coordination inputs | Explicit medium voltage, distribution transformers, low voltage and customers; voltage bases, ratings and phase connections | Coordinated control or multilevel planning optimization |
| Line installation and equipment parameters | Hierarchical LV overhead/directly buried/ducted products with impedance matrices, ampacity and source provenance | Thermal transients, economic optimization or paired installation sweeps |

PV hosting-capacity screening is a specific use of the PV-level comparison engine; it is not an additional maximum-capacity solver. In paper figures it can share a subsection with PV integration. Voltage-control, static-PV-impact and transmission-transfer numerical response contracts remain available as advanced workflows.

## Purposes removed from the core catalog

State estimation, OPF/economic dispatch, contingency/N-1 analysis, time-series synthesis, EV/storage studies, short-circuit/protection and dynamic stability no longer appear as supported purpose families in the planner or its structured proposal schema. They require additional data, components or executors beyond the paper's static-model focus.

Boundary recognition remains so the Agent can explain an excluded request. These entries supply no design recipes. They must not be relabeled `other` to imply support. If a researcher explicitly requests only a static network for an external study, ordinary model generation remains possible without a claim of study-specific suitability. Mandatory unsupported execution cannot be silently deferred to the researcher.

Existing daily-scenario tools remain separate optional utilities. This scope change does not delete historical code or experimental evidence, and those utilities are not counted among the twelve core purposes.

## Purpose-to-model workflow

1. Preserve explicit counts, units, exclusions and modification permissions from the source request.
2. Use the active catalog as guidance and let the LLM propose supported model conditions with reasons.
3. Record each core purpose with an exact source quote. Combine compatible purposes in one design or one controlled comparison set.
4. Compile assignments and factors. Distinguish user requirements, inferred choices and defaults.
5. Check construction prerequisites in the seeded preview; return actionable errors to the bounded planning loop.
6. Generate models, execute selected comparisons and reload the exported artifacts.
7. Check electrical feasibility, original requirements and supported research prerequisites against those artifacts.

For example, a rural feeder for PV voltage-control research with reconfiguration options combines phase/injection decisions, PV-capacity variants and normally-open alternative paths. It does not require a separate network for each purpose. Explicit PV bounds, fixed load and prohibited modifications remain binding even when a requested phenomenon cannot be achieved.

## Measurements and acceptance

The available common observations are voltage extrema, losses, branch loading, distribution source power and applicable voltage-unbalance factors. Distribution loading is line current divided by its rating; transmission loading is apparent branch power divided by its rating. Missing evidence is unavailable, not zero. These loading definitions should not be pooled as identical cross-domain statistics.

Positive distribution source active power denotes import; negative power denotes export. A requested reverse-flow comparison needs actual negative source power, not just a high PV-capacity label. The audit retains an unmet research condition even if each underlying electrical model is valid. Transformer loading is not included in the common distribution line-loading metric.

A converged model cannot by itself certify controller performance, optimality, maximum hosting capacity, N-1 security or dynamic stability. These are statements about what evidence has been produced, not additional hurdles for delivering ordinary valid models.

## Evidence and paper organization

The original eight purposes have model examples across the initial intent experiments (retained in the full research workspace), historical coverage experiments (retained in the full research workspace) and [combined-purpose experiments](../results/combined_intents/REPORT.md). The historical fifteen-category report remains unchanged: seven requests were executed and eight were drafts. Voltage-control model evidence also appears in the initial and combined-purpose experiments. Reorganizing the catalog does not turn historical drafts into successful model deliveries.

`scripts/run_common_intent_examples.py` requests one physical generation per core purpose. The broader `scripts/run_core_intent_matrix.py` configures three distinct networks per purpose and three combined-purpose requests: 36 category tasks plus three combination tasks. These cover rural/urban distribution, hierarchy, and 57/137/157/197/223-bus transmission models. The [matrix report](../results/intent_v4/REPORT.md) and CSV tables provide actual outcomes and model counts. PV/load variants share a base and are not counted as independent networks.

The prior eight-purpose scope revision passed 136 targeted checks. Its verification record (retained in the full research workspace) is historical; the new matrix retains its own tests, requests, source manifests, artifact rechecks and live results.

The paper can organize examples around:

- basic controllable generation and power-flow feasibility;
- study-conditioned distribution models, including PV/voltage, phase imbalance, reconfiguration and loading;
- transmission models and power transfer;
- combined intents and optional explicit electrical-response design.

There is no need for twelve separate paper sections. Group purposes by the question answered: requirement-controlled generation, research-conditioned model properties, controlled operating comparisons, and optional response design. Each section should establish a concrete capability using exported models and measurable evidence.

Implementation: `research_catalog.py`, `research_intent.py`, `research_language.py`, `research_suitability.py`. Regression coverage includes core scope, excluded-family rejection, source evidence, external static-model reuse, combined-purpose construction, electrical results and exported-model verification. See also [purpose-to-design methodology](RESEARCH_INTENT_GENERATION.md).
