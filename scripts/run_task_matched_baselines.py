#!/usr/bin/env python3
"""Shared-tool construction baselines, with private scoring after live execution.

The staged adapter is inspired by published topology/parameter/adjustment
workflows. It is not a reproduction of the original Deng tools or results.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Literal

from pydantic import Field


def read(path):
    return json.loads(Path(path).read_text())


def public_input(value):
    if set(value) != {"id", "messages"}:
        raise ValueError("Only public ID and original messages may enter the planner")
    if len(value["messages"]) != 1:
        raise ValueError("Construction adapters require one original generation request")
    return value


def delivery_success(requirements, physical, usable):
    return bool(requirements and all(requirements.values()) and physical and usable)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def worker(root, case_id, arm, repetition):
    # No oracle, witness, expected requirements or certificate is read here.
    from langchain_core.callbacks import BaseCallbackHandler
    from feeder_agents.agent import configured_model
    from feeder_agents.schemas import StrictModel, ExperimentSpec, ExperimentPlan
    from feeder_agents.hierarchy import HierarchicalSpec
    from feeder_agents.transmission import TransmissionSpec
    from feeder_agents.structured_planning import StructuredPlanner
    from feeder_agents.delivery import execute_delivery
    from feeder_agents.request_contract import PRODUCT_SCOPE
    from feeder_agents.solver_accounting import SolverMeter

    public = public_input(next(item for item in read(root / "public_construction.json") if item["id"] == case_id))
    request = public["messages"][0]
    folder = root / "construction/jobs" / f"{case_id}__{arm}__r{repetition}"
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / "public_input.json", public)
    started = time.monotonic()
    calls = []

    class Recorder(BaseCallbackHandler):
        raise_error = True

        def on_chat_model_start(self, serialized, messages, **kwargs):
            if len(calls) >= 24:
                raise RuntimeError("Shared 24-call ceiling reached")
            calls.append({"status": "started"})

        def on_llm_end(self, response, **kwargs):
            usage = (response.llm_output or {}).get("token_usage", {})
            if calls:
                calls[-1].update(status="returned", usage=usage)
            save(folder / "usage.json", calls)

        def on_llm_error(self, error, **kwargs):
            if calls:
                calls[-1].update(status="error", error_type=type(error).__name__)
            save(folder / "usage.json", calls)

    class Structure(StrictModel):
        domain: Literal["distribution", "hierarchy", "transmission"]
        parameters: dict = Field(description="Structural parameters grounded in the original request")
        rationale: str

    class Proposal(StrictModel):
        status: Literal["ready", "needs_clarification", "unsupported"]
        domain: Literal["distribution", "hierarchy", "transmission"]
        spec: dict | None = None
        issues: list[str] = Field(default_factory=list)

    classes = {"distribution": ExperimentSpec, "hierarchy": HierarchicalSpec, "transmission": TransmissionSpec}
    schemas = {name: cls.model_json_schema() for name, cls in classes.items()}
    model = configured_model(timeout=40, max_retries=0, max_tokens=6500, disable_thinking=True)
    model = model.model_copy(update={"callbacks": [Recorder()]})
    result = dict(case_id=case_id, arm=arm, repetition=repetition, model=model.model_name,
                  status="started", generated=False)
    meter = SolverMeter()
    try:
        context = dict(request=request, schemas=schemas)
        system = (PRODUCT_SCOPE + " Construct one research grid from the COMPLETE original request. "
                  "Use the provided current schema. Preserve exact counts, units, phase representation, "
                  "physical seed, requested outputs and prohibitions. Omit unspecified fields to use "
                  "documented defaults. Distribution means one voltage level; hierarchy means explicit "
                  "MV-transformer-LV-customer layers. A physical seed is the input spec.seed. "
                  "For ordinary distribution, disable repairs with max_repairs=0 and "
                  "repair_policy.strategy='none'; for transmission use allowed_repairs=[] when requested. "
                  "Do not treat known supported descriptions as unsupported. Do not invent extra requirements.")
        if arm == "staged_tools":
            structural = StructuredPlanner(model, Structure, folder / "structure")
            structure = structural.invoke([
                ("system", system + " Stage 1: select the model family and structural parameters. "
                 "Do not assign electrical parameters yet. Use parameter names from the schemas."),
                ("human", json.dumps(context, ensure_ascii=False)),
            ])
            structural.valid()
            save(folder / "structural_proposal.json", structure.model_dump())
            context["structural_proposal"] = structure.model_dump()
        planner = StructuredPlanner(model, Proposal, folder / "planning")
        messages = [
            ("system", system + " Return one complete executable specification. "
             "If a prior structural proposal is supplied, complete its electrical parameters and "
             "correct inconsistencies against the original request. The original request takes priority."),
            ("human", json.dumps(context, ensure_ascii=False)),
        ]
        proposal = None
        # Single-plan has exactly one specification proposal; staged allows a
        # schema-diagnostic correction, without private physical/semantic answers.
        for attempt in range(2 if arm == "staged_tools" else 1):
            try:
                proposal = planner.invoke(messages)
                if proposal.status != "ready":
                    planner.valid()
                    result.update(status=proposal.status, issues=proposal.issues)
                    return
                spec = classes[proposal.domain].model_validate(proposal.spec)
                if spec.count != 1:
                    raise ValueError("Each public request asks for one delivered model")
                planner.valid()
                break
            except Exception as exc:
                if attempt + 1 >= (2 if arm == "staged_tools" else 1):
                    raise
                messages.append(("human", json.dumps({
                    "schema_diagnostic": str(exc)[:5000],
                    "previous_response": planner.candidate_payload(),
                    "instruction": "Correct the specification using only the original request and current schema.",
                }, ensure_ascii=False, default=str)))
        save(folder / "proposal.json", proposal.model_dump())
        domain = proposal.domain
        plan = dict(spec=spec.model_dump())
        if domain == "distribution":
            plan = ExperimentPlan(research_question=request, spec=spec,
                                  parameter_origins={}, assumptions=[]).model_dump()
        brief = dict(status="ready", plan_type={"distribution": "feeder", "hierarchy": "hierarchical",
                     "transmission": "transmission"}[domain], intent={"summary": request},
                     plan=plan, parameter_evidence=[])
        save(folder / "execution_brief.json", brief)
        with meter:
            delivered = execute_delivery(
                brief, folder / "workspace", "case", request, model,
                feedback=arm == "staged_tools", recovery=False, rounds=2,
                memory=False, workers=1)
        save(folder / "delivery_result.json", delivered)
        output = delivered["output"]
        result.update(status="completed", domain=domain, specification=delivered["brief"]["plan"]["spec"],
                      delivery_directory=output["directory"],
                      generated=(Path(output["directory"]) / "sample_00000").is_dir())
    except Exception as exc:
        # Raw API credentials/settings are deliberately never serialized.
        result.update(status="error", error_type=type(exc).__name__)
        if type(exc).__module__.startswith(("pydantic", "feeder_agents")) or isinstance(exc, ValueError):
            result["diagnostic"] = str(exc)[:4000]
    finally:
        result.update(seconds=time.monotonic() - started, llm_calls=len(calls),
                      tokens=sum(item.get("usage", {}).get("total_tokens", 0) for item in calls),
                      solver_work=meter.snapshot())
        save(folder / "usage.json", calls)
        save(folder / "worker_result.json", result)


def grade(root, case, arm, repetition):
    import numpy as np
    from feeder_agents.schemas import Feeder
    from feeder_agents.hierarchy import HierarchicalFeeder
    from feeder_agents.benchmark.m101_language_evidence import observations, physical_check, check_requirements

    folder = root / "construction/jobs" / f"{case['id']}__{arm}__r{repetition}"
    result = read(folder / "worker_result.json")
    result.update(joint_success=False, requirements_met=False, physical_pass=False, export_usable=False)
    try:
        if not result.get("delivery_directory"):
            return result
        sample = Path(result["delivery_directory"]) / "sample_00000"
        if not sample.resolve().is_relative_to(folder.resolve()):
            raise ValueError("Delivery escaped its own baseline job")
        domain = result["domain"]
        spec = result["specification"]
        metadata = None
        if domain == "transmission":
            payload = read(sample / "case.json")
            network = {k: np.asarray(v) if k in {"bus", "gen", "branch"} else v for k, v in payload.items()}
            metadata = read(sample / "metadata.json")
            export = sample / "case_generated.m"
        else:
            network = (HierarchicalFeeder if domain == "hierarchy" else Feeder).model_validate(read(sample / "feeder.json"))
            export = sample / "opendss/Master.dss"
        facts = observations(network, spec, domain, metadata)
        required = check_requirements(case["requirements"], facts)
        required["domain"] = domain == case["domain"]
        physical = physical_check(network, spec, domain, folder / "independent_solver", metadata, export)
        usable = export.is_file() and (sample / "visualization.html").is_file()
        result.update(observed=facts, requirement_checks=required, physical_checks=physical["checks"],
                      requirements_met=all(required.values()), physical_pass=physical["accepted"],
                      export_usable=usable, metrics=physical.get("metrics", {}),
                      joint_success=delivery_success(required, physical["accepted"], usable))
    except Exception as exc:
        result.update(evaluation_error=f"{type(exc).__name__}: {exc}")
    finally:
        save(folder / "independent_grade.json", result)
    return result


def freeze_adapter(root):
    from feeder_agents.benchmark.m101_language_evidence import verify
    suite = verify(root / "outer", check_model=True)
    public = [item for item in read(root / "outer/public_cases.json") if item["id"].startswith("construction_")]
    for item in public:
        public_input(item)
    target = root / "construction"
    target.mkdir(exist_ok=True)
    script_bytes = Path(__file__).read_bytes()
    frozen_script = target / "run_task_matched_baselines.py"
    frozen_script.write_bytes(script_bytes)
    save(root / "public_construction.json", public)
    manifest = dict(source_hash=suite["source_hash"], model=suite["model"],
                    script_sha256=hashlib.sha256(script_bytes).hexdigest(),
                    public_sha256=hashlib.sha256((root / "public_construction.json").read_bytes()).hexdigest(),
                    arms=["single_plan", "staged_tools"], repetitions=[0, 1],
                    case_ids=[item["id"] for item in public], timeout_seconds=180,
                    max_model_calls=24, api_timeout_seconds=40,
                    notes="Shared constructors; no original-paper performance reproduction. "
                    "Single-plan: one specification proposal. Staged: structure, parameters, "
                    "one possible schema correction, authorized physical feedback (up to two rounds).")
    save(target / "manifest.json", manifest)
    return manifest


def launch(root, workers):
    from feeder_agents.benchmark.m101_language_evidence import verify
    suite = verify(root / "outer", check_model=True)
    manifest = read(root / "construction/manifest.json")
    script = root / "construction/run_task_matched_baselines.py"
    if hashlib.sha256(script.read_bytes()).hexdigest() != manifest["script_sha256"]:
        raise ValueError("Frozen baseline script changed")
    if hashlib.sha256((root / "public_construction.json").read_bytes()).hexdigest() != manifest["public_sha256"]:
        raise ValueError("Frozen public inputs changed")
    if manifest["source_hash"] != suite["source_hash"]:
        raise ValueError("Baseline and outer-agent tools differ")
    jobs = [(case, arm, rep) for case in manifest["case_ids"]
            for rep in manifest["repetitions"] for arm in manifest["arms"]]

    def execute(job):
        case, arm, rep = job
        folder = root / "construction/jobs" / f"{case}__{arm}__r{rep}"
        folder.mkdir(parents=True, exist_ok=True)
        if not (folder / "worker_result.json").exists():
            env = dict(os.environ, PYTHONPATH=str(root / "outer/source"), PYTHONDONTWRITEBYTECODE="1")
            started = time.monotonic()
            with (folder / "worker.log").open("w") as stream:
                process = subprocess.Popen([sys.executable, str(script), "--root", str(root),
                                            "--worker", case, arm, str(rep)],
                                           env=env, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    code = process.wait(timeout=180)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    code = -9
            if not (folder / "worker_result.json").exists():
                save(folder / "worker_result.json", dict(case_id=case, arm=arm, repetition=rep,
                     status="timeout" if code == -9 else "worker_crash", generated=False,
                     seconds=time.monotonic() - started))
        print(json.dumps(dict(case_id=case, arm=arm, repetition=rep,
                              status=read(folder / "worker_result.json")["status"])), flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(execute, job) for job in jobs]):
            future.result()
    return report(root)


def report(root):
    cases = {c["id"]: c for c in read(root / "outer/oracles.json")}
    manifest = read(root / "construction/manifest.json")
    rows = [grade(root, cases[case], arm, rep) for case in manifest["case_ids"]
            for rep in manifest["repetitions"] for arm in manifest["arms"]]
    save(root / "construction/results.json", rows)
    from feeder_agents.benchmark.m101_language_evidence import write_csv
    write_csv(root / "construction/results.csv", rows)
    summary = {arm: dict(n=sum(r["arm"] == arm for r in rows),
                        success=sum(r["arm"] == arm and r["joint_success"] for r in rows),
                        model_calls=sum(r.get("llm_calls", 0) for r in rows if r["arm"] == arm))
               for arm in manifest["arms"]}
    save(root / "construction/summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--freeze", action="store_true")
    group.add_argument("--run", action="store_true")
    group.add_argument("--report", action="store_true")
    group.add_argument("--worker", nargs=3)
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root / "outer/source"))
    if args.worker:
        worker(root, args.worker[0], args.worker[1], int(args.worker[2]))
        return
    result = freeze_adapter(root) if args.freeze else report(root) if args.report else launch(root, args.workers)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
