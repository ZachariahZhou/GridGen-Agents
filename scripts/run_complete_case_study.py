"""Paired task evidence and an external PV-curtailment use of saved research cases.

The synthesis contract and the downstream experiment are distinct. Curtailment
is explicitly allowed only in the external study; no generator target is reset.
"""
import argparse
from copy import deepcopy
import csv
import json
from pathlib import Path

import numpy as np

from feeder_agents.artifacts import atomic_json,file_digest
from feeder_agents.research_case_delivery import build_case_card
from feeder_agents.scenario_contract import ScenarioDesignPlan
from feeder_agents.scenario_design import run_scenario_design,read_scenario_design,_read_measurements,_solve
from feeder_agents.scenario_metrics import assess_goals
from feeder_agents.timeseries_evaluation import evaluate_daily
from feeder_agents.timeseries_profiles import load_model
from feeder_agents.solver_accounting import SolverMeter,solver_phase


def curtail_existing_pv(profiles,measurements,import_margin_kw=.5,export_deadband_kw=.01):
    """One offline AC-feedback update; decrease existing PV to limit source export."""
    if len(measurements)!=96:raise ValueError('Curtailment needs all 96 measured source powers')
    source=np.array([r['source_kw'] for r in measurements],dtype=float)
    if not np.isfinite(source).all():raise ValueError('Source power must be finite')
    pv=np.sum([c['p_pv_kw'] for c in profiles['channels']],axis=0)
    reduction=np.where(source<-export_deadband_kw,np.minimum(pv,-source+import_margin_kw),0.)
    fraction=np.divide(reduction,pv,out=np.zeros_like(pv),where=pv>0)
    out=deepcopy(profiles)
    for channel in out['channels']:channel['p_pv_kw']=(np.array(channel['p_pv_kw'])*(1-fraction)).tolist()
    out['energy']['pv_kwh']=sum(sum(c['p_pv_kw']) for c in out['channels'])*.25
    return out


def protocol(root):
    old=Path('experiments/research_scenarios_v2_20261014')
    repairs=Path('experiments/research_scenario_repairs_20261014')
    existing=[('rural_evening_peak',old/'rural_evening_peak','rural'),
        ('rural_midday_export',old/'rural_midday_export','rural'),
        ('rural_export_shape_constraints',repairs/'rural_export_shape_constraints','rural'),
        ('urban_pv_energy',old/'urban_pv_energy','urban'),
        ('hierarchy_bus_voltage',old/'hierarchy_bus_voltage','hierarchy'),
        ('hierarchy_transformer_peak_permission_1p2',repairs/'hierarchy_transformer_peak_permission_1p2','hierarchy')]
    tasks=[dict(id=name,source=str(path),network=family,origin='existing_development_case',
        source_manifest_sha256=file_digest(path/'manifest.json')) for name,path,family in existing]
    for family,parent in [('urban','urban_pv_energy'),('hierarchy','hierarchy_bus_voltage')]:
        source=old/parent;feeder=load_model(source/'feeder.json');total=sum(l.kw for l in feeder.loads)
        plan=json.loads((source/'contract.json').read_text())['baseline']
        tasks.append(dict(id=family+'_export_shape',network=family,origin='new_predeclared_task',
            source=str(root/'new_scenarios'/(family+'_export_shape')),model=str(source/'feeder.json'),
            model_sha256=file_digest(source/'feeder.json'),contract=dict(baseline=plan,
                goals=[dict(id='export_duration',metric='reverse_flow_hours',start_hour=10,end_hour=14,lower=3,upper=4),
                    dict(id='aggregate_peak',metric='peak_load_kw',upper=total),
                    dict(id='ramp',metric='max_load_ramp_kw',upper=.25*total)],
                controls=[dict(id='midday_load',kind='load_window',start_hour=10,end_hour=14,lower=-.95,upper=0,transition_hours=2)],
                preserve_load_energy=True,load_peak_limit_ratio=1,max_evaluations=24,search_seed=29)))
    return dict(version=1,tasks=tasks,paired_arms=['reference','designed'],
        external_study=dict(policy='Uniform proportional curtailment of existing PV during measured export',
            source_export_deadband_kw=.01,import_margin_kw=.5,max_ac_feedback_passes=3,
            source_target='No interval with source_kw < -0.01',
            fixed=['Feeder topology/equipment','All active/reactive load profiles','Installed PV capacities'],
            allowed=['Decrease existing PV active output, independently at each quarter-hour'],
            interpretation='Offline steady-state AC-feedback study, not a dynamic or automatic Agent controller.'),
        synthesis_interpretation='Six existing development examples and two predeclared additional tasks; no unseen generalization claim.')


def export_metrics(measurements):
    source=np.array([r['source_kw'] for r in measurements]);loss=np.array([r['loss_kw'] for r in measurements])
    return dict(export_hours=float(np.count_nonzero(source<-.01)*.25),
        export_kwh=float(np.maximum(-source,0).sum()*.25),import_kwh=float(np.maximum(source,0).sum()*.25),
        loss_kwh=float(loss.sum()*.25),min_voltage_pu=min(r['min_voltage_pu'] for r in measurements),
        max_voltage_pu=max(r['max_voltage_pu'] for r in measurements))


def validate_source(task,source):
    source=Path(source)
    if task['origin']=='new_predeclared_task':
        actual=ScenarioDesignPlan.model_validate_json((source/'contract.json').read_text())
        expected=ScenarioDesignPlan.model_validate(task['contract'])
        if actual!=expected:raise ValueError('Saved synthesis contract differs from the frozen task')
        if file_digest(source/'feeder.json')!=task['model_sha256']:
            raise ValueError('Saved synthesis model differs from the frozen task')
    elif file_digest(source/'manifest.json')!=task['source_manifest_sha256']:
        raise ValueError('Frozen source artifact changed')


def validate_downstream_settings(output,policy):
    if json.loads((Path(output)/'study_settings.json').read_text())!=policy:
        raise ValueError('Cached downstream policy differs from the frozen study')


def verify_downstream_values(output,entry,profiles,measurements,contract,policy):
    """Recompute cached outcomes and each control update from native evidence."""
    validate_downstream_settings(output,policy)
    if not 1<=entry['passes']<=policy['max_ac_feedback_passes']:
        raise ValueError('Downstream feedback-pass count violates its protocol')
    current_profiles=profiles;current_measurements=measurements
    for iteration in range(entry['passes']):
        expected=curtail_existing_pv(current_profiles,current_measurements,policy['import_margin_kw'],policy['source_export_deadband_kw'])
        step=Path(output)/f'pass_{iteration+1}'
        actual=json.loads((step/'profiles.json').read_text())
        if actual!=expected:raise ValueError('Downstream inputs differ from the declared curtailment rule')
        current_measurements=_read_measurements(step/'measurements.jsonl');current_profiles=actual
        electrical=evaluate_daily(actual,current_measurements,contract.baseline)
    accepted=bool(electrical['accepted'] and all(r['source_kw']>=-policy['source_export_deadband_kw'] for r in current_measurements))
    expected=dict(accepted=accepted,before=export_metrics(measurements),
        after=export_metrics(current_measurements) if electrical['delivery_pass'] else None,
        curtailed_kwh=profiles['energy']['pv_kwh']-current_profiles['energy']['pv_kwh'],
        converged_steps=electrical['converged_steps'],electrical_pass=electrical['accepted'],
        loads_unchanged=all(a['p_load_kw']==b['p_load_kw'] and a['q_load_kvar']==b['q_load_kvar']
            for a,b in zip(profiles['channels'],current_profiles['channels'])))
    for key,value in expected.items():
        if entry[key]!=value:raise ValueError('Downstream outcome differs from native evidence: '+key)


def run(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);frozen=protocol(root)
    if (root/'protocol.json').exists():
        if json.loads((root/'protocol.json').read_text())!=frozen:raise ValueError('Frozen study protocol differs')
    else:atomic_json(root/'protocol.json',frozen)
    checks=[];downstream=[];new_ac=0
    for task in frozen['tasks']:
        source=Path(task['source']);name=task['id']
        if task['origin']=='new_predeclared_task' and not (source/'manifest.json').exists():
            result=run_scenario_design(task['model'],task['contract'],source,
                context=dict(study_protocol='Two additional network-conditioned export tasks; structured input, no LLM.'))
            new_ac+=result['solver_accounting']['total_ac_calls']
        validate_source(task,source)
        result=read_scenario_design(source);contract=ScenarioDesignPlan.model_validate_json((source/'contract.json').read_text())
        audit=root/'case_cards'/name;audit.mkdir(parents=True,exist_ok=True)
        card=build_case_card(source,result,delivery_helpers='research_case' in result)
        card['artifact_base_directory']=str(source.resolve())
        card['audit_note']='Derived audit card; artifact paths resolve against artifact_base_directory. The source is unchanged.'
        atomic_json(audit/'research_case.json',card)
        before_hash=file_digest(source/'manifest.json')
        feeder=load_model(source/'feeder.json')
        for arm,profile_name,measurement_name in [('reference','baseline_profiles.json','candidates/000.jsonl.gz'),
                ('designed','selected/profiles.json','selected/measurements.jsonl')]:
            profiles=json.loads((source/profile_name).read_text());measurements=_read_measurements(source/measurement_name)
            electrical=evaluate_daily(profiles,measurements,contract.baseline)
            if not electrical['delivery_pass']:raise ValueError('Source arm is not a verified numerical day')
            goals=assess_goals(profiles,measurements,contract)
            checks.append(dict(case=name,network=task['network'],arm=arm,origin=task['origin'],
                goals_pass=goals['goals_pass'],passed_targets=sum(g['passed'] for g in goals['goals']),
                total_targets=len(goals['goals']),electrical_pass=electrical['accepted'],
                accepted=bool(electrical['accepted'] and goals['goals_pass']),
                goals=goals['goals'],source_manifest_sha256=before_hash))
            output=root/'downstream'/name/arm
            if (output/'summary.json').exists():
                entry=json.loads((output/'summary.json').read_text())
                if entry['source_manifest_sha256']!=before_hash:raise ValueError('Cached study source changed')
            else:
                controlled=profiles;current=measurements
                with SolverMeter() as meter,solver_phase('external_export_limiting_pv_study'):
                    for iteration in range(frozen['external_study']['max_ac_feedback_passes']):
                        controlled=curtail_existing_pv(controlled,current,frozen['external_study']['import_margin_kw'],
                            frozen['external_study']['source_export_deadband_kw'])
                        current,assessment=_solve(feeder,controlled,contract.baseline,output/f'pass_{iteration+1}')
                        if not assessment['delivery_pass'] or all(r['source_kw']>=-frozen['external_study']['source_export_deadband_kw'] for r in current):break
                import shutil
                output.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source/'feeder.json',output/'feeder.json')
                atomic_json(output/'study_settings.json',frozen['external_study'])
                entry=dict(case=name,network=task['network'],arm=arm,source_manifest_sha256=before_hash,
                    accepted=bool(assessment['accepted'] and all(r['source_kw']>=-frozen['external_study']['source_export_deadband_kw'] for r in current)),
                    before=export_metrics(measurements),after=export_metrics(current) if assessment['delivery_pass'] else None,
                    curtailed_kwh=profiles['energy']['pv_kwh']-controlled['energy']['pv_kwh'],
                    passes=iteration+1,converged_steps=assessment['converged_steps'],
                    electrical_pass=assessment['accepted'],solver_accounting=meter.snapshot(),
                    model_unchanged=file_digest(output/'feeder.json')==file_digest(source/'feeder.json'),
                    loads_unchanged=all(a['p_load_kw']==b['p_load_kw'] and a['q_load_kvar']==b['q_load_kvar'] for a,b in zip(profiles['channels'],controlled['channels'])))
                atomic_json(output/'summary.json',entry)
                files={str(p.relative_to(output)):file_digest(p) for p in output.rglob('*') if p.is_file()}
                atomic_json(output/'manifest.json',dict(files=files))
            # Cached and fresh study records both retain verifiable native evidence.
            m=json.loads((output/'manifest.json').read_text())
            for filename,sha in m['files'].items():
                path=(output/filename).resolve()
                if not path.is_relative_to(output.resolve()) or file_digest(path)!=sha:raise ValueError('Downstream evidence changed')
            verify_downstream_values(output,entry,profiles,measurements,contract,frozen['external_study'])
            downstream.append(entry)
            atomic_json(root/'results.json',dict(synthesis=checks,downstream=downstream))
            print(json.dumps(dict(case=name,arm=arm,targets=goals['goals_pass'],downstream=entry['accepted'],
                export_before=entry['before']['export_hours'],curtailed_kwh=entry['curtailed_kwh'])),flush=True)
        if before_hash!=file_digest(source/'manifest.json'):raise ValueError('Source artifact was modified')
        read_scenario_design(source)
    for filename,records in [('synthesis.csv',[{k:v for k,v in r.items() if k!='goals'} for r in checks]),
        ('downstream.csv',[dict(case=r['case'],network=r['network'],arm=r['arm'],accepted=r['accepted'],
            initial_export_hours=r['before']['export_hours'],initial_export_kwh=r['before']['export_kwh'],
            final_export_hours=r['after']['export_hours'] if r['after'] else None,
            final_export_kwh=r['after']['export_kwh'] if r['after'] else None,
            curtailed_kwh=r['curtailed_kwh'],passes=r['passes'],ac_calls=r['solver_accounting']['total_ac_calls']) for r in downstream])]:
        with (root/filename).open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    totals=dict(cases=len(frozen['tasks']),networks=len({r['network'] for r in frozen['tasks']}),
        reference_accepted=sum(r['accepted'] for r in checks if r['arm']=='reference'),
        designed_accepted=sum(r['accepted'] for r in checks if r['arm']=='designed'),
        downstream_accepted=sum(r['accepted'] for r in downstream),downstream_runs=len(downstream),
        downstream_ac_calls=sum(r['solver_accounting']['total_ac_calls'] for r in downstream),
        new_synthesis_ac_calls=sum(read_scenario_design(t['source'])['solver_accounting']['total_ac_calls']
            for t in frozen['tasks'] if t['origin']=='new_predeclared_task'))
    atomic_json(root/'totals.json',totals);print(json.dumps(totals),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=Path('experiments/complete_research_cases_20261015'))
    run(parser.parse_args().output)
