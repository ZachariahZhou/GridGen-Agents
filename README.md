# GridGen-Agents

**GridGen-Agent** is a training-free agentic system for customized power grid model generation. It translates natural-language requirements into structured specifications, calls engineering construction tools, checks the resulting models, and supports protected revisions and electrical-response design.

**Paper:** [A Training-Free LLM-based Agentic System for Natural-Language-Guided Customized Power Grid Model Generation](https://arxiv.org/abs/2612.09039) · [PDF](https://arxiv.org/pdf/2612.09039) · [Citation](#citation)

The repository is named **GridGen-Agents**. The Python package and CLI are named **feeder-agents**. LangChain supplies the tool-using conversational agent; LangGraph executes the distribution generation, validation, and repair workflow. OpenDSS and PYPOWER perform the electrical calculations. The language model does not replace these solvers.

[Usage](docs/usage.md) · [Architecture](docs/architecture.md) · [Model evaluation](docs/evaluation.md) · [Memory](docs/memory.md) · [Response design](docs/response-design.md) · [Hosted demo deployment](docs/streamlit-deployment.md) · [Release scope](docs/reproducibility.md)

## What this repository provides

- Our distribution and transmission generators, requirement compiler, tool interfaces, and validation/repair code.
- Rural and urban distribution layouts, radial backbones with optional normally open ties, phase-resolved loads/PV, and MV–transformer–LV–customer models.
- Balanced AC transmission construction and MATPOWER export, with voltage, branch-loading, and generator P/Q-limit checks.
- Natural-language generation and revision, optional project-scoped experience memory, and explicit modification permissions.
- Optional Q–V, P–V, and transmission-transfer response design with AC verification.
- Small **input specifications**, software tests, and evaluation scripts for models you generate yourself.

This is a source-code release. It does **not** distribute other methods' baseline implementations, manuscript experiment campaigns, paper-writing drafts, or a generated feeder dataset. Runtime equipment catalogs and attributed reference statistics are included because the generators require them. See [third-party notices](THIRD_PARTY.md).

## Install

Use Python 3.11 or 3.12 on Linux. Development and solver checks run on both versions in CI. Windows support has not been established; WSL is a practical option because parts of the workflow use POSIX file locking.

```bash
git clone https://github.com/ZachariahZhou/GridGen-Agents.git
cd GridGen-Agents
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[transmission,plots,dev]'
```

OpenDSS dependencies are pinned together in `pyproject.toml`. Optional daily-scenario utilities require the `scenarios` extra. `requirements-tested.txt` records a dependency snapshot; `pyproject.toml` defines supported installation requirements.

## First model: no API key required

```bash
feeder-agents --workspace workspace generate \
  --spec examples/distribution_radial.yaml --id radial_demo

python scripts/evaluate_models.py \
  --run-dir workspace/experiments/radial_demo \
  --output workspace/audits/radial_demo
```

The generator writes the specification, model JSON, OpenDSS files, electrical checks, and an HTML visualization under `workspace/experiments/radial_demo/`. The evaluator reloads the export and runs a fresh electrical check. Its detailed JSON and flat CSV are suitable for your own analysis.

Other model families:

```bash
feeder-agents --workspace workspace hierarchy \
  --spec examples/hierarchical_urban.yaml --id hierarchy_demo
feeder-agents --workspace workspace transmission \
  --spec examples/transmission_37.yaml --id transmission_demo
```

Use a new ID after changing a specification, catalog, or implementation. Existing run fingerprints prevent silently overwriting a different case.

## Generate from natural language

Copy the blank configuration template and enter credentials locally:

```bash
cp .env.example .env
```

Set `FEEDER_MODEL`, `OPENAI_API_KEY`, and, for an OpenAI-compatible provider, `OPENAI_BASE_URL`. The example model identifier is configurable; it is not a guarantee of availability in your account. Process environment values take precedence over `.env`. Never commit the completed file.

```bash
feeder-agents --workspace workspace chat \
  'Generate a rural 10 kV radial feeder with exactly 37 buses, 360 kW total load, and PV capacity equal to 30% of load. Export OpenDSS and a visualization.' \
  --project demo --thread feeder
```

`chat` uses the LangChain tool-using agent and a LangGraph checkpoint store. For a direct request-to-design entry point:

```bash
feeder-agents --workspace workspace design \
  'Generate an urban 10 kV distribution feeder with exactly 25 buses and 400 kW total load.' \
  --id urban_design --project demo --planning-memory off
```

Add `--draft` to inspect the compiled plan before execution. A research purpose is optional. Exact quantities, prohibited actions, and properties to preserve should be stated explicitly.

## Web interface

For a browser-accessible hosted demonstration with independent visitor workspaces:

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Deploy `streamlit_app.py` on Streamlit Community Cloud using the
[deployment instructions](docs/streamlit-deployment.md). Quick examples need no
API key; natural-language generation accepts a visitor key or an explicitly
enabled demonstration account. A public URL is assigned by Streamlit after deployment.

For the more extensive local single-user interface:

```bash
python -m streamlit run app.py
```

The app uses the same package. Generated models and local memory stay under the selected workspace; they are not part of the source distribution.

## Revisions and response design

An existing package-generated case can be revised through `revise` or the conversational tools. Revisions use a parent model, explicit actions, and a preservation contract. See the [worked revision example](docs/usage.md#revise-an-existing-model).

```bash
feeder-agents --workspace workspace research-design \
  --plan examples/research_voltage_control.yaml --id voltage_study
feeder-agents --workspace workspace response-design \
  --plan examples/response_selective_25.yaml --id selective_response
```

Response search can legitimately stop with an unmet target. It must not expand permissions or report success merely because the power flow converges. These interfaces construct research models and static measurement conditions; external control or optimization algorithms remain user-supplied.

## Check your installation

```bash
python scripts/release_smoke.py --transmission
python scripts/check_examples.py
python -m pytest -q
python scripts/check_public_release.py
```

The smoke test and example checks generate temporary models locally, without API calls. Response/task examples receive schema checks in `check_examples.py`; full response searches are explicit user commands. No historical paper success rate is implied by these software checks.

## Citation

If you use GridGen-Agent in your research, please cite our preprint:

```bibtex
@misc{zhou2026gridgenagent,
  title         = {{A Training-Free LLM-based Agentic System for Natural-Language-Guided Customized Power Grid Model Generation}},
  author        = {Zhou, Zhenghao and Li, Yiyan and Guo, Yike and Ma, Xinyi and Xu, Xiaoyuan and Yan, Zheng and Chow, Mo-Yuen},
  year          = {2026},
  eprint        = {2612.09039},
  archivePrefix = {arXiv},
  primaryClass  = {eess.SY},
  url           = {https://arxiv.org/abs/2612.09039}
}
```

## License

Original code is distributed under [Apache License 2.0](LICENSE). Third-party catalogs, reference records, and dependencies retain their own terms; see [THIRD_PARTY.md](THIRD_PARTY.md).
