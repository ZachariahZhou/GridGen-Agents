"""Research-targeted daily synthesis with measured feedback and final replay."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import numpy as np

from .artifacts import atomic_json, file_digest
from .scenario_contract import ScenarioDesignPlan
from .scenario_curves import transform_profiles, CURRENT_CURVE_ALGORITHM, LEGACY_CURVE_ALGORITHM
from .scenario_metrics import assess_goals, search_signals
from .timeseries_profiles import build_profiles, load_model
from .timeseries_export import export_daily, write_profiles_csv
from .timeseries_evaluation import evaluate_daily


def _read_measurements(path):
    records=[]
    opener=gzip.open if str(path).endswith('.gz') else open
    with opener(path,'rt') as stream:
        for line in stream:
            try:records.append(json.loads(line))
            except ValueError:break
    return records


def _solve(feeder,profiles,plan,directory):
    from .dss_worker import solve_daily
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    atomic_json(directory/'profiles.json',profiles)
    master=export_daily(feeder,profiles,directory/'opendss')
    (directory/'measurements.jsonl').touch()
    error=None
    try:solve_daily(master,directory/'profiles.json',directory)
    except Exception as exc:error=dict(type=type(exc).__name__,message=str(exc))
    measurements=_read_measurements(directory/'measurements.jsonl')
    electrical=evaluate_daily(profiles,measurements,plan)
    if error:electrical.update(accepted=False,execution_error=error)
    return measurements,electrical


def _preflight(feeder,profiles,contract):
    issues=[]
    buses={b.id.casefold() for b in feeder.buses}
    lines={x.id.casefold() for x in feeder.lines}
    tx={x.id.casefold() for x in getattr(feeder,'transformers',[])}
    for g in contract.goals:
        if g.element_id:
            available={'bus_voltage_pu':buses,'line_loading':lines,'transformer_loading':tx}[g.metric]
            if g.element_id.casefold() not in available:issues.append(f'{g.id}: unknown {g.metric} element {g.element_id}')
        if g.metric=='transformer_loading' and not tx:issues.append(f'{g.id}: this model has no explicit transformer')
        if g.metric=='reverse_flow_hours' and g.lower and g.lower>g.end_hour-g.start_hour:
            issues.append(f'{g.id}: required duration exceeds its measurement window')
        if g.metric=='peak_load_hour':
            if (g.lower is not None and g.lower>=g.end_hour) or (g.upper is not None and g.upper<g.start_hour):
                issues.append(f'{g.id}: peak-hour target lies outside its measurement window')
        if g.metric=='load_energy_kwh' and g.start_hour==0 and g.end_hour==24 and contract.preserve_load_energy:
            val=profiles['energy']['load_kwh']
            if (g.lower is not None and val<g.lower-1e-7) or (g.upper is not None and val>g.upper+1e-7):
                issues.append(f'{g.id}: requested daily energy conflicts with preserve_load_energy; reference is {val:.8g} kWh')
    if not any(c['pv_capacity_kw']>0 for c in profiles['channels']):
        for g in contract.goals:
            if (g.metric in ('pv_energy_kwh','reverse_flow_hours') and g.lower and g.lower>0) or g.metric=='load_pv_correlation':
                issues.append(f'{g.id}: no installed PV is available in this immutable feeder')
    # Validate selectors before any solver invocation.
    transform_profiles(profiles,contract,[0.]*len(contract.controls))
    return issues


def _score(electrical,goals,plan):
    if not electrical['delivery_pass']:return 1e6+goals['total_goal_gap']
    violation=0.
    if plan.purpose=='normal_operation':
        for r in electrical['rows']:
            violation=max(violation,(plan.voltage_min_pu-r['min_voltage_pu'])/.01,
                (r['max_voltage_pu']-plan.voltage_max_pu)/.01,
                (max(r['max_line_loading'],r['max_transformer_loading'])-plan.loading_limit)/.1)
    return goals['total_goal_gap']+max(0.,violation)*10


def _signals(candidate,contract):
    y,lo,hi=search_signals(candidate['profiles'],candidate['measurements'],contract,candidate['assessment'])
    if contract.baseline.purpose=='normal_operation':
        rows=candidate['electrical']['rows']
        valid=[r for r in rows if r['converged']]
        extra=[min((r['min_voltage_pu'] for r in valid),default=0)/.01,
            max((r['max_voltage_pu'] for r in valid),default=2)/.01,
            max((max(r['max_line_loading'],r['max_transformer_loading']) for r in valid),default=10)/.1]
        y=np.r_[y,extra];lo=np.r_[lo,contract.baseline.voltage_min_pu/.01,-np.inf,-np.inf]
        hi=np.r_[hi,np.inf,contract.baseline.voltage_max_pu/.01,contract.baseline.loading_limit/.1]
    return np.nan_to_num(y,nan=1e6,posinf=1e6,neginf=-1e6),lo,hi


def run_scenario_design(model_path,contract,output_directory,*,context=None):
    contract=ScenarioDesignPlan.model_validate(contract)
    model_path=Path(model_path).resolve();directory=Path(output_directory).resolve()
    feeder=load_model(model_path);base=build_profiles(feeder,contract.baseline)
    issues=_preflight(feeder,base,contract)
    directory.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(model_path,directory/'feeder.json')
    original_hash=file_digest(model_path)
    atomic_json(directory/'contract.json',contract.model_dump(mode='json'))
    atomic_json(directory/'baseline_profiles.json',base)
    if context is not None:atomic_json(directory/'request.json',context)
    if contract.baseline.profile_source=='simbench':
        shutil.copyfile(Path(__file__).parent/'data/daily_simbench_profiles.json',directory/'source_profile_library.json')
    if issues:
        result=dict(status='contract_conflict',accepted=False,issues=issues,evaluations=0,
            directory=str(directory),source_model_sha256=original_hash)
        atomic_json(directory/'summary.json',result)
        files={str(p.relative_to(directory)):file_digest(p) for p in sorted(directory.rglob('*')) if p.is_file()}
        atomic_json(directory/'manifest.json',dict(artifact_kind='scenario_design',schema_version=1,files=files))
        return result
    from .solver_accounting import SolverMeter, solver_phase
    from scipy.optimize import lsq_linear
    controls=contract.controls;n=len(controls)
    low=np.array([c.lower for c in controls]);high=np.array([c.upper for c in controls])
    trace=[];cache={};physical_cache={};best=None;baseline_result=None;evaluations=0
    (directory/'candidates').mkdir()

    def evaluate(x,reason):
        nonlocal evaluations,best,baseline_result
        x=np.clip(x,low,high);key=tuple(np.round(x,10))
        if key in cache:return cache[key]
        if evaluations>=contract.max_evaluations:return None
        curve_diagnostics={}
        try:profiles=transform_profiles(base,contract,x,diagnostics=curve_diagnostics)
        except ValueError as exc:
            trace.append(dict(parameters=x.tolist(),proposal=reason,status='rejected_curve_constraint',error=str(exc),ac_calls=0))
            cache[key]=None;return None
        digest=hashlib.sha256(json.dumps(profiles,sort_keys=True).encode()).hexdigest()
        if digest in physical_cache:
            cache[key]=physical_cache[digest];return cache[key]
        with tempfile.TemporaryDirectory(prefix='scenario-',dir=directory) as tmp:
            calls_before=meter.snapshot()['total_ac_calls']
            measurements,electrical=_solve(feeder,profiles,contract.baseline,tmp)
        idx=evaluations;evaluations+=1
        with gzip.open(directory/f'candidates/{idx:03d}.jsonl.gz','wt') as stream:
            for r in measurements:stream.write(json.dumps(r,separators=(',',':'))+'\n')
        assessment=assess_goals(profiles,measurements,contract)
        score=_score(electrical,assessment,contract.baseline)
        passed=electrical['accepted'] and assessment['goals_pass']
        candidate=dict(parameters=x.tolist(),profiles=profiles,measurements=measurements,electrical=electrical,
            assessment=assessment,score=score,accepted=passed,index=idx,curve_diagnostics=curve_diagnostics)
        cache[key]=candidate;physical_cache[digest]=candidate
        trace.append(dict(index=idx,parameters=x.tolist(),proposal=reason,status='accepted' if passed else 'target_not_met',
            score=score,goals=assessment['goals'],delivery_pass=electrical['delivery_pass'],
            operational_pass=electrical['operational_pass'],execution_error=electrical.get('execution_error'),
            ac_calls=meter.snapshot()['total_ac_calls']-calls_before,
            curve_diagnostics=curve_diagnostics,
            measurements=f'candidates/{idx:03d}.jsonl.gz',profiles_sha256=digest))
        atomic_json(directory/'search_trace.json',trace)
        if best is None or (passed and not best['accepted']) or (passed==best['accepted'] and score<best['score']):best=candidate
        if baseline_result is None:baseline_result=candidate
        atomic_json(directory/'search_progress.json',dict(evaluations=evaluations,best_index=best['index'],
            best_score=best['score'],goals_pass=best['assessment']['goals_pass']))
        return candidate

    with SolverMeter() as meter:
        with solver_phase('scenario_search'):
            evaluate(np.zeros(n),'reference')
            rng=np.random.default_rng(contract.search_seed);trust=.7;attempts=0
            while not best['accepted'] and evaluations<contract.max_evaluations and attempts<contract.max_evaluations*3:
                attempts+=1;origin=best;x=np.array(origin['parameters']);y,lo,hi=_signals(origin,contract)
                jac=[]
                for j in range(n):
                    step=min(.15,high[j]-x[j])
                    if step<.02:step=-min(.15,x[j]-low[j])
                    probe=x.copy();probe[j]+=step
                    c=evaluate(probe,'local_sensitivity')
                    if best['accepted']:break
                    jac.append((_signals(c,contract)[0]-y)/step if c is not None and abs(step)>1e-10 else np.zeros(len(y)))
                if best['accepted'] or evaluations>=contract.max_evaluations:break
                desired=np.clip(y,lo,hi)
                # Aim slightly inside finite target intervals to avoid numerical boundary chasing.
                for k in range(len(y)):
                    if y[k]<lo[k] and np.isfinite(hi[k]):desired[k]=lo[k]+.15*(hi[k]-lo[k])
                    if y[k]>hi[k] and np.isfinite(lo[k]):desired[k]=hi[k]-.15*(hi[k]-lo[k])
                matrix=np.array(jac).T
                dl=np.maximum(low-x,-trust);du=np.minimum(high-x,trust)
                try:
                    delta=lsq_linear(np.vstack([matrix,np.eye(n)*1e-4]),np.r_[desired-y,np.zeros(n)],
                        bounds=(dl,du),tol=1e-8).x
                    evaluate(x+delta,'measured_sensitivity_step')
                except (ValueError,np.linalg.LinAlgError):pass
                if best['accepted']:break
                if best['score']>=origin['score']-1e-7:
                    # Explicit authorized boundaries rescue flat duration/peak objectives.
                    j=(attempts-1)%n;probe=x.copy()
                    probe[j]=high[j] if ((attempts-1)//n)%2==0 else low[j]
                    evaluate(probe,'authorized_boundary')
                    if not best['accepted'] and best['score']>=origin['score']-1e-7:
                        evaluate(rng.uniform(low,high),'bounded_exploration')
                    trust=max(.1,trust*.7)
                else:trust=min(1.,trust*1.2)
        # A fresh context independently replays the selected profile, including unsuccessful best efforts.
        with solver_phase('scenario_final_replay'):
            final_measures,final_electrical=_solve(feeder,best['profiles'],contract.baseline,directory/'selected')
    final_goals=assess_goals(best['profiles'],final_measures,contract)
    source_preserved=file_digest(model_path)==original_hash
    accepted=bool(final_electrical['accepted'] and final_goals['goals_pass'] and source_preserved)
    result=dict(status='completed' if accepted else 'target_not_met',accepted=accepted,
        directory=str(directory),evaluations=evaluations,max_evaluations=contract.max_evaluations,
        selected_index=best['index'],selected_parameters=best['parameters'],
        curve_algorithm=CURRENT_CURVE_ALGORITHM,selected_curve_diagnostics=best['curve_diagnostics'],
        baseline_goals_pass=baseline_result['assessment']['goals_pass'],baseline_goals=baseline_result['assessment']['goals'],
        goals=final_goals['goals'],total_goal_gap=final_goals['total_goal_gap'],
        delivery_pass=final_electrical['delivery_pass'],operational_pass=final_electrical['operational_pass'],
        converged_steps=final_electrical['converged_steps'],profile_matched_steps=final_electrical['profile_matched_steps'],
        source_model_sha256=original_hash,source_preserved=source_preserved,solver_accounting=meter.snapshot(),
        final_execution_error=final_electrical.get('execution_error'),
        active_control_bounds=[c.id for c,x in zip(controls,best['parameters']) if min(abs(x-c.lower),abs(x-c.upper))<1e-5],
        interpretation='Final targets require exact interval acceptance. Unmet targets are not a proof of infeasibility.')
    from .scenario_diagnostics import diagnose_scenario
    result['diagnosis']=diagnose_scenario(contract,result,trace)
    from .research_case_delivery import write_case_card
    result['research_case']=write_case_card(directory,result)
    atomic_json(directory/'search_trace.json',trace)
    atomic_json(directory/'summary.json',result)
    atomic_json(directory/'selected/electrical_assessment.json',final_electrical)
    write_profiles_csv(best['profiles'],directory/'selected/profiles.csv')
    with (directory/'goals.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(final_goals['goals'][0]));writer.writeheader();writer.writerows(final_goals['goals'])
    from .scenario_plots import plot_research_scenario
    plot_research_scenario(base,best['profiles'],baseline_result['electrical'],final_electrical,trace,contract,directory)
    (directory/'README.md').write_text('# Research-targeted daily scenario\n\n'
        'contract.json defines all goals and editing permissions. feeder.json is immutable. '
        'baseline_profiles.json and source_profile_library.json (when present) record the reference. '
        'selected/profiles.csv and selected/opendss/RunDaily.dss are directly usable. '
        'Selected curves were replayed in a fresh native solver context. summary.json and goals.csv report exact acceptance. '
        'search_trace.json retains all evaluated and rejected candidates; compressed native readbacks are in candidates/.\n\n'
        'This is reference-informed scenario synthesis, not a trained generative model, regional forecast or dynamic simulation. '
        'Positive source power denotes import; reverse flow uses a -0.01 kW deadband. Window ends are exclusive. '
        'Ramp metrics use adjacent intervals within the specified window. Phase allocations and base P/Q ratios remain fixed. '
        'Source-profile daylight support, installed PV and explicit load peaks bound all edits. '
        'Stress-test acceptance does not imply normal operating limits. Unmet targets do not prove infeasibility.\n\n'
        'SimBench-derived data retain their ODbL-1.0 / DbCL-1.0 attribution and licenses in the source library.\n')
    files={str(p.relative_to(directory)):file_digest(p) for p in sorted(directory.rglob('*')) if p.is_file()}
    atomic_json(directory/'manifest.json',dict(artifact_kind='scenario_design',schema_version=1,files=files))
    return read_scenario_design(directory)


def read_scenario_design(directory):
    directory=Path(directory).resolve();manifest=json.loads((directory/'manifest.json').read_text())
    summary=json.loads((directory/'summary.json').read_text())
    conflict=summary.get('status')=='contract_conflict'
    required={'feeder.json','contract.json','baseline_profiles.json','summary.json'}
    if not conflict:required|={'search_trace.json',
        'selected/profiles.json','selected/measurements.jsonl','selected/opendss/RunDaily.dss','selected/profiles.csv'}
    if not required.issubset(manifest['files']):raise ValueError('Scenario integrity manifest is incomplete')
    for name,digest in manifest['files'].items():
        path=(directory/name).resolve()
        if not path.is_relative_to(directory) or not path.is_file() or file_digest(path)!=digest:
            raise ValueError('Scenario artifact integrity failed: '+name)
    contract=ScenarioDesignPlan.model_validate_json((directory/'contract.json').read_text())
    library=directory/'source_profile_library.json' if contract.baseline.profile_source=='simbench' else None
    if library and 'source_profile_library.json' not in manifest['files']:raise ValueError('Scenario integrity: source library missing')
    base=build_profiles(load_model(directory/'feeder.json'),contract.baseline,source_library=library)
    if base!=json.loads((directory/'baseline_profiles.json').read_text()):raise ValueError('Scenario reference differs from contract')
    if file_digest(directory/'feeder.json')!=summary['source_model_sha256']:raise ValueError('Scenario feeder integrity failed')
    if conflict:
        issues=_preflight(load_model(directory/'feeder.json'),base,contract)
        if not issues or summary.get('accepted') is not False or summary.get('evaluations')!=0 or issues!=summary.get('issues'):
            raise ValueError('Scenario conflict acceptance differs from the source contract')
        return dict(summary,directory=str(directory))
    algorithm=summary.get('curve_algorithm',LEGACY_CURVE_ALGORITHM)
    profiles=json.loads((directory/'selected/profiles.json').read_text())
    if algorithm==CURRENT_CURVE_ALGORITHM:
        from .scenario_projection import validate_redistribution
        from .scenario_curves import _mask
        preferred=transform_profiles(base,contract,summary['selected_parameters'],algorithm=LEGACY_CURVE_ALGORITHM)
        validate_redistribution(base,preferred,profiles,contract,summary['selected_parameters'],
            [_mask(c) for c in contract.controls],summary.get('selected_curve_diagnostics',{}))
    elif profiles!=transform_profiles(base,contract,summary['selected_parameters'],algorithm=algorithm):
        raise ValueError('Scenario profiles differ from authorized edits')
    measurements=_read_measurements(directory/'selected/measurements.jsonl')
    electrical=evaluate_daily(profiles,measurements,contract.baseline);goals=assess_goals(profiles,measurements,contract)
    accepted=electrical['accepted'] and goals['goals_pass'] and summary['source_preserved'] and not summary.get('final_execution_error')
    expected=dict(accepted=accepted,goals=goals['goals'],total_goal_gap=goals['total_goal_gap'],
        delivery_pass=electrical['delivery_pass'],operational_pass=electrical['operational_pass'],
        converged_steps=electrical['converged_steps'],profile_matched_steps=electrical['profile_matched_steps'])
    for key,value in expected.items():
        if summary.get(key)!=value:raise ValueError('Scenario acceptance differs from measured evidence: '+key)
    from .research_case_delivery import verify_case_card
    verify_case_card(directory,summary)
    return dict(summary,directory=str(directory))
