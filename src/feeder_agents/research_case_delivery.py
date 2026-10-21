"""A research case is a declared task, immutable model, inputs and checked evidence.

This delivery layer reports existing numerical conclusions. It does not certify
arbitrary language interpretation, optimize a controller, or infer realism.
"""
import csv
import io
import json
from pathlib import Path

import numpy as np

from .artifacts import atomic_json, file_digest
from .scenario_contract import ScenarioDesignPlan

CASE_FILES=('research_case.json','requirements.csv','RESEARCH_CASE.md','reproduce_case.py')


def build_case_card(directory,result,*,delivery_helpers=True):
    """Derive a card from a numerically verified result or just-completed replay."""
    from .timeseries_profiles import load_model
    directory=Path(directory)
    read=lambda name:json.loads((directory/name).read_text())
    contract=ScenarioDesignPlan.model_validate(read('contract.json'))
    feeder=load_model(directory/'feeder.json');base=read('baseline_profiles.json');selected=read('selected/profiles.json')
    context=read('request.json') if (directory/'request.json').is_file() else {}
    original=context.get('original_request')
    rows=[]

    def add(id,kind,expected,observed,passed,evidence,required=True):
        rows.append(dict(id=id,kind=kind,required=required,expected=expected,observed=observed,
            passed=bool(passed),evidence=evidence))

    add('model_unchanged','protection',result['source_model_sha256'],file_digest(directory/'feeder.json'),
        file_digest(directory/'feeder.json')==result['source_model_sha256'] and result.get('source_preserved',False),'feeder.json')
    add('time_grid','input',dict(points=96,interval_minutes=15),
        dict(points=len(selected['timestamps']),interval_minutes=contract.baseline.interval_minutes),
        len(selected['timestamps'])==96 and contract.baseline.interval_minutes==15,'selected/profiles.json')
    errors=[];caps=[];pq=[];pv=[];dark=[];connections=[]
    for a,b in zip(base['channels'],selected['channels']):
        p=np.asarray(b['p_load_kw']);q=np.asarray(b['q_load_kvar']);solar=np.asarray(b['p_pv_kw'])
        errors.append(abs(sum(p)-sum(a['p_load_kw']))*.25)
        caps.append(float(p.max()-max(a['p_load_kw'])*contract.load_peak_limit_ratio))
        expected=p*(a['base_kvar']/a['base_kw']) if a['base_kw'] else np.asarray(a['q_load_kvar'])
        pq.append(float(np.max(np.abs(q-expected))))
        pv.append(bool(np.all(solar>=-1e-9) and np.all(solar<=a['pv_capacity_kw']+1e-9)))
        dark.append(bool(np.all(np.abs(solar[np.asarray(a['p_pv_kw'])==0])<=1e-9)))
        connections.append(all(a[k]==b[k] for k in ('element_id','load_id','bus_id','phases','base_kw','base_kvar','pv_capacity_kw')))
    add('connections_and_ratings','protection','Original customers, buses, phases and nameplates',
        len(selected['channels']),len(base['channels'])==len(selected['channels']) and all(connections),'baseline_profiles.json; selected/profiles.json')
    add('load_energy_preserved','protection','Per-channel daily energy error <=1e-6 kWh',max(errors,default=0.),
        max(errors,default=0.)<=1e-6,'baseline_profiles.json; selected/profiles.json',contract.preserve_load_energy)
    add('load_peak_permission','protection',dict(reference_peak_multiplier=contract.load_peak_limit_ratio),
        dict(max_excess_kw=max(caps,default=0.)),max(caps,default=0.)<=1e-7,'contract.json; selected/profiles.json')
    add('fixed_power_factor','protection','Original per-channel P/Q ratios',dict(max_error_kvar=max(pq,default=0.)),
        max(pq,default=0.)<=1e-7,'selected/profiles.json')
    add('pv_nameplate_and_support','protection','Original PV capacity and source daylight support',
        dict(capacity_pass=all(pv),support_pass=all(dark)),all(pv) and all(dark),'baseline_profiles.json; selected/profiles.json')
    for goal,actual in zip(contract.goals,result['goals']):
        add('research:'+goal.id,'research_target',goal.model_dump(mode='json'),actual['value'],actual['passed'],
            'contract.json; selected/profiles.json; selected/measurements.jsonl')
    add('electrical_delivery','validation','96 converged, matched and balanced AC intervals',
        dict(converged=result['converged_steps'],profile_matched=result['profile_matched_steps']),result['delivery_pass'],
        'selected/measurements.jsonl')
    add('operating_limits','validation',dict(voltage_min_pu=contract.baseline.voltage_min_pu,
        voltage_max_pu=contract.baseline.voltage_max_pu,loading_limit=contract.baseline.loading_limit),
        result['operational_pass'],result['operational_pass'],'selected/measurements.jsonl',contract.baseline.purpose=='normal_operation')
    return dict(schema_version=1,case_kind='distribution_research_day',
        accepted_under_declared_contract=bool(result['accepted'] and all(r['passed'] for r in rows if r['required'])),
        intent=dict(entry='natural_language_contract' if original else 'structured_contract',original_request=original,
            parent=context.get('parent'),scope='Saved scenario contract; upstream model requirements are not reinterpreted here.',
            language_semantics_independently_certified=False),
        model=dict(bus_count=len(feeder.buses),line_count=len(feeder.lines),transformer_count=len(getattr(feeder,'transformers',[])),
            load_count=len(feeder.loads),phase_mode=getattr(feeder,'phase_mode','explicit_hierarchy'),
            saved_load_kw=sum(l.kw for l in feeder.loads),saved_pv_kw=sum(l.pv_kw for l in feeder.loads),sha256=file_digest(directory/'feeder.json')),
        operating_inputs=dict(date=contract.baseline.date.isoformat(),timezone=contract.baseline.timezone,
            points=96,interval_minutes=15,load_reference=contract.baseline.load_reference,
            pv_reference=contract.baseline.pv_reference,source=contract.baseline.profile_source,
            interpretation='Reference-informed research day; not an observed or probabilistically calibrated day.'),
        contract_sha256=file_digest(directory/'contract.json'),requirements=rows,
        execution=dict(status=result['status'],converged_steps=result['converged_steps'],
            source_preserved=result.get('source_preserved',False),ac_calls=result['solver_accounting']['total_ac_calls']),
        artifacts=dict(model='feeder.json',requirements='contract.json',inputs='selected/profiles.csv',
            runnable_model='selected/opendss/RunDaily.dss',native_measurements='selected/measurements.jsonl',
            replay='reproduce_case.py' if delivery_helpers else None,
            requirement_table='requirements.csv' if delivery_helpers else None),
        study_boundary=['Fixed-control distribution QSTS, one day at 15-minute resolution.',
            'Downstream controllers and optimizers have separate settings and acceptance criteria.',
            'No claim of dynamic stability, annual probability, or regional statistical realism.'])


def _requirements_csv(card):
    stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=list(card['requirements'][0]))
    writer.writeheader()
    for row in card['requirements']:
        writer.writerow({k:json.dumps(v,ensure_ascii=True,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in row.items()})
    return stream.getvalue()


def _brief(card):
    return dict(card='research_case.json',requirements='requirements.csv',replay='reproduce_case.py',
        accepted_under_declared_contract=card['accepted_under_declared_contract'],
        required_checks=sum(r['required'] for r in card['requirements']),
        passed_required_checks=sum(r['required'] and r['passed'] for r in card['requirements']))


def write_case_card(directory,result):
    directory=Path(directory);card=build_case_card(directory,result)
    atomic_json(directory/'research_case.json',card)
    (directory/'requirements.csv').write_text(_requirements_csv(card),newline='')
    (directory/'RESEARCH_CASE.md').write_text('# Complete research case under a declared task\n\n'
        'This case contains an immutable grid model, operating inputs, explicit research requirements, '
        'solver-ready exports and measured acceptance evidence. See research_case.json and requirements.csv '
        'for the exact tested statements and their outcomes. Completeness refers to this declared task.\n\n'
        f"Accepted under the declared contract: **{card['accepted_under_declared_contract']}**. "
        'Passing a scenario contract does not independently certify every interpretation of its source prose. '
        'Observed model counts are not invented user requirements. Optional response design and downstream '
        'algorithms have their own protocols.\n\n'
        'Install the matching GridGen-Agents source with the scenarios extra. '
        'Run `python reproduce_case.py --output /path/to/new/replay` for a fresh 96-point AC replay. '
        'The output must be outside this saved case and must not already exist. '
        'Compile selected/opendss/RunDaily.dss to use the supplied model directly.\n\n'
        'The canonical profiles.csv timestamps are interval starts. OpenDSS daily clock 00:15 '
        'represents the first interval [00:00,00:15). Source profile licenses and provenance remain '
        'in the saved profile library and base README.\n')
    (directory/'reproduce_case.py').write_text('"""Replay this saved case with the matching installed GridGen-Agents version."""\n'
        'import argparse\nimport json\nfrom pathlib import Path\n'
        'from feeder_agents.research_case_delivery import replay_case\n\n'
        'if __name__ == "__main__":\n'
        '    parser=argparse.ArgumentParser()\n'
        '    parser.add_argument("--output",type=Path,required=True)\n'
        '    args=parser.parse_args()\n'
        '    print(json.dumps(replay_case(Path(__file__).resolve().parent,args.output),indent=2))\n')
    return _brief(card)


def verify_case_card(directory,result):
    directory=Path(directory);manifest=json.loads((directory/'manifest.json').read_text())
    present=set(CASE_FILES)&set(manifest['files'])
    if not present and 'research_case' not in result:return  # Legacy artifact.
    if present!=set(CASE_FILES):raise ValueError('Research case card delivery is incomplete')
    expected=build_case_card(directory,result)
    if json.loads((directory/'research_case.json').read_text())!=expected or result.get('research_case')!=_brief(expected):
        raise ValueError('Research case card differs from contract and measured evidence')
    with (directory/'requirements.csv').open(newline='') as stream:actual=stream.read()
    if actual!=_requirements_csv(expected):raise ValueError('Research case card requirement table differs from evidence')


def replay_case(directory,output_directory):
    from .scenario_design import read_scenario_design,_solve
    from .scenario_metrics import assess_goals
    from .timeseries_profiles import load_model
    from .solver_accounting import SolverMeter,solver_phase
    source=Path(directory).resolve();target=Path(output_directory).resolve()
    if target==source or target.is_relative_to(source):raise ValueError('Replay output must be outside the source case')
    result=read_scenario_design(source)
    if result.get('status')=='contract_conflict':raise ValueError('A rejected contract has no runnable selected case')
    if target.exists():raise FileExistsError('Replay output already exists')
    contract=ScenarioDesignPlan.model_validate_json((source/'contract.json').read_text())
    profiles=json.loads((source/'selected/profiles.json').read_text());feeder=load_model(source/'feeder.json')
    with SolverMeter() as meter,solver_phase('independent_case_replay'):
        measurements,electrical=_solve(feeder,profiles,contract.baseline,target)
    goals=assess_goals(profiles,measurements,contract)
    read_scenario_design(source)  # Recheck immutable source evidence after execution.
    replay=dict(accepted=bool(electrical['accepted'] and goals['goals_pass']),
        converged_steps=electrical['converged_steps'],delivery_pass=electrical['delivery_pass'],
        operational_pass=electrical['operational_pass'],goals=goals['goals'],
        solver_accounting=meter.snapshot(),source_manifest_sha256=file_digest(source/'manifest.json'),
        interpretation='Fresh fixed-input replay; no synthesis or permission modification.')
    atomic_json(target/'replay_summary.json',replay)
    return replay
