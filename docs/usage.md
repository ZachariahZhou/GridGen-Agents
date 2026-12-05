# Usage

Install the package from the repository root as described in the [README](../README.md). CLI global options such as `--workspace` precede the subcommand. Run `feeder-agents --help` or `feeder-agents COMMAND --help` for complete arguments.

## Structured generation

Structured generation requires no LLM credentials. Input examples contain specifications only; the generator creates all models on your machine.

| Family | Command | Output directory |
|---|---|---|
| Single-voltage distribution | `feeder-agents --workspace workspace generate --spec examples/distribution_radial.yaml --id radial_demo` | `workspace/experiments/radial_demo` |
| MV–LV distribution | `feeder-agents --workspace workspace hierarchy --spec examples/hierarchical_urban.yaml --id hierarchy_demo` | `workspace/hierarchical_experiments/hierarchy_demo` |
| Transmission | `feeder-agents --workspace workspace transmission --spec examples/transmission_37.yaml --id transmission_demo` | `workspace/transmission_experiments/transmission_demo` |

Batches use `count` and `seed` in the specification. `n_buses` includes the source bus for single-voltage distribution. A fixed count remains fixed; leaving it unspecified lets the relevant model-family defaults apply. Hierarchical bus counts include MV buses, transformer-side buses, branches, and customers according to its schema.

Each batch stores a `manifest.json` and `sample_00000`, `sample_00001`, etc. Distribution samples include `feeder.json`, `opendss/Master.dss`, validation records, and a visualization. Transmission samples include `case.json`, `case_generated.m`, metadata, validation, and a visualization. Failed attempts remain explicit; do not infer success from directory existence.

## Natural-language interface

The `.env` template supports an OpenAI-compatible chat API through `langchain-openai`. Use a model enabled in your account and keep credentials outside source control. Commands execute from the directory where the `.env` file is located. Environment variables override file values.

`chat` can inspect capabilities, generate a model, and use saved models across turns:

```bash
feeder-agents --workspace workspace chat \
  'Generate a rural 10 kV feeder with exactly 37 buses and 360 kW total load. Use a radial topology and provide OpenDSS files.' \
  --project demo --thread feeder
```

Repeat the project/thread to resume the conversation. Use a new thread for an independent dialogue and a new project for an independent memory scope. Model API traffic contains the supplied requirements and tool observations; configure your provider appropriately for your data.

`design` directly compiles and executes a request:

```bash
feeder-agents --workspace workspace design \
  'Generate a 10 kV urban feeder with exactly 25 buses and total load 400 kW.' \
  --id urban_design --project demo --draft --planning-memory off
```

Remove `--draft` to generate. Use `--planning-memory off`, `read_only`, or `learn` to control planning experience. See [memory](memory.md).

## Revise an existing model

The following structured revision changes load only and protects topology, voltage, and geometry. It uses a previously generated `radial_demo` batch in the same workspace.

```bash
feeder-agents --workspace workspace revise \
  --parent radial_demo --id load_revision --sample 0 \
  --plan examples/revision_load.yaml
```

Alternatively, replace `--plan` with `--feedback 'Increase total load by 10%; preserve topology, geometry, voltage, and conductor assignments.'`. Natural-language feedback requires the configured model. Add `--draft` to inspect the plan.

For models created by `chat` or `design`, pass their project directory as the revision workspace, for example `--workspace workspace/projects/demo`. Read the returned result directory instead of assuming a family from its ID.

This entry point operates on package-generated parent cases with their specification and provenance. It does not promise unrestricted import and editing of arbitrary third-party OpenDSS scripts. The specialized native distribution and reference tools have separate supported scopes.

## Python interfaces

```python
from pathlib import Path
from feeder_agents.schemas import ExperimentSpec
from feeder_agents.workflow import run_experiment

spec = ExperimentSpec(n_buses=25, count=2, seed=42,
                      total_kw_min=400, total_kw_max=400,
                      max_repairs=0)
result = run_experiment(spec, Path('workspace'), 'python_demo')
print(result['accepted'], result['attempted'])
```

Conversational agent:

```python
from pathlib import Path
from feeder_agents.agent import agent_session
from feeder_agents.reporting import verified_answer

with agent_session(Path('workspace'), project_id='demo') as agent:
    result = agent.invoke(
        {'messages': [{'role': 'user', 'content': 'Describe supported distribution model types.'}]},
        {'configurable': {'thread_id': 'intro'}, 'recursion_limit': 64},
    )
print(verified_answer(result['messages']))
```

## Troubleshooting

- **API authentication, quota, or unknown model:** verify provider settings and the actual model identifier. Structured generation remains available without the API.
- **Existing configuration differs:** use a new run ID. Do not overwrite the manifest to bypass this check.
- **Unmet electrical or response target:** inspect the structured checks. Repair only within the declared permissions; increasing the budget is not a guarantee of feasibility.
- **OpenDSS dependency mismatch:** install the three pinned OpenDSS packages together from `pyproject.toml`.
- **Missing transmission dependency:** install the `transmission` extra.
- **Stress mode:** intentional limit violations are possible. The generic evaluator reports them instead of describing these cases as electrically feasible.
