# Architecture

GridGen-Agent separates language-based interpretation from engineering construction. A request is compiled into a typed specification and a requirement ledger; tools build numerical models; electrical and requirement checks determine whether a model can be delivered.

```mermaid
flowchart TD
    U[User request and optional parent model] --> A[LangChain conversational agent]
    A --> C[Requirement compilation and diagnostics]
    M[Project-scoped verified experience] --> C
    C --> P[Typed plan and modification permissions]
    P --> G[Engineering construction tools]
    G --> D[Distribution: LangGraph workflow]
    G --> T[Transmission: AC construction workflow]
    D --> V[OpenDSS validation]
    T --> W[PYPOWER validation]
    V --> Q[Requirement and preservation checks]
    W --> Q
    Q -->|Supported repair within permissions| R[Bounded repair or revision]
    R --> G
    Q -->|Passed| E[Export, reload, and deliver]
    Q -->|Unresolved| F[Explicit unmet requirements]
    E --> M
```

## Conversational layer

`agent.py` creates a LangChain `create_agent` with typed tools and a LangGraph SQLite checkpointer. `agent_boundary.py` keeps the complete original request available when a tool call is produced. Model-call and tool-call limits bound a turn. `tool_json_schema.py`, `mechanical_planning.py`, and the planning modules normalize supported representation differences without granting new permissions or changing explicit quantities.

The `chat` entry point invokes this tool-using agent. The `design` entry point invokes the request compiler directly. Both use the same construction and acceptance modules; they are different interfaces, not different generators.

## Specifications and requirements

`schemas.py`, `hierarchy.py`, and `transmission.py` define model-family schemas. `request_contract.py`, `requirement_contract.py`, and `source_review.py` connect user requirements to observable model properties. Conflicting or unsupported requirements remain visible. A compiled plan is not itself evidence that the output meets the request.

`research_intent.py`, `research_catalog.py`, and `research_suitability.py` map supported study purposes to model conditions. The system distinguishes user-provided requirements, inferred conditions, and defaults. Research suitability is checked against available model and solver evidence, not prose alone.

## Engineering construction

Distribution construction includes topology, spatial organization, load allocation, phase continuity, and equipment selection. `workflow.sample_graph()` implements generation, simulation, evaluation, bounded repair, and publication as a LangGraph state graph. Hierarchical generation adds explicit MV/LV transformers and customer connections.

Transmission construction uses a separate balanced AC representation, generator and branch parameters, and PYPOWER checks. It exports MATPOWER numeric tables. The system does not assume that transmission and distribution share identical topology or acceptance rules.

OpenDSS execution uses isolated/lifecycle-aware solver helpers. Exported models are checked before delivery, and the public audit utility can independently reload them afterward.

## Protected modification

`revisions.py`, `hierarchy_feedback.py`, and `transmission_feedback.py` operate on saved parent models. A revision specifies permitted actions and properties that must remain unchanged. Candidate edits must satisfy the applicable protection and electrical checks. Geometry changes, equipment replacement, and local reconnection are separate permissions.

`response_design.py` adds an optional search layer for specified electrical-response intervals. This is separate from ordinary model generation. See [response design](response-design.md).

## Module map

| Responsibility | Main modules |
|---|---|
| Conversational tools and checkpoints | `agent.py`, `agent_prompt.py`, `agent_boundary.py` |
| Request compilation | `design.py`, `adaptive_planning.py`, `mechanical_planning.py` |
| Acceptance contract | `requirement_contract.py`, `request_contract.py`, `source_review.py` |
| Distribution generation | `generation.py`, `workflow.py`, `schemas.py` |
| MV/LV construction | `hierarchy.py`, `hierarchy_workflow.py` |
| Transmission construction | `transmission.py`, `transmission_model.py` |
| Electrical checks | `simulation.py`, `evaluation.py`, `dss_worker.py` |
| Protected revisions | `revisions.py`, `hierarchy_feedback.py`, `transmission_feedback.py` |
| Response design | `response_design.py`, `response_schema.py`, `response_permissions.py` |
| Local memory | `memory.py`, `planning_memory.py`, `verified_memory.py` |
| Fresh exported-model audit | `model_audit.py` |

Optional daily-scenario utilities are retained as an extension. They are not required to generate a static grid model and do not imply a time-series learning method.
