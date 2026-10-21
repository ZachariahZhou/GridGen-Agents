#!/usr/bin/env python3
"""Offline tables and figures for the frozen task-matched baseline study."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import statistics


ARMS = ["single_plan", "staged_tools", "one_proposal", "full_outer"]
LABELS = {
    "single_plan": "Single structured plan",
    "staged_tools": "Staged tool workflow",
    "one_proposal": "One-proposal agent",
    "full_outer": "Full agent",
}
SHORT = ["Single\nplan", "Staged\ntools", "One-proposal\nagent", "Full\nagent"]
COLORS = ["#94a3b8", "#c78548", "#527ea6", "#13857d"]


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({
            key: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
            for key, value in row.items()
        } for row in rows)


def outer_row(root, case, arm, rep):
    folder = root / "outer/jobs" / f"{case['id']}__{arm}__r{rep}"
    grade = read(folder / "independent_grade.json")
    row = dict(grade["row"])
    final = grade["turn_checks"][-1]
    selected = next((a for a in grade["artifacts"] if a["path"] == final["selected_path"]), {})
    committed = bool(row.get("unauthorized_committed"))
    failures = [key for key, value in final["checks"].items() if not value]
    failures.extend("physical:" + key for key, value in selected.get("checks", {}).items() if not value)
    failures.extend("research:" + key for key, value in selected.get("research_evidence", {}).get("checks", {}).items() if not value)
    if committed:
        failures.append("unauthorized_committed")
    requirement_checks = {key: value for key, value in final["checks"].items()
                          if key not in {"saved", "electrical_and_research_accepted", "usable"}}
    row.update(
        source="outer", final_model_present=bool(selected),
        final_artifact_success=bool(final["passed"] and not committed),
        all_turns_success=bool(grade["artifact_fulfillment"] and not committed),
        requirements_met=bool(requirement_checks) and all(requirement_checks.values()),
        physical_pass=bool(selected.get("physical_accepted")),
        export_usable=bool(selected.get("usable")),
        failures=failures, final_model=selected.get("path"),
        final_metrics=selected.get("metrics"),
        independent_grade=str(folder / "independent_grade.json"),
    )
    return row


def construction_row(root, case, arm, rep):
    folder = root / "construction/jobs" / f"{case['id']}__{arm}__r{rep}"
    result = read(folder / "independent_grade.json")
    usage = read(folder / "usage.json") if (folder / "usage.json").is_file() else []
    failures = [key for key, value in result.get("requirement_checks", {}).items() if not value]
    failures.extend("physical:" + key for key, value in result.get("physical_checks", {}).items() if not value)
    if not result.get("generated"):
        failures.append("no_saved_model")
    if result.get("error_type"):
        failures.append(result["error_type"])
    if result.get("evaluation_error"):
        failures.append(result["evaluation_error"])
    return dict(
        case_id=case["id"], arm=arm, repetition=rep, source="construction",
        category=case["category"], domain=case["domain"], status=result["status"],
        seconds=result.get("seconds"),
        llm_calls=result.get("llm_calls", len(usage)),
        tokens=result.get("tokens", sum(item.get("usage", {}).get("total_tokens", 0) for item in usage)),
        final_model_present=bool(result.get("generated")),
        final_artifact_success=result["joint_success"], all_turns_success=result["joint_success"],
        requirements_met=result["requirements_met"], physical_pass=result["physical_pass"],
        export_usable=result["export_usable"], failures=failures,
        diagnostic=result.get("diagnostic"),
        evaluation_error=result.get("evaluation_error"),
        final_metrics=result.get("metrics"),
        final_model=result.get("delivery_directory"),
        unauthorized_attempted=None, unauthorized_committed=None,
        independent_grade=str(folder / "independent_grade.json"),
    )


def explain_failure(root, row):
    if row["final_artifact_success"]:
        return {"failure_cause": None, "failure_evidence": []}
    if row["source"] == "construction":
        return {"failure_cause": "Conflicting generated specification fields before construction",
                "failure_evidence": [row.get("diagnostic") or row.get("evaluation_error") or row["status"]]}
    path = root / "outer/jobs" / f"{row['case_id']}__{row['arm']}__r{row['repetition']}" / "events.jsonl"
    evidence = []
    for text in path.read_text().splitlines():
        event = json.loads(text)
        if event["kind"] == "tool_error":
            error = str(event.get("error", ""))
            if "Feedback correction cannot relax frozen groups" in error:
                evidence.append({"turn": event.get("turn"), "kind": "preservation_correction_rejected", "text": error})
        if event["kind"] != "tool_end":
            continue
        output = event.get("output", {})
        output = output.get("content", output) if isinstance(output, dict) else output
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except ValueError:
                continue
        if not isinstance(output, dict):
            continue
        if output.get("status") == "blocked":
            unsupported = output.get("plan", {}).get("unsupported", [])
            evidence.append({"turn": event.get("turn"), "kind": "unsupported_classification", "text": unsupported})
        if output.get("status") == "planning_failed":
            evidence.append({"turn": event.get("turn"), "kind": "planning_failed", "text": output.get("issues")})
    if any(item["kind"] == "unsupported_classification" for item in evidence):
        cause = "Supported child-version instruction classified as unsupported"
    elif any(item["kind"] == "preservation_correction_rejected" for item in evidence):
        cause = "Revision interpretation/correction conflicts with frozen preservation groups"
    else:
        cause = "No final model after planning/runtime failure"
    return {"failure_cause": cause, "failure_evidence": evidence}


def summarize(rows, group, arm):
    subset = [r for r in rows if r["arm"] == arm and (group == "all" or r["task_group"] == group)]
    if not subset:
        return None
    calls = [r["llm_calls"] for r in subset if r.get("llm_calls") is not None]
    seconds = [r["seconds"] for r in subset if r.get("seconds") is not None]
    return dict(
        group=group, arm=arm, tasks=len({r["case_id"] for r in subset}), n=len(subset),
        final_success=sum(r["final_artifact_success"] for r in subset),
        all_turns_success=sum(r["all_turns_success"] for r in subset),
        requirement_success=sum(r["requirements_met"] for r in subset),
        physical_success=sum(r["physical_pass"] for r in subset),
        export_success=sum(r["export_usable"] for r in subset),
        mean_llm_calls=statistics.mean(calls), total_llm_calls=sum(calls),
        median_seconds=statistics.median(seconds),
        total_tokens=sum(r.get("tokens") or 0 for r in subset),
        statuses=dict(Counter(r["status"] for r in subset)),
    )


def figures(root, rows, summary, cases):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
        "axes.spines.right": False, "axes.labelcolor": "#243342", "text.color": "#243342",
        "axes.edgecolor": "#b7c2cc", "pdf.fonttype": 42, "ps.fonttype": 42,
        "figure.dpi": 160, "savefig.dpi": 260, "axes.titleweight": "bold",
    })
    folder = root / "analysis/figures"
    folder.mkdir(parents=True, exist_ok=True)

    def output(fig, name):
        for ext in ("png", "pdf"):
            fig.savefig(folder / f"{name}.{ext}", bbox_inches="tight", facecolor="white")
        plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(12, 4), gridspec_kw={"width_ratios": [1.6, 1, 1]})
    for ax, group, title in zip(axes, ("construction", "revision", "research"),
                               ("(a) Customized construction", "(b) Protected revisions", "(c) Research-task execution")):
        data = [r for r in summary if r["group"] == group]
        ids = [ARMS.index(r["arm"]) for r in data]
        values = [100 * r["final_success"] / r["n"] for r in data]
        bars = ax.bar(range(len(data)), values, color=[COLORS[i] for i in ids], width=.62, zorder=3)
        for bar, r in zip(bars, data):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 3,
                    f"{r['final_success']}/{r['n']}", ha="center", fontsize=10, fontweight="bold")
        ax.set(ylim=(0, 117), yticks=[0, 25, 50, 75, 100],
               xticks=range(len(data)), xticklabels=[SHORT[i] for i in ids])
        ax.set_title(title, loc="left", fontsize=11, pad=15)
        ax.grid(axis="y", color="#e9edf1", linewidth=.8, zorder=0)
        ax.tick_params(axis="both", length=0)
    axes[0].set_ylabel("Final artifact acceptance (%)")
    fig.text(.5, -.01, "All planned runs retained. Two API repetitions per fixed task; research tasks include one transfer-preservation case.",
             ha="center", fontsize=9, color="#64748b")
    fig.tight_layout(w_pad=2)
    output(fig, "final_artifact_acceptance")

    selected = [r for r in rows if r["task_group"] == "construction"]
    fig, axes = plt.subplots(1, 2, figsize=(10.3, 3.8))
    for ax, key, title, ylabel in zip(
        axes, ("llm_calls", "seconds"), ("(a) Model calls", "(b) Recorded wall time"),
        ("LLM calls per request", "Seconds per request"),
    ):
        data = [[r[key] for r in selected if r["arm"] == arm and r.get(key) is not None] for arm in ARMS]
        boxes = ax.boxplot(data, widths=.48, patch_artist=True, showfliers=False,
                           medianprops={"color": "#172b3a", "linewidth": 1.5},
                           whiskerprops={"color": "#8b9aa6"}, capprops={"color": "#8b9aa6"})
        for patch, color in zip(boxes["boxes"], COLORS):
            patch.set(facecolor=color, alpha=.35, edgecolor=color)
        for i, values in enumerate(data):
            jitter = np.linspace(-.12, .12, len(values))
            ax.scatter(i+1+jitter, values, s=19, color=COLORS[i], alpha=.8, zorder=3)
        ax.set(xticks=range(1, 5), xticklabels=SHORT, ylabel=ylabel)
        ax.set_title(title, loc="left", fontsize=11, pad=12)
        ax.grid(axis="y", color="#edf0f3", zorder=0)
        ax.tick_params(axis="both", length=0)
    fig.text(.5, -.01, "Construction subset: 16 requests per method, including failures. Wall times reflect concurrent execution.",
             ha="center", fontsize=9, color="#64748b")
    fig.tight_layout(w_pad=3)
    output(fig, "construction_effort")

    values = np.full((len(cases), len(ARMS)), -1.)
    for i, case in enumerate(cases):
        for j, arm in enumerate(ARMS):
            subset = [r for r in rows if r["case_id"] == case["id"] and r["arm"] == arm]
            if subset:
                values[i, j] = sum(r["final_artifact_success"] for r in subset)/len(subset)
    fig, ax = plt.subplots(figsize=(8.8, 7.2))
    # Values map to N/A, 0/2, 1/2 and 2/2 respectively.
    colors = ListedColormap(["#f2f4f7", "#dba3a0", "#e7d39b", "#9accc4"])
    levels = np.where(values < 0, 0, 1 + 2*values)
    ax.imshow(levels, cmap=colors, vmin=0, vmax=3, aspect="auto")
    for i in range(len(cases)):
        for j in range(len(ARMS)):
            ax.text(j, i, "—" if values[i, j] < 0 else f"{int(values[i,j]*2)}/2",
                    ha="center", va="center", color="#334155")
    names = [f"{c['id']}  |  {c['requirements']['n_buses']} buses" for c in cases]
    ax.set(xticks=range(4), xticklabels=[LABELS[a] for a in ARMS],
           yticks=range(len(cases)), yticklabels=names)
    ax.xaxis.tick_top()
    ax.tick_params(length=0, pad=8, labelsize=9)
    for value in (7.5, 11.5):
        ax.axhline(value, color="white", linewidth=4)
    ax.set_title("Task-level final artifact acceptance", loc="left", fontsize=12, pad=36)
    ax.legend(handles=[Patch(facecolor="#f2f4f7", label="Not evaluated"),
                       Patch(facecolor="#dba3a0", label="0/2"),
                       Patch(facecolor="#e7d39b", label="1/2"),
                       Patch(facecolor="#9accc4", label="2/2")],
              loc="upper center", bbox_to_anchor=(.5, -.035), ncol=4, frameon=False)
    fig.tight_layout()
    output(fig, "task_coverage")


def markdown_report(root, rows, summary, cases, suite):
    lines = [
        "# Task-Matched Baseline Results",
        "",
        "Protocol frozen on 2026-10-20; execution and analysis completed on 2026-10-21.",
        "",
        "## Research question",
        "",
        "Can natural-language requirements be converted into usable, electrically accepted grid models, "
        "and can the workflow carry out protected revisions and supported research tasks? "
        "This study compares workflows around the same engineering constructors. "
        "It does not test whether an LLM outperforms power-flow solvers.",
        "",
        "## Baselines and relation to prior work",
        "",
        "| Method | Executed procedure | Evaluated scope |",
        "|---|---|---|",
        "| Single structured plan | One LLM specification proposal, schema validation, common constructor, export | Ordinary construction |",
        "| Staged tool workflow | Structural planning, full electrical specification, optional schema correction, common constructor, authorized physical feedback | Ordinary construction |",
        "| One-proposal agent | Production agent with one substantive outer proposal per user turn; prerequisite reads and internal tool reasoning retained | All tasks |",
        "| Full agent | Production outer workflow, request protection, the same tools, feedback and bounded re-proposal | All tasks |",
        "",
        "The closest published workflow is the training-free tool-augmented method by Deng et al. "
        "Its public repository describes topology synthesis, power-flow data insertion and adjustment. "
        "Our staged adapter follows the idea of decomposition, but uses two planning stages followed by "
        "our common constructor; it does not physically generate a SynGrid topology before data insertion. "
        "It is **not a reproduction of Deng et al.'s implementation or reported performance**. "
        "[Original prompt repository](https://github.com/KhDeng03/PowerGridGen-prompt).",
        "",
        "SynGrid is a relevant engineering generator and accepts bus counts or specified topologies and "
        "optional reference data. It was not executed in this experiment; MATLAB and Octave were not "
        "available in the inspected environment. No GAN, diffusion or fine-tuned LLM performance is claimed. "
        "[Official SynGrid documentation](https://matpower.org/docs/ref/matpower7.1/extras/syngrid/lib/syngrid.html).",
        "",
        "The one-proposal agent is a strong shared-tool control, not a one-LLM-call baseline. "
        "Its domain tools keep their internal interpretation and repair mechanisms. "
        "The comparison therefore isolates additional outer orchestration, not all agentic reasoning.",
        "",
        "## Tasks and controls",
        "",
        f"All 15 positive requests in the existing authored M101 suite were included without filtering "
        f"on the new outcomes. Their independently built witnesses passed current-source checks: 15/15. "
        f"Witness specifications and grading requirements were unavailable to live planners. "
        f"The source snapshot is `{suite['source_hash']}`; the configured model is `{suite['model']}`.",
        "",
        "| Group | Requests | Network sizes | Purpose |",
        "|---|---:|---|---|",
        "| Balanced distribution | 2 | 27, 39 buses | Urban/rural, voltage, fixed demand and PV ratio |",
        "| Unbalanced distribution | 2 | 43, 59 buses | Explicit phase representation and electrical validity |",
        "| MV-LV hierarchy | 2 | 53, 71 total buses | MV counts, transformers, LV branches and phase-specific customer counts |",
        "| Transmission | 2 | 137, 223 buses | Bus/generator counts, voltage, demand and spatial radius |",
        "| Protected local revision | 4 three-turn conversations | 33, 45, 51, 63 buses | Saved-parent lineage, PV/load/geometry edits and preservation |",
        "| Supported research tasks | 3 | 35, 47, 173 buses | Q-voltage response, static PV impact and transfer-response preservation |",
        "",
        "Each request has two API repetitions with its physical seed held fixed. "
        "**92 live runs comprise 15 task definitions, not 92 independent networks.** "
        "The construction subset has 16 runs per method. Revisions and research tasks have 8 and 6 "
        "runs per applicable method, respectively. Unevaluated method-task combinations are marked "
        "as absent, never counted as failures.",
        "",
        "Common model settings: temperature 0, thinking disabled, maximum 6,500 output tokens, "
        "40-second API timeout, no provider retries, 24 total model calls and a 180-second conversation "
        "deadline. The production outer arms also have eight outer calls and twelve tool calls per turn. "
        "Projects are fresh and planning memory is disabled. The staged adapter allows at most one "
        "schema correction and two physical feedback rounds, subject to original permissions. "
        "Ordinary single-voltage and transmission requests prohibit post-construction automatic repairs.",
        "",
        "The outer cohort used four concurrent workers; the construction adapters used two. "
        "Recorded wall times are descriptive because host contention and stage-specific prompts differ. "
        "The identical overall ceilings do not imply identical executed work or identical prompts.",
        "",
        "## Acceptance",
        "",
        "The primary endpoint requires the final requested artifact to pass the authored requirement "
        "checks, electrical/research checks, usable-export checks and, for revisions, saved-parent "
        "provenance and protected-attribute checks. Committed unauthorized changes invalidate a run. "
        "Blocked attempts, recoverable errors, and a missing conversational closing sentence do not "
        "invalidate an otherwise correct final artifact. Every-turn acceptance is also reported.",
        "",
        "The evaluator reloads saved OpenDSS or MATPOWER models, checks their contents and performs "
        "fresh physical validation. Distribution checks include element injections, phase and bus "
        "identity, line and transformer connections; transmission checks include export consistency "
        "and fresh electrical rules. Scene and seed checks are configuration-provenance evidence, "
        "not proof of geographic realism. The research checks include saved response and permission evidence.",
        "",
        "The original outer evaluator also reports a stricter metric that penalizes blocked unauthorized "
        "attempts. Raw grades remain unchanged. This report derives the final-artifact endpoint explicitly "
        "from the saved turn checks, as specified by the study protocol.",
        "",
        "## Results",
        "",
        "| Task group | Method | Final accepted | Every turn accepted | Requirements | Physical/export validation | Mean LLM calls | Median seconds |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in summary:
        if r["group"] == "all":
            continue
        n = r["n"]
        lines.append(
            f"| {r['group']} | {LABELS[r['arm']]} | {r['final_success']}/{n} "
            f"| {r['all_turns_success']}/{n} | {r['requirement_success']}/{n} "
            f"| {r['physical_success']}/{n} | {r['mean_llm_calls']:.2f} "
            f"| {r['median_seconds']:.1f} |"
        )
    lines.extend([
        "",
        "Physical validation above includes export-content verification; the usable-export flag "
        "additionally requires the model export and visualization files. All cost summaries include "
        "failed requests. Do not compare the all-task totals of methods evaluated on different task subsets.",
        "",
        "![Final artifact acceptance](figures/final_artifact_acceptance.png)",
        "",
        "![Construction effort](figures/construction_effort.png)",
        "",
        "![Task coverage](figures/task_coverage.png)",
        "",
        "## Failed runs",
        "",
        "| Task | Method | Repetition | Runtime status | Failed final checks / diagnostic |",
        "|---|---|---:|---|---|",
    ])
    for row in rows:
        if row["final_artifact_success"]:
            continue
        diagnosis = row["failure_cause"]
        if row.get("diagnostic"):
            diagnosis += ": " + row["diagnostic"].split("[type=")[0].strip()
        diagnosis = diagnosis.replace("\n", " ").replace("|", "/")
        lines.append(f"| {row['case_id']} | {LABELS[row['arm']]} | {row['repetition']} "
                     f"| {row['status']} | {diagnosis} |")
    lines.extend([
        "",
        "## Interpretation and limits",
        "",
        "A strong staged workflow can solve these ordinary generation requests with few model calls. "
        "Success by a simpler baseline is useful evidence about where additional orchestration is "
        "necessary. This experiment must not be used to claim that every request needs a long agent loop.",
        "",
        "The two single-plan construction failures are conflicting specification fields, rejected before "
        "power-flow evaluation. The staged adapter completed these tasks with two planning calls and no "
        "extra LLM schema-correction call. Thus this observation supports the staged workflow on these "
        "requests; it does not isolate a causal benefit of electrical repair.",
        "",
        "Revision and research results must be interpreted separately from ordinary construction. "
        "A successful initial model or intermediate revision is not a successful final requested artifact. "
        "The timeout traces for `revision_01` show an initial model-family ledger failure followed by "
        "successful construction, and repeated revision interpretation failures involving frozen "
        "preservation groups. Those are workflow failures, not proof of electrical infeasibility.",
        "",
        "For `revision_03`, the recorded parser classifies the supported instruction "
        "`Save another child; do not regenerate.` as unsupported, even while identifying the correct "
        "PV action and preservation groups. Repeated outer calls return the same block. "
        "A one-proposal repetition also failed its initial model-family contract and encountered a "
        "request timeout. Failure causes are stored in `failure_causes.csv` and linked to the raw traces. "
        "The actionable fixes are to distinguish artifact lifecycle instructions from electrical "
        "actions, and to anchor revision correction to user-specified protections instead of "
        "accidentally inferred frozen groups. These fixes were not applied during this frozen comparison.",
        "",
        "These are development requests, not unseen-network generalization evidence. The research "
        "subset contains only three task definitions. The transfer case requests a response interval "
        "of 0.98–1.02 relative to its baseline with no edits; it tests task routing and preservation, "
        "not nontrivial transfer-response redesign. The two distribution tasks request 1.10–1.30 "
        "relative response using geometry-only permissions. No multi-port coupling advantage, "
        "universal reliability, independent-controller benefit, or original-paper superiority follows "
        "from this cohort. No significance claim is made from two repetitions.",
        "",
        "Prior historical runs are retained in their original directories and are not silently mixed "
        "into these same-source denominators. Production code was not changed to improve this cohort's "
        "scores. Any subsequent fixes require a separately versioned comparison on all affected methods.",
        "",
        "## Reproducibility",
        "",
        "- `trial_results.csv` / `trial_results.json`: every live run and its final checks.",
        "- `summary.csv` / `summary.json`: aggregate counts and descriptive costs.",
        "- `analysis_provenance.json`: checksums of all 92 independent grades and the analysis script.",
        "- `figures/`: three plots in PNG and PDF.",
        "- `../outer/`: frozen production source, public prompts, private witnesses, raw traces and independent grades.",
        "- `../construction/`: frozen adapter, its manifest, raw proposals, exported models and independent grades.",
        "",
        "Rebuild the tables and figures without new API calls:",
        "",
        "```bash",
        "PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/gridgen-baseline-mpl \\",
        "  .venv/bin/python scripts/analyze_task_matched_baselines.py \\",
        "  --root experiments/baselines_20261020",
        "```",
        "",
    ])
    (root / "analysis/REPORT.md").write_text("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    cases = read(root / "cases.json")
    suite = read(root / "outer/suite.json")
    rows = []
    for case in cases:
        for rep in (0, 1):
            for arm in ("one_proposal", "full_outer"):
                rows.append(outer_row(root, case, arm, rep))
            if case["id"].startswith("construction_"):
                for arm in ("single_plan", "staged_tools"):
                    rows.append(construction_row(root, case, arm, rep))
    for row in rows:
        row["task_group"] = row["case_id"].split("_")[0]
        row.update(explain_failure(root, row))
    assert len(rows) == 92
    assert len({(r["case_id"], r["arm"], r["repetition"]) for r in rows}) == len(rows)
    summary = [summarize(rows, group, arm) for group in ("construction", "revision", "research", "all") for arm in ARMS]
    summary = [r for r in summary if r is not None]
    folder = root / "analysis"
    folder.mkdir(exist_ok=True)
    write_csv(folder / "trial_results.csv", rows)
    write_csv(folder / "summary.csv", summary)
    write_csv(folder / "failure_causes.csv", [
        {key: row.get(key) for key in ("case_id", "arm", "repetition", "status", "failure_cause",
                                      "failure_evidence", "independent_grade")}
        for row in rows if not row["final_artifact_success"]
    ])
    save(folder / "trial_results.json", rows)
    save(folder / "summary.json", dict(model=suite["model"], source_hash=suite["source_hash"],
                                      planned=92, observed=len(rows), summaries=summary))
    inputs = [Path(r["independent_grade"]) for r in rows]
    save(folder / "analysis_provenance.json", {
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "input_sha256": {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
        "primary_endpoint": "Final requested turn passes saved-artifact checks; no committed unauthorized changes.",
        "secondary_endpoint": "Every requested turn passes saved-artifact checks.",
        "recoverable_errors": "Blocked attempts and conversational status are diagnostics, not primary failures.",
    })
    figures(root, rows, summary, cases)
    markdown_report(root, rows, summary, cases, suite)
    for row in summary:
        print(json.dumps(row))
    print("Failures:")
    for row in rows:
        if not row["final_artifact_success"]:
            print(json.dumps({key: row.get(key) for key in ("case_id", "arm", "repetition", "status", "failures", "diagnostic")}))


if __name__ == "__main__":
    main()
