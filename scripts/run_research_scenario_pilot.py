"""Predeclared research requests on three existing feeders; no historical baseline reruns."""
import argparse
import json
from pathlib import Path
from feeder_agents.artifacts import atomic_json
from feeder_agents.scenario_design import run_scenario_design,read_scenario_design


def tasks():
    sources={
        'rural':'release/GridGen-Agents/docs/results/models/rural_37/feeder.json',
        'hierarchy':'release/GridGen-Agents/docs/results/models/urban_hierarchy_40/feeder.json',
        'urban':'deliverables/GridGen-Agents-paper-M102-20261012/models/language/construction_d03__r0/turn_0/feeder.json'}
    baseline=dict(date='2026-07-15',timezone='Asia/Shanghai',profile_source='simbench',
        load_reference='individual_peak',pv_reference='saved_kw_as_nameplate',seed=1)
    specs=[
        ('rural_evening_peak','rural',[dict(id='evening_peak',metric='peak_load_hour',lower=19,upper=21)],
            [dict(id='evening',kind='load_window',start_hour=19,end_hour=21)],{}),
        ('rural_midday_export','rural',[dict(id='export_duration',metric='reverse_flow_hours',start_hour=10,end_hour=14,lower=3,upper=4)],
            [dict(id='midday_load',kind='load_window',start_hour=10,end_hour=14)],{}),
        ('hierarchy_transformer','hierarchy',[dict(id='tx_evening',metric='transformer_loading',element_id='tx_2',
            start_hour=19,end_hour=21,lower=.8,upper=.85)],
            [dict(id='tx2_customers',kind='load_window',start_hour=19,end_hour=21,load_ids=[f'load_{i}' for i in range(9,18)])],{}),
        ('hierarchy_bus_voltage','hierarchy',[dict(id='voltage_band',metric='bus_voltage_pu',element_id='user_24',phase=1,
            aggregation='min',start_hour=19,end_hour=21,lower=.980,upper=.983)],
            [dict(id='tx3_customers',kind='load_window',start_hour=19,end_hour=21,load_ids=[f'load_{i}' for i in range(18,25)])],{}),
        ('urban_daily_energy','urban',[dict(id='daily_energy',metric='load_energy_kwh',lower=2650,upper=2700)],
            [dict(id='day_load',kind='load_window',start_hour=0,end_hour=24)],dict(preserve_load_energy=False)),
        ('urban_pv_energy','urban',[dict(id='pv_energy',metric='pv_energy_kwh',lower=180,upper=190)],
            [dict(id='solar_window',kind='pv_window',start_hour=6,end_hour=18)],{}),
        ('rural_correlation','rural',[dict(id='load_solar_correlation',metric='load_pv_correlation',lower=.05,upper=.25)],
            [dict(id='midday',kind='load_window',start_hour=10,end_hour=15),
             dict(id='evening',kind='load_window',start_hour=18,end_hour=21)],{}),
        ('rural_energy_and_ramp','rural',[dict(id='daily_energy',metric='load_energy_kwh',lower=4300,upper=4500),
            dict(id='ramp',metric='max_load_ramp_kw',upper=45)],
            [dict(id='day_load',kind='load_window',start_hour=0,end_hour=24)],dict(preserve_load_energy=False)),
    ]
    return [dict(id=name,model=sources[network],contract=dict(baseline=baseline,goals=goals,controls=controls,
        max_evaluations=24,search_seed=13,**extra)) for name,network,goals,controls,extra in specs]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=Path('experiments/research_scenarios_v2_20261014'))
    parser.add_argument('--only',nargs='*');args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    suite=tasks();protocol=args.output/'protocol.json'
    if protocol.exists():
        assert json.loads(protocol.read_text())==suite,'Refuse to overwrite an experimental protocol'
    else:atomic_json(protocol,suite)
    results=[]
    for t in suite:
        if args.only and t['id'] not in args.only:continue
        directory=args.output/t['id']
        result=read_scenario_design(directory) if (directory/'manifest.json').exists() else run_scenario_design(t['model'],t['contract'],directory)
        results.append(dict(id=t['id'],**result))
        print(json.dumps(dict(id=t['id'],accepted=result['accepted'],evaluations=result['evaluations'],goals=result['goals'])),flush=True)
    atomic_json(args.output/'pilot_results.json',results)


if __name__=='__main__':main()
