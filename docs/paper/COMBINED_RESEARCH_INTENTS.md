# Combined research purposes and model-level suitability

Updated: 2026-10-21. Implementation: `research_intent_v4` in the development workspace. The combined-purpose mechanism introduced in v2 is retained; v4 adds four supported construction-focused purposes to the eight electrical-study inputs.

## Research scope

The objective is a power-grid model whose structure, equipment and injections provide the conditions requested by a researcher. Research purpose is optional; explicit electrical-response targets use the existing specialized response-design path. This extension strengthens ordinary and paired model generation. It does not add OPF formulation, controller execution, dynamic simulation or time-series synthesis to the paper's core scope.

The [active catalog](COMMON_RESEARCH_INTENTS.md) contains twelve common model-generation purposes: power flow, voltage control, PV integration, hosting-capacity screening, phase balancing, losses/loading, feeder reconfiguration, transmission transfer, topology analysis, spatial load distribution, MV-LV coordination inputs and line installation. State estimation, OPF, contingencies, time-series synthesis, EV/storage studies, protection and dynamics are outside the core catalog. Its size is not a contribution or an execution-success rate. Explicitly requested static inputs for external studies remain ordinary model generation, without study-specific suitability claims.

## 1. Combined purposes become one compatible design

Consider: "Generate a rural three-phase feeder to compare PV impacts for voltage control and phase balancing, while retaining feeder reconfiguration options."

The design must jointly provide the relevant phase representation, PV comparison levels and normally-open alternative paths. An LLM explanation that mentions all three topics does not establish these conditions.

The structured planner records purposes with exact source evidence. The compiler supplements this list with recognized current source cues, preventing a partial purpose list from erasing another explicit purpose. A purpose found only in negated or noncurrent context is rejected. Representation and domain checks apply to the combined list. Cue coverage remains a bounded guard, not a proof of arbitrary semantic completeness.

If the LLM abbreviates a purpose quote with an ellipsis, the compiler can bind that purpose to an existing current source cue of the same family. The saved record retains both the proposed quote and the exact selected span. This is permitted only when that family is independently present in the current source; absent or negated purposes are not repaired into new intentions. Explicit parameter values and their user-origin evidence are not normalized by this mechanism.

For a reconfiguration purpose, a plan without a tie receives an actionable diagnostic before generation. A phase-balancing purpose requires a phase-resolved representation. A deterministic construction preview checks the actual first seeded network's injections and alternative paths; its errors return to the existing three-attempt structured planning loop. Every delivered sample is subsequently checked again. No preview is claimed as an AC certificate.

Explicit prohibitions take precedence. For example, a switch-based reconfiguration request that also forbids all ties is reported as a conflict within this supported workflow. The system does not remove the purpose or infer permission to add ties. This is a workflow incompatibility, not a general mathematical impossibility result for every reconfiguration formulation.

## 2. Decisions retain provenance and effective values

The saved `decision_trace` records:

- the compiled field and its effective value;
- `user`, `inferred`, or `default` origin;
- the original evidence for user-specified assignments;
- the planner's stated engineering rationale for an inferred choice;
- related purposes, using a disclosed engineering field-to-purpose mapping;
- the requested value and whether the compiler resolved it differently.

The trace includes every supplied assignment and important omitted fields resolved by the compiler. A default/derived value is not relabeled as a user requirement. Field-to-purpose associations are bookkeeping, not an additional LLM inference or scientific proof. Existing source-backed model audits still check the explicit values against delivered artifacts.

Source-level freeze checks protect common explicit demand and PV-capacity constraints even when the LLM forgets to list them in `research_design.preserve`. For example, omitting `load_power` from that list does not authorize lowering demand to obtain reverse flow. The existing paired engine independently freezes network topology, geometry, equipment and phase connections and reloads the actual factor transformations.

## 3. Suitability is checked against model objects and measurements

Let the generated model be \(M\), the original compiled requirements be \(K\), and the supported model prerequisites derived from the requested purposes be \(C\). Delivery acceptance includes

\[
A = A_{\mathrm{model}}\land A_K\land A_{\mathrm{comparison}}
    \land\bigwedge_{c\in C} c(M).
\]

The current prerequisite checks are deliberately concrete:

| Check | Actual evidence | What it does not establish |
|---|---|---|
| Phase-resolved injections | Bus/phase associations and consistency of scalar and per-phase P, Q and PV | A specified VUF, controller difficulty or balancing performance |
| Switching paths | Radial energized graph and at least one nonduplicate, phase/voltage-compatible normally-open tie per model | Post-switch AC feasibility, restoration success or N-1 security |
| PV comparison | Positive PV injection in at least one delivered comparison model | Optimal PV locations or maximum hosting capacity |
| Requested reverse flow | At least one negative measured source-power variant for each base network | Annual export or a general hosting-capacity certificate |

For phase-resolved injections, the sums of the per-phase active, reactive and PV powers must agree with their scalar values. For a usable tie, its distinct endpoints must exist on the connected operating graph, its edge must not duplicate an operating or earlier tie edge, and endpoint voltage and phase compatibility must hold. The existing electrical verification additionally checks the actual normally-open solver states.

Reverse flow is assessed per base network, rather than pooling all variants and allowing one successful network to hide another network's unmet condition. With an import-positive convention, measured source power below a small numerical tolerance establishes export. An explicit low-PV comparison can therefore yield electrically valid models while leaving the requested reverse-flow condition unmet. Its original levels are retained and the condition is reported; the system does not silently widen capacity or reduce demand.

Purposes without one of these specific checks retain the narrower status of base-model and declared-measurement preparation. They do not acquire a claim of comprehensive scientific suitability. The audit contains per-purpose check coverage and actionable advice for unmet conditions.

## 4. Evidence stays attached to the delivered artifact

The final audit reloads verified artifacts and evaluates all samples, including those beyond the conversational reader's ten-sample display limit. A saved model label or explanatory paragraph cannot substitute for phase vectors, tie edges or solver measurements. The UI reload path recomputes the same audit. A failed suitability condition produces an unaccepted handoff even when the electrical model itself is usable.

New design folders store a versioned contract, decision trace, research audit and English `RESEARCH_DESIGN.md`. Historical v1 records remain explicitly marked as lacking this additional suitability evaluation; their original results are not rewritten. Reusing an old planning folder under the v2 compiler requires a new design ID.

## 5. Mixed-phase tie validation correction

The live combined-purpose example exposed an older validation defect: the tie checker required three conductor-status entries for every line, including one- and two-phase active laterals. OpenDSS correctly returned one or two entries for those lines. The physical topology and power flow were valid, but the hard-coded shape check rejected the model.

The checker now requires exactly the actual number of phases on each line, while still requiring all active conductors to be closed, all tie conductors to be open, and tie current to be negligible. Regressions use real OpenDSS solves for one- and two-phase laterals and verify that missing, fabricated or incorrectly open states still fail. No voltage, current or topology acceptance threshold was relaxed.

## 6. Evidence and paper use

The bounded live runner is `scripts/run_combined_intent_examples.py`. It evaluates an English combined-purpose request, a Chinese combined-purpose request, an explicit low-PV reverse-flow request and an incompatible tie prohibition. These have different expected outcomes: valid delivery for the first two, an honest unmet-phenomenon report for the third, and no generation under contradictory supported conditions for the fourth.

Use the [saved experimental report](../results/combined_intents/REPORT.md) for counts, model outputs and regression results. These development examples demonstrate integration and failure handling; they are not a new broad generalization benchmark or a rerun of the previous baselines.

For the method section, the contribution is a traceable connection between combined research purposes, executable model conditions and artifact-level acceptance. For the case studies, show the same requested conditions first in the source text, then in the compiled decisions, and finally in measured model evidence. The added category count and the number of tools should not replace that evidence chain.
