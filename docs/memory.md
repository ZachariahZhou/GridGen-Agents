# Project-scoped memory

The repository includes memory mechanisms, but ships no populated user memory or learned experiment database. A new workspace starts without historical episodes.

| Store | Content | Use and acceptance boundary |
|---|---|---|
| Conversation checkpoint | Messages and tool state in a project/thread | LangGraph SQLite checkpointing resumes a dialogue; it is not verified engineering knowledge. |
| `MemoryStore` | Explicit project preferences | Stores declared values, not unsupported model guesses. |
| `PlanningMemory` | Planning diagnostics, attempted corrections, validation evidence, compatibility context | Retrieves applicable corrections; planning validation and delivered-model validation are separate evidence states. |
| `VerifiedMemory` / transmission repair memory | Repair actions, diagnoses, applicability and observed outcomes | Helps select permitted repairs; every new candidate still requires current-model checks. |
| Optional electrical experience modules | Action effects, electrical diagnostics and verified trajectories | Available to specialized repair paths; they are not a claim of automatic universal improvement. |

Planning retrieval considers model family, voltage/context, diagnostics, compatibility signatures, and permissions. Invalid or incompatible records must not be promoted into trusted repairs. A historical success does not authorize changing a protected property of a new model.

For direct natural-language design:

```bash
feeder-agents --workspace workspace design 'Generate a rural 10 kV feeder with 37 buses.' \
  --id memory_demo --project demo --planning-memory learn
```

- `learn`: read and record project planning experience.
- `read_only`: retrieve from a chosen existing memory without updating it.
- `off`: disable planning memory for this entry point.
- `--planning-memory-path PATH`: select a separate planning database/snapshot.

These options govern planning experience. Conversation checkpoints and physical-repair stores are distinct; disabling one does not imply disabling all persistence. Use a fresh workspace when a completely independent run is required.

Memory files are local SQLite databases and are ignored by Git. Keep them with your own reproducibility records if cross-task history matters. No performance guarantee or self-improvement claim follows solely from enabling a memory store.
