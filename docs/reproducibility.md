# Release scope and reproducibility

## Included

- Our own generation, language-interface, verification, repair, revision, memory, and response-design implementation.
- LangChain/LangGraph integration and supported solver interfaces.
- Runtime equipment catalogs, engineering rules, and attributed reference statistics.
- Small editable input examples, software regression tests, generic evaluation tools, and CI.

## Excluded

- Implementations or adapted workflows of other baseline methods.
- Manuscript-specific experiment campaigns, prompts/test suites, result tables, plots, and author-writing notes.
- Generated feeder/transmission collections, raw API logs, private documents, credentials, and populated memory databases.
- Downloaded reference repositories, virtual environments, and build/runtime outputs.

Reference statistics and equipment catalogs are runtime inputs, not a generated feeder dataset. Their provenance and separate licensing remain documented in [THIRD_PARTY.md](../THIRD_PARTY.md).

## What can be reproduced

A user can install the software, submit a structured or natural-language requirement, generate a new model, inspect its checks, modify it under explicit permissions, export it, and rerun electrical acceptance. This is the reproduction target of this repository.

Reproducing exact manuscript tables requires the corresponding task suite, run configuration, model-provider versions, and result records. Those artifacts are outside this source release. Do not interpret installation tests or bundled examples as measurements of a paper-wide success rate.

For your own reproducible study, retain:

1. Repository commit/package version, dependency versions, and catalog hashes.
2. Original request, compiled specification, seed, and model-provider identifier.
3. Tool/solver limits, permitted edits, and memory mode plus the initial memory snapshot when used.
4. Exported model, requirement checks, solver results, and the fresh audit JSON/CSV.

Structured generation is seed-controlled. LLM services, numerical libraries, and memory history can affect outputs; identical prompts do not guarantee byte-identical natural-language runs. Saved outputs and manifests make the resulting model auditable.

## Local validation

```bash
python scripts/release_smoke.py --transmission
python scripts/check_examples.py
python -m pytest -q
python scripts/check_public_release.py
python -m build --wheel --sdist
```

The smoke tests and regression tests use local solvers and synthetic temporary inputs, with mocked language-model interactions where needed. They do not require paid API access. The publication-content checker enforces the repository boundary above; it does not establish paper-level empirical claims.

Git history can contain older snapshots. Removing obsolete documents from the current branch does not rewrite prior commits. This branch's README and documentation define the current source distribution.
