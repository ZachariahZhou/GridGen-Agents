# Optional research intent in customized grid-model generation

Implementation update: 2026-10-21. This note describes the development workspace, not a claim that the release repository has already been updated.

The [core-purpose catalog](COMMON_RESEARCH_INTENTS.md) retains twelve common model-generation purposes, source-backed records, loading/import measurements and explicit downstream boundaries. The active scope excludes state estimation, OPF, contingencies, time-series synthesis, EV/storage studies, protection and dynamics. Ordinary generation and optional response design remain available.

The [combined-purpose extension](COMBINED_RESEARCH_INTENTS.md), retained in the v4 scope revision, checks combined requirements against actual phase injections, normally-open alternative paths and requested measured phenomena, and records user/inferred/default provenance for effective design values.

## 1. Central objective

The system should accept both a model specification and a research purpose. A user can request a network without explaining its intended application. When a purpose is supplied, the language model should propose appropriate, executable model conditions, explain its inferred choices, and deliver evidence from the generated artifacts. A numerical electrical-response target is one possible requirement; it is not mandatory and must not be invented merely because the user mentions voltage-control research.

The contribution should therefore be described as **research-intent-guided, verifiable grid-model construction**, with optional controlled comparisons and optional response-conditioned design. Neither the number of Agent tools nor a predefined list of application labels captures this objective.

A representative input is:

> Compare how PV penetration affects voltage and losses on a 29-bus feeder. Choose useful levels while keeping the network, equipment, and demand unchanged.

The user supplies the scientific question and some constraints. The Agent proposes a reference and contrasting PV levels, records why it chose them, generates a common base network, constructs the variants, and measures their electrical behavior. It does not need the user to write a JSON experiment specification. The resulting cases support subsequent research; they do not establish the performance of an external controller that has not been run.

## 2. Three executable paths

| Path | User input | Agent responsibility | Engineering execution |
|---|---|---|---|
| Ordinary customized generation | Counts, voltage, scene, topology, equipment, injections; purpose optional | Select supported construction fields and disclose assumptions | Distribution, hierarchical distribution, or transmission construction and validation |
| Purpose-driven model or comparison design | A research question, with incomplete implementation detail | Select a suitable representation; propose supported factors and levels; identify fixed quantities, measurements, and downstream work | Ordinary model construction, or same-network PV/load factorial comparison |
| Explicit electrical-response design | A specified response interval or an explicitly selected response protocol | Compile the measurement and modification contract without weakening its requirements | Existing response search, AC evaluation, and final contract verification |

The named voltage-control, static-PV-impact, and transmission-transfer response contracts remain available. They are specialized numerical workflows. General research-purpose interpretation is broader than these three labels, but it can only execute conditions supported by the available tools.

For example, a phase-balancing purpose can motivate phase-resolved modeling and single-phase laterals. It does not require a Q–V response target. A transmission analysis purpose can motivate a meshed positive-sequence AC model. A PV-location comparison cannot currently be executed by the paired PV-capacity/load-level engine; the compiler must report that distinction instead of substituting a different experiment.

## 3. Purpose-to-design representation

Represent the proposed research design as

\[
\mathcal R=(K,D,F,P,M,W),
\]

where:

- \(K\) contains explicit construction requirements and their source evidence;
- \(D\) contains inferred design decisions and their engineering rationale;
- \(F\) contains comparison factors, their levels, and provenance;
- \(P\) identifies quantities preserved across comparison cases;
- \(M\) defines measurements actually supported by the execution tools;
- \(W\) records subsequent work left to the researcher.

This representation is an interface and verification mechanism, not a new optimization algorithm by itself. The implementation extends `DesignIntent` with a typed `research_design` record. Executable research proposals require an objective, an exact input quote, a concise rationale, and measurable outputs. Explicit assignments retain user evidence; inferred assignments retain a reason. Engineering defaults remain visible in the compiled specification and ordinary plan provenance.

For a single constructed model, comparison factors and cross-case preservation lists are empty. Fixed model conditions belong in construction assignments. This separation prevents the planner from confusing a constant input, such as zero PV in one network, with an experimental factor.

For a paired study, each varied axis requires a provenance entry. A user-origin axis must quote actual source text and its numerical levels must occur in that quote. Agent-proposed levels are labeled inferred. Conflicting statements, such as varying load level while claiming that load power is unchanged, are rejected.

Source checks also protect recognized explicit counts, nominal voltages, demand, scene, and phase requirements. They are useful safeguards, but exact quotes and numerical checks are not a formal proof of complete natural-language understanding.

## 4. Executed workflow

```mermaid
flowchart TD
    A[Natural-language request] --> B{Explicit response requirement?}
    B -->|Yes| C[Existing response contract and search]
    B -->|No| D{Research purpose supplied?}
    D -->|No| E[Ordinary construction planner]
    D -->|Yes| F[LLM proposes justified research design]
    F --> G[Schema and source checks]
    G --> H[First seeded distribution construction preview]
    H -->|Construction diagnostic| F
    H -->|Valid proposal| I{Single case or supported comparison?}
    I -->|Single case| E
    I -->|Comparison| J[Common base plus frozen-network variants]
    E --> K[Physical construction and electrical validation]
    J --> K
    C --> L[Final numerical contract acceptance]
    K --> M[Artifact and compiled-requirement audit]
    L --> N[Models, visualizations and evidence]
    M --> N
```

The distribution preview builds the same first seeded network that the execution workflow would build, without claiming AC acceptance. It exposes construction errors such as an inferred number of single-phase laterals exceeding the available leaf buses. That diagnostic enters the bounded proposal-correction loop. The planner may revise inferred choices; explicit source constraints are checked again. Later samples still require their own execution checks.

Research planning permits at most three structured proposal attempts. Ordinary planning retains its existing limit. A failed compiler returns `planning_failed` with `failure_origin=compiler`; this must not be reported as proof that the user's research task is physically impossible.

The Agent-facing `design_research_grid` tool passes the complete request into this workflow. The normal language entry also recognizes research-purpose cues. For purposes outside those routing cues, the Agent can explicitly select the research tool. Routing cues are not themselves the scientific reasoning mechanism: the LLM performs the structured proposal, and deterministic tools enforce the supported semantics.

## 5. Same-network comparison semantics

For each base network, the currently supported comparison axes are installed PV ratio \(\rho\) and load multiplier \(\lambda\). Let \(P_i^0,Q_i^0\) be the original load and \(a_i\) the fixed PV allocation share. The transformation is

\[
P_i(\lambda)=\lambda P_i^0,\qquad
Q_i(\lambda)=\lambda Q_i^0,\qquad
P_{\mathrm{PV},i}(\rho)=\rho P_{\mathrm{base}}^0 a_i.
\]

The PV denominator is original unscaled baseline demand. Consequently, changing load does not silently change installed PV capacity. The effective PV-to-current-load ratio is \(\rho/\lambda\), which is reported separately.

Topology, coordinates, line and equipment parameters, voltage, frequency, phase connections, load locations, and contract capacities remain fixed. The existing generator's allocation and phase rules provide the shares; this update does not introduce a new PV siting algorithm. Automatic repairs are disabled for these variants because changing equipment or demand during a sweep would confound the comparison.

A saved-study reader independently reloads the hash-checked base and variant artifacts. It reconstructs the expected factor transformations, compares actual loads and network fingerprints, and reads actual simulation metrics. Editing a summary cannot make an inconsistent model pass. The Agent and UI use this reader before presenting a verified paired-study handoff.

Available research measurements are minimum and maximum voltage, losses, distribution voltage-unbalance factor where the representation supports it, line/branch loading, and distribution-source active power. Transmission losses are converted from MW to kW for the common output field. Positive-sequence transmission cannot provide a phase-unbalance measurement. The [common-purpose extension](COMMON_RESEARCH_INTENTS.md) defines the domain-specific loading metrics and measured import/export observations.

Acceptance follows the case's declared operating mode. A deliberately requested stress case may be a valid model while violating normal operating limits. Such a result must not be described as normally operating within all limits.

## 6. Evidence and requirement preservation

Each research design saves:

- `brief.json`: the compiled plan, input, model information, correction traces, and design provenance;
- `research_design.json` and `RESEARCH_DESIGN.md`: purpose, decisions, factor origins, rationale, and external work;
- `research_design_acceptance.json`: electrical acceptance, comparison consistency, requested measurements, and compiled-requirement observations;
- actual OpenDSS or MATPOWER models, visualizations, simulation records, and the existing workflow manifests;
- for comparisons, the complete base/variant models, `comparison.csv`, and a study index.

The compiled-requirement audit reuses the existing actual-model observer for user-origin assignments. For a paired study it checks the base specification, then verifies each permitted transformation and the unchanged network. This prevents a plan-level check from being the sole evidence of delivered counts, demand, or phase representation. The audit covers the requirements extracted into the proposal; omitted semantic requirements still require independent evaluation.

The paired-study reader checks artifact integrity and recorded solver evidence. It does not automatically invoke a second solver on every read. The underlying generation/export workflows provide their respective physical checks; an additional independent downstream experiment remains separate evidence.

## 7. What the current integration examples establish

The reproducible runner is `scripts/run_research_intent_examples.py`. It uses the model named in the local `.env`, with bounded calls, and saves inputs, structured model-call traces, generated artifacts, and evaluation summaries. It does not rerun or overwrite the previous baseline study.

The examples cover ordinary generation, purpose-only voltage-control modeling, PV-level comparison, load-level comparison with fixed installed PV, phase-balancing model preparation, transmission modeling for an external analysis, an unsupported placement factor, and the existing explicit-response draft route.

Actual results and observed development failures are recorded under `experiments/research_intent_20261021/`. The final summary is the integration report (retained in the full research workspace). Initial failed proposals remain in separate development directories. These few examples are integration evidence, not a held-out estimate of unrestricted research-intent understanding or a claim of universal success.

Targeted regression tests additionally check that an inferred design cannot override an exact node count, that factor provenance cannot invent a user quote, that contradictory preservation claims fail, that construction diagnostics can correct an inferred phase choice, and that tampered paired artifacts cannot receive a verified handoff.

## 8. Paper positioning and next evaluation

The main argument is that research intent becomes a traceable sequence of **design choices, executable construction, controlled modifications, and artifact-level evidence**. Specified electrical responses are an advanced optional branch of this argument. An Agent proposing sensible experimental conditions is valuable even when a conventional numerical search can satisfy the same response target.

A focused paper evaluation should ask:

1. Does supplying a purpose lead to appropriate model conditions without changing explicit requirements?
2. Can the Agent propose and execute supported comparison groups while avoiding confounding modifications?
3. Are inferred assumptions distinguished from user requirements and unsupported experiments?
4. Do the resulting cases allow a researcher to perform the intended external analysis?

The fourth question needs a separately executed downstream algorithm or expert assessment. Small observed voltage differences do not establish difficult control tasks. More inferred factors do not automatically improve the study. Broad research-purpose interpretation, scientifically appropriate experimental choices, and numerical model validity should be evaluated separately.

The current paired engine does not automate PV-location sweeps, phase-allocation sweeps, network-size sweeps, external controller tuning, OPF, or dynamic stability research. The existing ordinary and specialized tools may support parts of those workflows, but this update does not claim a general autonomous research planner or invent new solvers.
