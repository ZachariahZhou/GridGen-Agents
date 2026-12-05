# Electrical-response design

Ordinary generation creates a model satisfying its engineering specification. Response design additionally asks for a measurable electrical response under a declared static perturbation protocol.

Supported task contracts include `voltage_control`, `static_pv_impact`, and `transmission_transfer`. Explicit response plans can specify probes, target intervals, allowable actions, preservation conditions, and search limits. The examples show inputs, not a distributed collection of successful outputs.

```bash
feeder-agents --workspace workspace research-design \
  --plan examples/research_static_pv_impact.yaml --id pv_study
feeder-agents --workspace workspace response-design \
  --plan examples/response_selective_25.yaml --id selective_response
```

A response workflow:

1. Constructs and validates the starting model.
2. Measures the baseline response using explicit ports and perturbation sizes.
3. Proposes authorized changes such as equipment replacement or bounded geometry changes.
4. Evaluates candidate response and engineering constraints with AC calculations.
5. Rechecks the selected model against the original reference targets and unchanged properties.

Coupled proposals can compensate for the effect of one action on another target. Their applicability depends on the response type, topology, and allowed actions. A wider action space does not ensure a solution, and exhausting a search budget is not proof that a target is mathematically infeasible.

Permission changes are explicit inputs. The implementation must not silently loosen a frozen topology, injection, device restriction, or geometry bound. Read the final status and per-target gaps; a useful partial candidate is not a successfully completed response contract.

These are static model-construction and sensitivity checks. They do not supply an external controller, certify dynamic stability, or establish that a response target uniquely determines downstream algorithm difficulty.
