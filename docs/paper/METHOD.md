# Research-Intent-Guided Power Grid Model Generation: Detailed Method

Documentation revision: **2026-10-21**. Research-purpose contract: **`research_intent_v4`**. This document describes the 2026-10-21 curated publication snapshot, with English presentation and package version `0.2.0`. Its research-purpose implementation updates the earlier M102 publication.

Companion: [Case studies and numerical evidence](CASE_STUDIES.md). Implementation details below were checked against the workspace source. Equations express the implemented procedures or explicitly identified local interpretations; they do not introduce unimplemented optimization guarantees.

## 1. Research objective and paper organization

### 1.1 The problem addressed

The objective is to construct and revise a usable synthetic power-grid model from a researcher's natural-language requirements. Users may specify network properties directly, explain a research purpose, or request a particular measured electrical response. They need not provide all generator parameters or a numerical response target.

The system links three levels of customization:

1. **Property-controlled construction:** requested bus count, voltage, load, topology, phase representation, equipment conditions and export format become a verifiable model.
2. **Research-purpose-guided construction:** an optional purpose is translated into justified model conditions and, when appropriate, controlled comparison cases.
3. **Electrical-response-conditioned design:** an explicit response request adds a measurement protocol, target intervals and authorized model modifications.

The first two levels are complete and useful outputs. The third is an optional extension. A voltage-control research purpose alone does not authorize inventing a sensitivity interval. A model containing normally-open ties can support subsequent reconfiguration research without the system having solved a switching optimization problem.

The object is a **research model**, not an implementable utility construction plan. Physical feasibility, consistent parameters and usable exports are required under the declared checks. Exact replication of a utility population, optimal investment planning, protection coordination and dynamic certification are different objectives.

Suggested working title:

> **An Agentic Framework for Research-Intent-Guided Power Grid Model Generation**

The open-source tool can be emphasized in the abstract and contribution list. The framework name or tool count should not substitute for the technical account of requirement preservation and executable model construction.

### 1.2 Contribution statements supported by the implementation

- **A usable generation tool:** a training-free language interface coordinates domain generators, electrical evaluation, feedback and OpenDSS/MATPOWER delivery across distribution and transmission representations.
- **Traceable research-intent realization:** source-bound requirements and justified inferred conditions are carried into generation and checked against saved model evidence, including combined purposes and controlled comparisons.
- **Authorized response-conditioned revision:** where requested, physical candidate construction and numerical acceptance coordinate coupled electrical responses while preserving unamended requirements and modification bounds.

These are system and method contributions. LangChain integration, twelve category labels, memory storage and AC power flow are supporting mechanisms. They are not separately presented as novel algorithms. Claims that the search is universally superior or that the memory improves with use require their own comparative evidence.

### 1.3 Recommended main-text structure

| Section | Main question | Material in this detailed document |
|---|---|---|
| II. Problem Formulation and Framework | What is generated, under which requirements? | Sections 2–3 |
| III-A. Source-Bound Intent Compilation | How does language become an executable contract? | Sections 4–5 |
| III-B. Engineering-Based Grid Construction | How are physical models actually constructed? | Sections 6–8 |
| III-C. Model Evaluation and Feedback | How are errors detected and repaired without changing the request? | Sections 9–10 |
| III-D. Optional Response-Conditioned Design | How are coupled electrical responses adjusted? | Section 11 |
| III-E. Verified Delivery and Experience | What is delivered and what can be reused? | Sections 12–13 |

The detailed text is intentionally longer than a Transactions method section. The manuscript can retain the central equations, one framework figure and two algorithms, moving source mappings and exact interface details to supplementary material.

## 2. Model, contract and acceptance definitions

### 2.1 Model representation

Represent a synthetic grid as

\[
\mathcal M=(\mathcal V,\mathcal E_{\mathrm{phys}},\boldsymbol s,
\boldsymbol x,\Theta,\mathcal I,\rho).
\]

Here \(\mathcal V\) contains buses; \(\mathcal E_{\mathrm{phys}}\) contains available lines and transformers; \(s_e\) is branch status; \(\boldsymbol x\) contains design coordinates when used; \(\Theta\) contains equipment parameters; \(\mathcal I\) contains load/generation injections and their connections; and \(\rho\) identifies the domain, voltage layers and phase representation.

The energized graph is

\[
\mathcal G_{\mathrm{on}}=(\mathcal V,
\{e\in\mathcal E_{\mathrm{phys}}:s_e=1\}).
\]

A radial distribution model may contain normally-open physical ties. Its physical graph can therefore contain cycles while its energized graph remains a tree. A transmission model normally has a meshed energized graph. These properties must be checked on the appropriate graph.

For phase-resolved distribution, an injection is attached to a bus and a valid phase set:

\[
\mathcal I_{i\phi}=(P^{\mathrm L}_{i\phi},Q^{\mathrm L}_{i\phi},
P^{\mathrm{PV}}_{i\phi}),\qquad \phi\in\Phi_i.
\]

Phase connectivity is a model property, not a display label. Balanced transmission uses positive-sequence bus injections instead. Drawing coordinates may be replaced by a graph layout without changing electrical lengths or parameters.

### 2.2 Executable contract

Let \(u\) be the immutable current user request and \(c\) the relevant project context. Compilation produces

\[
K=(H,P,A,D,S,J),
\]

where:

- \(H\): explicit construction and operating requirements;
- \(P\): protected properties, especially for revision and paired cases;
- \(A\): authorized actions and their bounds;
- \(D\): required artifacts and measurements;
- \(S\): original-source evidence and field provenance;
- \(J\): optional research-purpose explanation and model conditions.

A requirement record can be written

\[
r_j=(f_j,o_j,v_j,\omega_j,e_j),
\]

with field \(f_j\), comparison operator \(o_j\), value \(v_j\), origin \(\omega_j\) and source evidence \(e_j\). Origins distinguish user requirements, inferred choices and defaults. An inference can choose an unspecified parameter; it cannot change an explicit number or grant permission to modify a protected saved model.

### 2.3 Ordinary generation and response generation

Ordinary construction seeks any model satisfying

\[
H(\mathcal M)=1,\qquad
F(\mathcal M;K)=1,\qquad
D(\operatorname{Export}(\mathcal M))=1,
\]

where \(F\) is the implemented structural and electrical acceptance predicate. It is not a claim of satisfying every possible engineering criterion.

An explicit response request additionally defines a protocol \(\Pi\), response vector \(\boldsymbol z\), and intervals:

\[
\ell_j\le z_j(\mathcal M;\Pi)\le u_j,
\qquad j=1,\ldots,m.
\]

For revision from \(\mathcal M_0\), the new model must also obey \(A\) relative to that original reference and preserve every unamended element of \(P\). A finite search that misses a target is an unmet search result; it is not a proof that the feasible set is empty.

### 2.4 Counts and granularity

An exact bus count means the actual number of model buses, including source and zero-injection junctions. Loads, customers, service connection points and buses are not interchangeable. Exact counts are authoritative. If no count is given, the planner can choose a supported size, record why, and disclose that choice. A range or approximate count must not silently become an unrelated exact count.

The principal representations are:

| Representation | Objects | Native evaluation/export |
|---|---|---|
| Single-voltage distribution | Aggregate load sites and optional phase-resolved laterals/ties | OpenDSS; balanced compatible cases can use a MATPOWER adapter |
| Hierarchical distribution | MV buses, explicit transformers, LV trunks and customer injections | Phase-resolved OpenDSS |
| Transmission | Positive-sequence AC buses, generators, lines and optional voltage layers | PYPOWER evaluation, MATPOWER `.m` export |

An unbalanced feeder request does not automatically require a customer-level hierarchy. Conversely, a hierarchy request cannot be fulfilled by assigning two voltage labels to buses without transformers.

## 3. Framework and execution roles

### 3.1 Five main stages

The main workflow has five stages: **interpret and compile; construct; evaluate; revise when needed; verify and deliver**. Research-purpose inference belongs to compilation. Response design is an optional loop after a valid reference model is available.

```mermaid
flowchart TD
    U[Original request and saved project context] --> C[Compile requirements and optional research purpose]
    C --> G[Engineering construction tools]
    C --> X[Explain conflict or unsupported required operation]
    G --> E[Structural and AC electrical evaluation]
    E -->|Unmet checks and authorized edits| R[Diagnose and propose bounded revisions]
    R --> E
    E -->|Valid reference and explicit response request| Q[Response measurement and authorized search]
    Q --> V[Final requirement and artifact verification]
    E -->|Ordinary or purpose-guided task accepted| V
    V --> O[Model files, visualizations and evidence]
    V -->|Unmet check within available budget| R
    R -->|No accepted candidate within scope| N[Retain diagnosis and unmet requirements]
    O --> M[Verified experience records]
    M -. Advisory retrieval .-> R
```

### 3.2 Actual agent/tool responsibilities

The outer interface uses LangChain `create_agent` with tools and a LangGraph SQLite checkpointer. The single-feeder execution workflow also has an explicit LangGraph `StateGraph`: `generate → simulate → evaluate → repair/publish`. Hierarchical, transmission and response workflows contain their own bounded program control. It would be inaccurate to describe every generator or evaluator as an autonomous LLM agent.

| Role | Responsibility | Implementation character |
|---|---|---|
| Language coordinator | Interpret the full request and select available tools | LLM with source-bound tool middleware |
| Structured planner | Produce typed assignments, requirements and research design | LLM proposal plus deterministic validation |
| Engineering constructor | Generate buses, branches, equipment and injections | Python algorithms and catalogs |
| Evaluator | Obtain physical measurements and check requirements | Solver plus deterministic predicates |
| Feedback proposer | Choose permitted corrections from diagnosed failures | Tool-specific heuristics or optional LLM selection |
| Delivery reader | Recover, inspect and expose saved results | Deterministic artifact handling |

The same configured language model may serve several reasoning roles. The current default outer session has model/tool-call limits; experiment runners can configure separate wall-clock and interpretation budgets. These are execution safeguards, not mathematical convergence guarantees.

### 3.3 Language model configuration

`configured_model` reads the project environment through the existing configuration mechanism and uses an OpenAI-compatible LangChain client. No model name should be assumed from an old manuscript. The October 21 twelve-purpose experiment recorded **qwen3.7-plus**. The live experiment name is evidence about those calls, not a permanent restriction on the framework.

## 4. Source-bound interpretation and planning

### 4.1 Preserve the actual request

The source binding retains the complete user request, including prohibitions, units, quantity statements, requested exports and revision instructions. An outer tool call cannot replace it with an easier paraphrase that drops a constraint. Historical examples and quoted requirements must be distinguished from current instructions.

The routing layer separates current or bounded affirmative clauses from negative/reference clauses. This matters for statements such as “do not invent a sensitivity target”: the words “sensitivity target” must not activate response search. The October 21 revision also distinguishes the imperative “prepare a reference for power-flow research” from a description of a historical reference model.

Routing cues identify the likely workflow; they do not themselves solve semantic interpretation. The LLM still selects concrete supported fields and explains relevant inferred choices.

### 4.2 Typed plan and requirement ledger

The plan uses domain-specific typed schemas and supported fields. Compilation verifies schema validity, units and ranges, source evidence, explicit count consistency, representation compatibility and conflicts between assignments and protected requirements.

For example, a structured radial topology may specify only `family=comb`. The verifier compares the fields actually requested. It does not invent an explicit branch-count requirement from a default value omitted by the user. If the user specifies a branch count, it remains binding. Unknown topology fields or a wrong topology family still fail.

Planning faults produce structured diagnostics. A correction can repair missing arrays or malformed fields, but it must preserve the source-bound requirements. Malformed LLM output is not classified as a contradiction in the user's research question.

### 4.3 Three outcomes before physical execution

1. **Executable request:** a valid supported plan is available.
2. **Conflicting requirements:** explicit clauses cannot be simultaneously implemented under the selected contract; explain the conflict and request an amendment where necessary.
3. **Unsupported required operation:** the requested deliverable requires a missing capability; report that boundary explicitly.

These outcomes differ from a later search failure. For example, prohibiting all ties while requesting the current tie-based reconfiguration preparation is a conflict with the supported preparation recipe. It does not prove that every conceivable reconfiguration study is impossible.

### 4.4 Provenance of effective values

The research-design record explains which conditions came from the user, which were inferred from the stated purpose, and which were inherited defaults. Explanations refer to actual effective plan values. A stale proposed value cannot be retained as the explanation for a different compiled model.

This record provides an inspectable rationale, not hidden chain-of-thought. It supports review of such decisions as selecting phase-resolved injections for phase-balancing research or adding eligible normally-open alternatives for reconfiguration preparation.

## 5. Optional research-purpose compilation

### 5.1 The twelve-purpose catalog

The active catalog contains twelve purposes. They are overlapping supported uses, not mutually exclusive physical network classes.

| Family | Conditions the tools can provide | Evidence to inspect | External work not implied |
|---|---|---|---|
| `power_flow` | Base network, reasonable parameters and declared measurements | Actual model and electrical evaluation | A new power-flow algorithm |
| `voltage_control` | Appropriate distribution representation and injection conditions | Voltages, phase information where selected | Automatically optimized or dynamically validated controller |
| `pv_integration` | PV devices/capacity and optional capacity comparisons | Actual PV injection, voltage and source power | Arbitrary inverter dynamics |
| `hosting_capacity` | Disclosed finite PV-level screening | Measured acceptance at each level | Certified global maximum hosting capacity |
| `phase_balancing` | Phase-resolved loads and compatible lateral connections | Bus/phase injections and actual supply phases | An optimal phase-switching policy |
| `loss_loading` | Base or paired load-level models | Losses, voltage and loading | Globally optimal loss reduction |
| `network_reconfiguration` | Radial energized model and usable normally-open alternatives | Connectivity, phase-compatible ties and alternate paths | A solved optimal switching sequence or post-switch security |
| `transmission_transfer` | Meshed AC model and suitable injection/observation setup | Branch flows and generator conditions | Universal N-1 or transient-stability certification |
| `topology_analysis` | Supported graph families and model-scale choices | Actual graph connectivity, degree and cycles | Proven match to all real-grid populations |
| `load_distribution` | Explicit spatial allocation policies | Actual nodal powers and load-depth descriptors | A learned spatial demand distribution |
| `voltage_hierarchy` | Explicit MV–transformer–LV–customer structure | Connected layers and correctly rated transformer endpoints | Detailed utility planning or neutral-displacement analysis |
| `line_construction` | Compatible LV products and installation conditions | Catalog impedances, ratings and construction metadata | Installation design certification |

The last two currently use the hierarchical generation route. Several purposes share the same tools. The value of the catalog lies in mapping purposes to inspectable conditions and appropriate outputs, not in increasing the label count.

### 5.2 Research design record

A purpose-guided plan records the source purpose, objective, purpose families, concrete assignments, engineering rationale, optional varied factors, preserved quantities, requested measurements and downstream work. The source quote remains in its original language; newly generated explanations are English in the current workflow.

When no research purpose is present, the ordinary generation route remains valid. When a purpose is present without a numerical response requirement, `response_target` remains null. An inference such as “provide three PV capacity levels for comparison” is different from inventing a requirement that sensitivity increase by 20%.

### 5.3 Combined purposes

For several compatible purposes, the planner selects one set of model conditions satisfying their combined prerequisites:

\[
\mathcal C_J=\bigcup_{j\in J}\mathcal C_j,
\qquad H\cup\mathcal C_J\text{ must be consistent}.
\]

This is an interface-level condition composition, not a theorem that the set is complete for the downstream science. Source cues supplement an incomplete LLM purpose list; otherwise a partially recognized request could appear successful while omitting one purpose.

For a rural three-phase PV/voltage/reconfiguration study, the same model must have phase-resolved injections, the declared PV conditions, a radial energized graph and compatible ties. Explicit bans override inferred additions. If reverse flow is requested, a positive PV capacity alone does not suffice: measured source active power must show export under the declared case.

### 5.4 Controlled comparisons on one physical base

The paired engine currently supports two scalar axes: PV capacity ratio \(\alpha\) and load multiplier \(\lambda\). For a fixed base model,

\[
P^{\mathrm L}_i(\lambda)=\lambda P^{\mathrm L}_{i,0},\qquad
Q^{\mathrm L}_i(\lambda)=\lambda Q^{\mathrm L}_{i,0},
\]

and the total PV capacity is defined relative to unscaled original demand:

\[
\sum_i P^{\mathrm{PV}}_i(\alpha)
=\alpha\sum_i P^{\mathrm L}_{i,0}.
\]

The physical topology, geometry, equipment and phase connections remain fixed across the comparison variants. Repairs are disabled for those variants so a load/PV effect is not confounded by an undocumented conductor change.

Both top-level arrays are mandatory: a fixed-demand PV comparison uses one `load_scales` value equal to 1; a fixed-PV load comparison uses one PV-ratio value. Factor records and actual axes must agree. Duplicate copies of a fixed level are not new experimental conditions. Changing topology, PV position, network size or installation is not an implemented paired axis; those require separate designs rather than a mislabeled scalar comparison.

### 5.5 Scope of the active catalog

State estimation, OPF/dispatch, contingency execution, time-series synthesis, EV/storage study planning, protection and dynamics are excluded from this twelve-purpose catalog. Separate daily-scenario tools remain in the codebase, but time-series generation is not part of this paper's current core method or the new coverage experiment. A static model can be supplied for a researcher's explicitly external analysis without claiming dedicated suitability or execution of that analysis.

## 6. Distribution model construction

### 6.1 Construction order

`generate_feeder` resolves node/load semantics, builds topology and coordinates, assigns load placement and shape, adds requested ties, applies the scene profile, assigns phases, selects equipment, and records the final design evidence. Several layout branches are available. It would be inaccurate to say that every distribution model is generated by the same minimum spanning tree or that OpenDSS generates the topology.

OpenDSS evaluates the constructed electrical model. The Python generators create its buses, branches, parameters and injections.

### 6.2 Distance-bounded spatial tree

For the spatial-MST branch, use supplied coordinates or a seeded jittered lattice. Urban/rural defaults influence the lattice aspect ratio when it is not specified. Candidate edges satisfy

\[
\mathcal E_c=\{(i,j):\ell_{\min}\le
\|\boldsymbol x_i-\boldsymbol x_j\|_2\le\ell_{\max},\ i\ne j\}.
\]

Spatial buckets avoid comparing every pair when local bounds suffice. If the candidate graph is disconnected, construction fails explicitly; it does not silently relax the requested maximum distance. Otherwise,

\[
T=\arg\min_{T'\text{ spanning tree of }(\mathcal V,\mathcal E_c)}
\sum_{(i,j)\in T'}\|\boldsymbol x_i-\boldsymbol x_j\|_2.
\]

This solves a length-minimizing candidate-tree problem. It is not a minimum-cost electrical planning problem. Lines are oriented from the source using a breadth-first traversal, and their lengths come from the coordinates.

### 6.3 Structured topology families

The explicit `structured_radial` branch provides:

- **Long trunk:** one chain containing the requested non-source nodes.
- **Multi-branch:** split non-source nodes among a specified or default number of source-rooted chains.
- **Comb:** allocate a trunk fraction, select distinct trunk anchors and distribute remaining nodes among lateral chains.
- **Balanced tree:** assign parents using a bounded branching factor.
- **Irregular tree:** choose parents from a seeded set of nodes with remaining child capacity.
- **Open ring:** construct a radial chain and a normally-open closing tie.

For balanced branching factor \(b\), the integer-index construction uses

\[
\operatorname{parent}(i)=\left\lfloor\frac{i-1}{b}\right\rfloor,
\qquad i=1,\ldots,N-1.
\]

Structured geometry uses the family-specific embedding and a seeded segment step. The family is a research construction choice. An open ring is not asserted to be the generic shape of a real urban feeder. More realistic-looking diversity can use empirical-tree, village and other supported layouts instead of forcing every request into this family.

### 6.4 Reference-conditioned and village layouts

The empirical-tree branch uses reference-derived structural information; the rural-village branch represents settlement grouping and associated feeder connections. Reference-conditioned load placement is another distinct option: it estimates load occupancy and samples positive loads conditioned on reference child-count/depth categories. If a user fixes the bus count, the fixed count remains authoritative.

These mechanisms transfer statistical priors and supported structural features. They do not copy a utility network or establish exact distributional fidelity. A paper should distinguish the provenance of reference statistics from a separate experimental comparison of generated versus reference networks.

### 6.5 Positive load allocation and conservation

The ordinary initial allocation uses seeded positive heterogeneous weights and normalizes them to the selected total:

\[
P_i=P_{\Sigma}\frac{w_i}{\sum_k w_k},\quad w_i>0,
\qquad Q_i=P_i\tan(\arccos\mathrm{pf}).
\]

Floating-point residual correction keeps the declared total consistent. In the simple base allocation PV follows the declared ratio; later supported allocations retain explicit bus/phase connections. Separate random streams for spatial choices, equipment and demand reduce unintended changes when only one parameter is varied.

The configurable load-shape transformation uses normalized source hop depth

\[
d_i=\frac{\operatorname{dist}_{\mathrm{hop}}(0,i)}
{\max_k\operatorname{dist}_{\mathrm{hop}}(0,k)}.
\]

For downstream/upstream concentration \(\gamma\), the implementation reweights the existing positive allocation:

\[
\widetilde w_i=P_{i,0}\exp(\sigma\gamma d_i),\qquad
P_i=P_{\Sigma}\frac{\widetilde w_i}{\sum_k\widetilde w_k},
\quad \sigma\in\{+1,-1\}.
\]

It rescales each load's Q, PV and contract-kVA consistently. Uniform allocation equalizes total demand at each positive load site, accounting for multiple loads at a site. The default heterogeneous mode retains the incoming allocation. Directional weighting changes aggregate association with source depth; it does not imply that every farther individual load is larger.

One interpretable descriptor is

\[
\bar d_P=\frac{\sum_i P_i d_i}{\sum_iP_i}.
\]

The current transformation is an explicit synthetic hypothesis, not a learned demand generator. It preserves total demand and occupancy while exposing a useful research control.

### 6.6 Phase assignment

The phase module assigns valid phases to buses, lines and loads, creates phase powers, and sizes phase-compatible equipment. Single- and two-phase lateral requests require compatible supply paths. Actual terminal supply edges are counted during artifact observation; a metadata declaration alone cannot establish that laterals exist.

For a radial network, phase compatibility requires each supplied injection to be reachable through conductors containing the required phase. A branch phase set must not introduce an unavailable upstream phase. Aggregate P/Q and PV connections remain consistent with the phase-level data.

The representation supports phase-resolved static studies, not an unrestricted four-wire neutral-displacement or dynamic inverter model. Such distinctions belong in the model representation and artifact assumptions.

### 6.7 Scene and equipment selection

Urban/rural context influences the chosen supported layout, engineering profile, load categories and installation policy. It does not imply “urban equals underground” or “rural excludes underground.” Explicit user choices and compatible catalog profiles take priority over defaults.

Equipment is selected as a compatible parameter tuple rather than by independently inventing resistance, reactance and rating. Relevant conditions include voltage, conductor phase representation, construction method and estimated current. The optional joint weighting also considers observed length/equipment associations and a transparent voltage-drop surrogate:

\[
w_c\propto L_c(\ell,\mathrm{role})
\exp[-(\widehat{\Delta v}_c/b_e)^2].
\]

Here \(L_c\) is the code's smoothed empirical length weight, \(\widehat{\Delta v}_c\) is a conservative impedance/current sizing proxy, and \(b_e\) is the allocated drop budget. This expression guides catalog selection; it is not an AC-feasibility certificate. Full evaluation follows construction.

Source catalog records and transfer assumptions are preserved. The claim is engineering-plausible parameters with traceable sources, not exact device-population calibration for every voltage, region or construction type.

## 7. MV–transformer–LV–customer construction

### 7.1 Explicit hierarchy and node budget

The hierarchy generator creates the MV graph, selects transformer taps, creates transformer secondary buses and LV branches, and then connects customer injection buses. With \(N_{\mathrm{MV}}\) MV buses, \(T\) transformers, \(B\) LV branch junctions per transformer and \(U\) customer buses, the implemented base count is

\[
N=N_{\mathrm{MV}}+T(1+B)+U.
\]

The planner resolves this arithmetic against an exact requested total instead of treating the user count as the number of customers. Each transformer provides an explicit MV/LV link with matching primary and secondary voltage bases.

### 7.2 Customer allocation and connections

Positive customer weights are normalized to total demand. Phase counts use the configured weights with remainder allocation, followed by seeded ordering. Transformer and LV-branch customer groups are explicit.

Supported customer-connection patterns include terminal services, distributed public taps and mixed taps. A distributed public connection point can carry an ABC through conductor while hosting a single-phase customer injection. Thus customer phase and conductor phase count are different properties. These patterns do not add invisible buses to satisfy the count.

### 7.3 Transformer sizing

For each transformer, the code evaluates demand and PV by phase. Its initial rating requirement follows the worst-phase loading estimate:

\[
S_{\mathrm{req}}=\frac{3}{m}
\max_{\phi}\left\{\frac{P_\phi}{\mathrm{pf}},
P^{\mathrm{PV}}_\phi\right\},
\]

where \(m\) is the configured loading margin. A sourced rating at least as large as this estimate is selected; compatible records at that rating retain their recorded impedance/loss provenance. No suitable rating produces an explicit construction failure, not a fabricated unlimited transformer.

The implementation applies documented source-frequency and connection transfers. The initial sizing formula is a heuristic; OpenDSS transformer loading, voltage and unbalance checks remain decisive.

### 7.4 LV line equipment and validation

When installation-specific selection is requested, the LV selector uses supported aerial-bundle, direct-burial or ducted products. Each selected line retains phase impedance matrices, current rating, installation identity and catalog provenance.

The research-suitability audit checks actual LV lines and their equipment, not merely an `installation` string in the planner explanation. It also checks transformer endpoints against bus voltage bases. The general `multi_voltage` and `documented_lv_equipment` conditions are finite model prerequisites; they do not prove compliance with every regional installation standard.

## 8. Transmission construction

### 8.1 Graph, voltage layers and generation locations

Transmission construction creates a supported spatial mesh or an explicitly requested alternative. Adjacent voltage layers are connected by explicit transformer links. Loads are normalized positive weights; generator injections and capability limits are represented in MATPOWER arrays.

Explicit generator buses are preserved. When unspecified, the current constructor starts with the slack site and selects additional sites by farthest-first graph-hop coverage:

\[
v_{k+1}=\arg\max_{v\notin S_k}
\min_{s\in S_k}\operatorname{dist}_{\mathrm{hop}}(v,s),
\]

with deterministic tie breaking. This distributes default sources through the graph. It uses no AC siting optimization and is not a guarantee of reactive feasibility.

### 8.2 Physical-unit line parameters

Voltage-compatible line profiles provide joint R/X/C/current-rating values. For length \(\ell\), parallel circuit count \(n\), line-to-line voltage \(V_b\) and system base \(S_b\),

\[
Z_b=V_b^2/S_b,\qquad
r_{pu}=\frac{r'\ell}{nZ_b},\quad
x_{pu}=\frac{x'\ell}{nZ_b},
\]

\[
b_{pu}=2\pi f c'\ell nZ_b,\qquad
S_{\mathrm{rate}}=\sqrt{3}V_bI_{\max}n.
\]

Capacitance units are converted before use. Transformer impedances are converted from equipment base to system base, and taps remain explicit. The model checks recompute these relationships against equipment evidence.

A universal fixed X/R ratio is not imposed. However, parts of the catalog use declared engineering families and weights; the method does not claim every profile frequency was learned from real assets.

### 8.3 DC screening and AC acceptance

Lossless DC flows guide initial profile/circuit sizing, with bounded circuit counts. This is a preliminary sizing step. Final AC evaluation includes voltage, branch loading, generator P/Q limits and finite numerical values.

Where allowed by the specification, bounded local voltage-setpoint initialization can address isolated nominal reactive violations. It changes only authorized voltage controls within declared bounds and records the AC trials; it does not enlarge generator Q capability. If voltage control is prohibited, that action is skipped. Default initial generator placement and relocation of an existing protected model are separate permissions.

## 9. Evaluation, suitability and final acceptance

### 9.1 Evaluation layers

The verification chain separates:

1. **Representation:** typed fields, valid references, phase/bus assignments and matrix structure.
2. **Structure and parameters:** connectivity, appropriate energized topology, voltage-layer links, equipment and unit consistency.
3. **Electrical solution:** AC convergence, finite values and declared operating limits.
4. **User requirements:** exact quantities, prohibitions, protected properties and requested formats.
5. **Research conditions:** finite prerequisites and measured phenomena implied by the supported purpose contract.
6. **Artifact usability:** consistency of saved model, recorded result and native export; independent export recomputation when required by the verification protocol.

AC convergence alone cannot establish all six layers. Likewise, an LLM statement that a model is valid is not numerical evidence.

### 9.2 Electrical quantities

The physical solver enforces the applicable network equations. In compact complex notation,

\[
S_i=V_i\overline{\sum_jY_{ij}V_j}.
\]

For unbalanced distribution, voltage and admittance are phase-resolved. Acceptance additionally checks the configured voltage interval and thermal ratings. Distribution line loading uses current/rating; transmission branch loading uses apparent-power/rating. These should not be pooled as an identical physical statistic. Transformer loading and generator capability have their own checks.

Voltage limits are task/model settings. The new coverage set includes a valid case below 0.95 p.u. under its declared limits; therefore the paper must not state that every accepted case satisfies a universal 0.95–1.05-p.u. band.

### 9.3 Purpose-specific evidence

Important examples are:

- reconfiguration preparation checks a radial energized graph and phase-compatible normally-open alternatives;
- phase studies inspect actual phase-resolved injections and supply connections;
- reverse-flow requests check measured negative source active power;
- hierarchy requests check explicit transformer connections and matching voltage bases;
- installation requests inspect actual LV conductor records and electrical parameters.

For generic power-flow preparation, electrical/model validity may be the entire requirement. A model-purpose category does not need an invented special metric to appear sophisticated.

### 9.4 Final endpoint and diagnostic outcomes

The primary endpoint is the correctness and usability of the **final requested saved model**. Recoverable intermediate tool or formatting errors do not invalidate a correct final delivery. A correct parent or intermediate artifact cannot substitute for a missing requested final revision.

Successful rejection of a contradictory or unsupported task is a diagnostic result, not a generated-model success. A physically valid model that fails a requested reverse-flow condition remains an unmet research request. These distinctions keep the evaluation aligned with what the user actually asked to receive.

## 10. Feedback, authorized modification and memory

### 10.1 Evidence-guided diagnosis

Feedback combines actual numerical violations, structural findings and requirement failures. The diagnosis identifies the affected component, observed value, required bound and available action types. This supplies a concrete basis for adjustment instead of relying on an unconstrained natural-language judgment.

Planning correction, electrical repair and response search are different loops. The first repairs invalid specifications, the second seeks an electrically acceptable model, and the third targets an additional measured response. Each has its own permitted edits and stop conditions.

### 10.2 Original-reference protection

For original model \(\mathcal M_0\), a candidate \(\mathcal M'\) must satisfy

\[
\operatorname{Allowed}(\mathcal M_0,\mathcal M';A)=1,
\qquad P(\mathcal M')=P(\mathcal M_0),
\]

except for explicitly amended properties. Geometry and device-count limits are compared against the original model across all rounds. Repeated individually small edits cannot accumulate beyond an original-reference bound.

Examples include maximum changed conductors, maximum node displacement, branch-length change, reconnection count and conserved load redistribution. Expanding the scope requires an explicit amendment or an already authorized stage. “Try harder” alone is not new permission.

### 10.3 Local topology edits

Eligible radial branch reconnection can provide additional electrical adjustment directions. A candidate must preserve connectivity, radiality, phase compatibility and relevant original requirements, then pass electrical checks. Reconnection is optional and bounded; increasing the action space does not guarantee better finite-budget search.

Ties used as research alternatives are not automatically closed by the generator. Post-switch feasibility requires an actual switching/evaluation task and cannot be inferred from the mere existence of a tie.

### 10.4 Memory layers

The system has conversation checkpoints, saved-model lineage, planning/experience records, and a stricter verified feedback memory for supported workflows. These layers should not be conflated with training a new language model.

The verified hierarchy feedback memory checks action replay, parent progression, saved measurements and contract consistency before ingestion. Retrieval is isolated by a signature including configuration, code, solver and equipment identities; file hashes guard against changed evidence. Stored improvement/rejection counts can inform subsequent proposals.

This verification uses action replay and saved solver-measurement consistency; it is not automatically a fresh independent solver run. Retrieved lessons remain advisory. They cannot relax requirements, authorize a new action, or replace the current numerical checks. The present paper does not claim measured autonomous self-evolution merely because the memory mechanism exists.

### 10.5 Native solver isolation

OpenDSS execution is isolated in a persistent subprocess so native state is not shared unsafely across changing application threads. Parallel experimental tasks run in separate processes. Worker errors are surfaced as failed evaluations rather than concealed as numerical nonconvergence. Solver-call accounting is attached to the supported public evaluation boundary.

## 11. Optional electrical-response-conditioned design

### 11.1 Measurement protocol

A response probe declares perturbation type, injection/withdrawal groups, monitored buses or branches, phases where relevant, step size and aggregation. Distribution P/Q perturbations balance through the source. Transmission transfer probes specify disjoint injection and withdrawal groups.

For a scalar injection amount \(h\), a central-difference response has the form

\[
r_j(\mathcal M;h)=\operatorname{Agg}_j
\left(\left|\frac{y(\mathcal M,+h)-y(\mathcal M,-h)}{2h}\right|\right),
\]

where \(y\) is monitored voltage or branch power and the implementation defines group distribution and units. The available aggregates include mean absolute and maximum absolute response. For baseline-relative targets,

\[
z_j(\mathcal M)=\frac{r_j(\mathcal M;h)}{r_j(\mathcal M_0;h)}.
\]

The original denominator, ports, phases and sign conventions remain fixed. Near-zero or invalid reference responses must be handled by the protocol rather than silently changing the reference.

### 11.2 Interval gap and candidate acceptance

For an interval \([\ell_j,u_j]\), the unnormalized distance is

\[
g_j(z)=\max(\ell_j-z,0,z-u_j),
\]

with the omitted side excluded for one-sided targets. Implemented scoring may normalize gaps to compare components. In all cases, final acceptance checks each actual interval, not only a small aggregate score.

Candidates are screened for authorized edits, physical validity and protected properties. Search budgets and candidate limits remain explicit. Baseline, search, export and final-verification AC work should be recorded separately when comparing algorithms.

### 11.3 Shared-path physical guidance

In a radial distribution graph, a monitored bus and an injection bus interact through their shared source path. A simplified voltage-response proxy uses sums of R or X along those shared paths, with the appropriate monitored/injection aggregation. This captures why changing one line can affect several ports.

The proxy guides proposals; it is not the exact three-phase AC Jacobian. Phase coupling, nonlinear operating changes and reactive effects still require solver evaluation. Candidate construction retains the effects on all requested ports and preserves different action directions. Physical duplicates are removed before the candidate quota is filled, so equivalent edits do not displace useful alternatives.

### 11.4 Conditional compensation

Suppose a primary action changes the proxy vector to \(\boldsymbol p\). For an eligible second geometric action with positive scale \(s\), the path proxy is

\[
\widehat z_j(s)=p_j+k_j(s-1).
\]

The intercept is the state **after the primary action**. Compensation is therefore sized for the joint modification, rather than computed around the pre-action state.

A short derivation makes the scope precise. Write the eligible proxy after the primary action as a weighted sum of fixed per-length impedance coefficients and edge lengths:

\[
\widehat z_j=\sum_e c_{je}L'_e.
\]

For the second action's eligible edge set \(E_b\), let \(L_e(s)=sL'_e\) on \(E_b\) and \(L_e(s)=L'_e\) otherwise. Then

\[
\widehat z_j(s)=\underbrace{\sum_e c_{je}L'_e}_{p_j}
+(s-1)\underbrace{\sum_{e\in E_b}c_{je}L'_e}_{k_j}.
\]

Overlap is handled through the primary-modified lengths \(L'_e\). Fixed topology, fixed equipment, fixed eligible proxy weights and linear length scaling are required. The implementation limits this affine compensation to eligible mean-response geometric actions. It does not apply the same statement to maximum aggregation, arbitrary rewiring or the full nonlinear AC response.

### 11.5 Legal amplitude interval and finite candidates

Each target provides a proxy condition

\[
\ell_j\le p_j+k_j(s-1)\le u_j.
\]

For nonzero \(k_j\), target endpoints and the target midpoint give candidate scale values. The proposal set also includes available legal interval endpoints, so an ideal unconstrained scale outside permission does not automatically discard a useful boundary action.

Geometry bounds remain relative to the original network. For example,

\[
(1-\delta_e)L^0_e\le L_e(s)\le(1+\delta_e)L^0_e
\]

constrains the second action after accounting for the first. Node-displacement and other geometric checks may further restrict eligibility. Analytic bounds are used where available; remaining constraints are screened on the candidate. A finite set of intersections/endpoints is not a complete solution of every constrained geometric problem.

### 11.6 Adjustment-authority interpretation

For two local action directions, a first-order interpretation is

\[
\begin{bmatrix}\Delta z_A\\\Delta z_B\end{bmatrix}
\approx
\begin{bmatrix}a_A&b_A\\a_B&b_B\end{bmatrix}
\begin{bmatrix}u\\v\end{bmatrix}.
\]

If \(b_B\ne0\), approximately preserving B requires

\[
v\approx-\frac{a_B}{b_B}u,\qquad
\Delta z_A\approx\left(a_A-b_A\frac{a_B}{b_B}\right)u.
\]

Similar directional ratios leave little selective adjustment authority. This explains why shared and local paths, different compatible equipment and permitted topology changes can matter. It is a local interpretation and diagnostic; it is not a global infeasibility proof or a guarantee of controllability.

### 11.7 Search-state management

The response tool supports several selectors and monotone/archive strategies. The archive can retain electrically feasible alternatives within a bounded increase in total response gap while keeping the best verified state separately. Intermediate response components may trade off. It is incorrect to claim componentwise non-deterioration for every archive state.

Measured AC changes can calibrate incremental proposal gains. The search loop still accepts only candidates satisfying the applicable physical and permission conditions. If broader preauthorized stages are used, stage scopes and accumulated work remain recorded. The method does not claim that more permissions or a staged policy must always be more efficient.

### 11.8 Transmission response guidance

Transmission candidate screening uses the current reactance network and DC transfer estimates to evaluate eligible circuit changes and supported lookahead. AC transfer measurement remains authoritative. The radial shared-path affine argument is a distribution subproblem mechanism; it should not be presented as the transmission algorithm.

### 11.9 Final verification and three finite task contracts

The selected model is remeasured at full and half perturbation steps and checked against all intervals and protected properties. This checks finite-difference consistency under the declared protocol; it is not a proof of dynamic behavior.

Three specialized task contracts add a finite intervention:

| Contract | Response measurement | Additional finite experiment |
|---|---|---|
| `voltage_control` | Q-to-voltage response | Declared external Q support |
| `static_pv_impact` | P-to-voltage response | Existing PV off/on |
| `transmission_transfer` | Transfer-to-branch-power response | Balanced finite MW transfer at fixed Q |

These contracts are distinct from the twelve purpose-only catalog labels. The shared name `voltage_control` does not mean that every voltage-control purpose invokes response optimization. Current multiport response tasks are expressed most precisely through the structured response interface; arbitrary prose is not claimed to compile reliably into every multiobjective experiment.

## 12. Algorithms and deliverables

### Algorithm 1. Research-intent-guided model generation

```text
Input: original request u, optional saved parent/context c, declared budgets
Bind u to the tool boundary; determine current instructions and prohibitions
Route to ordinary construction, purpose-guided construction, revision,
  or an explicitly requested response/task workflow
Propose a typed plan and source-bound requirement records
While a correctable planning fault exists within the planning budget:
  diagnose the fault, constrain the correction, and recompile against u
If requirements conflict or a mandatory operation is unsupported:
  return the explanation without claiming successful generation
Choose the domain constructor and instantiate the model
Evaluate structure, parameters, electrical solution and requirements
While checks are unmet and permitted repair work remains:
  diagnose from actual evidence
  construct legal candidates relative to the protected original
  evaluate and retain an admissible improvement under the tool policy
If an explicit response contract exists:
  run Algorithm 2 on the valid reference model
If paired factors were requested:
  create variants on the frozen physical base and evaluate each
Verify final requirements, research conditions and saved artifacts
Return accepted models and evidence, or explicit unmet requirements
```

### Algorithm 2. Authorized response-conditioned revision

```text
Input: original model M0, fixed protocol, target intervals, permissions A
Validate M0 and measure original response references
Initialize current/best state and optional bounded archive
For each permitted search round:
  retain multiport response effects and available action directions
  form single/joint candidates; compute eligible conditional amplitudes
  enforce original-reference bounds and deduplicate physical candidates
  screen/rank candidates and execute the budgeted AC evaluations
  update proxy calibration and monotone/archive state as configured
  if a candidate meets all targets, perform final verification
  if full/half-step verification and all contracts pass, deliver it
Stop at the declared limit; retain the best evidence and unmet components
```

The pseudocode summarizes existing routes. It does not imply every request passes through every optional branch or that the LLM numerically constructs each candidate itself.

### 12.1 Delivered artifacts

A normal delivery includes the structured brief, research-design record when present, model JSON, native OpenDSS or MATPOWER files, electrical results, requirement/suitability acceptance, design evidence and visualization. Revision outputs include parent identity and actual changes. Response outputs include protocol, references, target components, selected actions, work accounting and final verification.

The 12-purpose result pack contains final models and compact evidence rather than every candidate or memory database. Full development traces remain in the workspace. Secrets and `.env` are excluded.

### 12.2 Reproducibility and plotting

Physical seeds, source fingerprints, solver/catalog identities and exact task definitions support replay. A model seed does not make an LLM call deterministic. Statistical repetitions of language calls should therefore be distinguished from independent physical network seeds.

Publication plots use graph layouts where appropriate. Model coordinates and electrical lengths remain unchanged. Network figures are rendered from actual exported graphs; visual neatness is not evidence of power-system realism or feasibility.

## 13. Method-to-evidence mapping

| Claim | Direct evidence | What it does not establish |
|---|---|---|
| Twelve purposes can drive actual model generation | October 21: 39 tasks, 59 model variants; requirements and recorded physical evidence rechecked | Universal language accuracy or twelve independent algorithms |
| Purpose combinations preserve relevant conditions | Three new combined tasks plus the earlier combined-request diagnostic set | Arbitrary combinations or complete downstream suitability |
| Explicit responses can be realized | Existing 118 certified tasks, 225 response components | A new 118-task rerun of this documentation revision |
| Exports are callable by independent analysis | Existing independent response and static-control reuse cohorts | Universal controller performance or dynamic stability |
| Outer orchestration can support revision | Existing final-delivery examples and task-matched conversation records | That the newest purpose matrix retested all multi-turn revision failures |

The [case-study document](CASE_STUDIES.md) retains the actual denominators and comparison outcomes. Its central endpoint is usable final models, not the absence of every intermediate tool error.

## 14. Implementation map

Paths below are relative to the repository root.

| Functionality | Primary source |
|---|---|
| Outer model client, tools, conversation checkpoint | `src/feeder_agents/agent.py` |
| Original-request binding and tool boundary | `src/feeder_agents/agent_boundary.py` |
| Request interpretation and execution routing | `src/feeder_agents/design.py`, `source_intent.py` |
| Purpose catalog and research compilation | `src/feeder_agents/research_catalog.py`, `research_intent.py` |
| Requirement ledger and artifact semantics | `src/feeder_agents/requirement_contract.py`, `research_case.py` |
| Purpose-specific model acceptance | `src/feeder_agents/research_suitability.py` |
| Distribution construction and topology | `src/feeder_agents/generation.py`, `topologies.py`, `calibrated.py`, `settlements.py` |
| Load placement and depth reweighting | `src/feeder_agents/load_placement.py`, `load_shapes.py` |
| Phases and equipment | `src/feeder_agents/phases.py`, `equipment.py`, `joint_equipment.py` |
| Hierarchy and LV catalogs | `src/feeder_agents/hierarchy.py`, `hierarchy_structure.py`, `lv_equipment.py` |
| Transmission physical construction | `src/feeder_agents/transmission_model.py`, `transmission_topology.py`, `transmission_equipment.py` |
| Execution graph and isolated native solver | `src/feeder_agents/workflow.py`, `dss_worker.py` |
| Response schema, search and protection | `src/feeder_agents/response_schema.py`, `response_design.py`, `response_search.py`, `response_authority.py` |
| Physical response proposals | `src/feeder_agents/response_distribution.py`, `response_candidates.py` |
| Specialized finite research tasks | `src/feeder_agents/research_schema.py`, `research_tasks.py` |
| Verified feedback experience | `src/feeder_agents/verified_memory.py` |
| Twelve-purpose experiments and analysis | `scripts/run_core_intent_matrix.py`, `scripts/summarize_core_intent_matrix.py` |

For source/schema details, use [purpose scope](COMMON_RESEARCH_INTENTS.md), [research-intent compilation](RESEARCH_INTENT_GENERATION.md) and [combined purposes](COMBINED_RESEARCH_INTENTS.md). Historical numbered method drafts remain useful implementation-development records, but this document is the current paper-method entry point.
