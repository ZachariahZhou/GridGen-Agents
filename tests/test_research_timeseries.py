"""Research goals must constrain delivered curves and measured electrical behavior."""
import json
import numpy as np
import pytest

from test_daily_scenarios import feeder, plan
from feeder_agents.timeseries_profiles import build_profiles
from feeder_agents.scenario_design import ScenarioDesignPlan, transform_profiles, assess_goals, run_scenario_design, read_scenario_design


def design(**kw):
    return ScenarioDesignPlan.model_validate(dict(baseline=plan().model_dump(mode='json'),
        goals=[dict(id='evening',metric='peak_load_hour',lower=19,upper=21)],
        controls=[dict(id='evening_load',kind='load_window',start_hour=19,end_hour=21)],
        max_evaluations=12)|kw)


def test_contract_rejects_contradictions_and_ambiguous_bounds():
    with pytest.raises(ValueError,match='lower'):
        design(goals=[dict(id='bad',metric='source_power_kw',lower=4,upper=-2)])
    with pytest.raises(ValueError,match='conflict'):
        design(goals=[dict(id='a',metric='load_energy_kwh',lower=100),
                      dict(id='b',metric='load_energy_kwh',upper=90)])
    with pytest.raises(ValueError):
        design(controls=[dict(id='x',kind='load_window',lower=.2,upper=1)])


def test_bounded_edits_preserve_customer_energy_and_phase_allocation():
    base=build_profiles(feeder(),plan()); before=json.dumps(base,sort_keys=True)
    out=transform_profiles(base,design(),[.65])
    assert json.dumps(base,sort_keys=True)==before
    for a,b in zip(base['channels'],out['channels']):
        assert sum(b['p_load_kw'])==pytest.approx(sum(a['p_load_kw']))
        assert max(b['p_load_kw'])<=a['base_kw']+1e-8
        assert b['p_pv_kw']==a['p_pv_kw']
        assert b['phases']==a['phases']
        assert np.array(b['q_load_kvar'])==pytest.approx(np.array(b['p_load_kw'])*a['base_kvar']/a['base_kw'])
    assert np.array(out['channels'][0]['p_load_kw'])==pytest.approx(2*np.array(out['channels'][1]['p_load_kw']))
    with pytest.raises(ValueError,match='bounds'):
        transform_profiles(base,design(),[2])


def test_voltage_target_reads_selected_bus_and_missing_data_cannot_pass():
    p=build_profiles(feeder(),plan())
    contract=design(goals=[dict(id='v',metric='bus_voltage_pu',element_id='end',phase=1,
        lower=.98,upper=1.01,aggregation='min')])
    measures=[dict(bus_phase_voltage_pu={'end':{'1':.99,'3':.96}}) for _ in range(96)]
    assert assess_goals(p,measures,contract)['goals_pass']
    measures[0]['bus_phase_voltage_pu']={}
    assert not assess_goals(p,measures,contract)['goals_pass']


def test_real_search_changes_curves_and_replay_is_verified(tmp_path):
    model=tmp_path/'feeder.json';model.write_text(feeder().model_dump_json())
    original=model.read_bytes()
    result=run_scenario_design(model,design(goals=[dict(id='peak',metric='peak_load_hour',lower=17,upper=18)],
        controls=[dict(id='shift_peak',kind='load_window',start_hour=17,end_hour=18.25)]),tmp_path/'design')
    assert result['accepted'],result
    assert not result['baseline_goals_pass']
    assert result['converged_steps']==96
    assert result['solver_accounting']['total_ac_calls']==96*(result['evaluations']+1)
    assert model.read_bytes()==original
    assert read_scenario_design(tmp_path/'design')['accepted']
    # Even rehashing a changed summary cannot override numerical acceptance.
    from feeder_agents.artifacts import file_digest
    sp=tmp_path/'design/summary.json';s=json.loads(sp.read_text());s['accepted']=False;sp.write_text(json.dumps(s))
    mp=tmp_path/'design/manifest.json';m=json.loads(mp.read_text());m['files']['summary.json']=file_digest(sp);mp.write_text(json.dumps(m))
    with pytest.raises(ValueError,match='acceptance'):
        read_scenario_design(tmp_path/'design')


def test_clock_hour_is_not_a_point_count():
    from feeder_agents.timeseries_language import daily_scope_issues
    assert daily_scope_issues('\u4e00\u592996\u70b9\uff0c\u6bcf15\u5206\u949f\uff0c19\u70b9\u523021\u70b9\u51fa\u73b0\u665a\u9ad8\u5cf0')==[]


def test_energy_conflict_stops_before_any_ac_and_pv_never_appears_at_night(tmp_path):
    from feeder_agents.solver_accounting import SolverMeter
    model=tmp_path/'feeder.json';model.write_text(feeder().model_dump_json())
    with SolverMeter() as meter:
        result=run_scenario_design(model,design(goals=[dict(id='energy',metric='load_energy_kwh',upper=1)]),tmp_path/'conflict')
    assert result['status']=='contract_conflict' and not result['accepted']
    assert read_scenario_design(tmp_path/'conflict')['status']=='contract_conflict'
    assert meter.snapshot()['total_ac_calls']==0
    base=build_profiles(feeder(),plan())
    task=design(controls=[dict(id='pv',kind='pv_window',start_hour=0,end_hour=24)])
    changed=transform_profiles(base,task,[1])
    for a,b in zip(base['channels'],changed['channels']):
        assert max(b['p_pv_kw'])<=a['pv_capacity_kw']
        assert all(v==0 for original,v in zip(a['p_pv_kw'],b['p_pv_kw']) if original==0)
        assert b['p_load_kw']==a['p_load_kw']


def test_reverse_duration_preserves_both_bounds_and_missing_power_is_not_zero():
    from feeder_agents.scenario_metrics import search_signals
    base=build_profiles(feeder(),plan())
    task=design(goals=[dict(id='export',metric='reverse_flow_hours',lower=1,upper=2,start_hour=10,end_hour=14)])
    measurements=[dict(source_kw=3.) for _ in range(96)]
    for i in range(40,46):measurements[i]['source_kw']=-1.
    a=assess_goals(base,measurements,task);assert a['goals_pass'] and a['goals'][0]['value']==1.5
    signal,lower,upper=search_signals(base,measurements,task,a)
    assert len(signal)==2 and np.all(signal>=lower) and np.all(signal<=upper)
    measurements[40]={}
    assert not assess_goals(base,measurements,task)['goals_pass']


def test_compiler_cannot_invent_wider_peak_permission():
    from feeder_agents.scenario_language import compile_scenario_request
    class InventingModel:
        def with_structured_output(self,*args,**kwargs):return self
        def invoke(self,prompt):return dict(plan=design(load_peak_limit_ratio=2).model_dump(mode='json'))
    result=compile_scenario_request('Shift the peak to 19:00-21:00; preserve daily load energy.',model=InventingModel())
    assert result['status']=='contract_conflict'


def test_new_scenario_tool_keeps_original_request(tmp_path,monkeypatch):
    from test_m98_agent_boundary import invoke,CallModel
    import feeder_agents.timeseries_language as daily
    import feeder_agents.scenario_language as scenario
    seen=[]
    monkeypatch.setattr(daily,'saved_daily_parent',lambda *a,**k:(tmp_path/'feeder.json',{'artifact_kind':'daily_scenario'}))
    monkeypatch.setattr(scenario,'design_scenario_from_request',lambda request,*a,**k:seen.append(request) or {'status':'needs_clarification'})
    request='Design a one-day 96-point scenario; preserve daily load energy. Do not change PV.'
    invoke(tmp_path,request,CallModel(call_name='design_research_scenario',call_args=dict(
        request='Change all PV freely',parent_id='base',scenario_id='out')))
    assert seen==[request]


def test_base_multiplier_peak_cap_is_measured_reference_peak():
    base=build_profiles(feeder(),plan(profile_source='simbench',load_reference='base_multiplier'))
    contract=design(baseline=plan(profile_source='simbench',load_reference='base_multiplier').model_dump(mode='json'),
        preserve_load_energy=False,controls=[dict(id='all',kind='load_window',start_hour=0,end_hour=24)])
    changed=transform_profiles(base,contract,[1])
    for a,b in zip(base['channels'],changed['channels']):
        assert max(b['p_load_kw'])<=max(a['p_load_kw'])+1e-8


@pytest.mark.parametrize('change,source',[
    ({'purpose':'stress_test'},'Normal operation: all voltages must remain 0.95-1.05 pu; preserve daily load energy.'),
    ({'pv_scale':0},'Do not change PV; preserve daily load energy.'),
])
def test_compiler_cannot_hide_failure_by_changing_baseline(change,source):
    from feeder_agents.scenario_language import compile_scenario_request
    class InventingModel:
        def with_structured_output(self,*args,**kwargs):return self
        def invoke(self,prompt):return dict(plan=design(baseline=plan(**change).model_dump(mode='json')).model_dump(mode='json'))
    assert compile_scenario_request(source,model=InventingModel())['status']=='contract_conflict'


def test_energy_restoration_uses_a_smooth_transition():
    base=build_profiles(feeder(),plan())
    for c in base['channels']:
        c['p_load_kw']=[c['base_kw']*.5]*96;c['q_load_kvar']=[c['base_kvar']*.5]*96
    contract=design(load_peak_limit_ratio=2,
        controls=[dict(id='dip',kind='load_window',start_hour=10,end_hour=14,transition_hours=2)])
    out=transform_profiles(base,contract,[-.8])
    # Restoration must fade into the editing transition instead of switching off abruptly at its edge.
    for a,b in zip(base['channels'],out['channels']):
        p=np.array(b['p_load_kw'])/a['base_kw']
        assert abs(p[33]-p[32])<.03


def test_source_numeric_operating_limits_override_compiler_relaxation():
    from feeder_agents.scenario_language import compile_scenario_request
    class RelaxingModel:
        def with_structured_output(self,*a,**k):return self
        def invoke(self,prompt):return dict(plan=design(baseline=plan(voltage_min_pu=.9,loading_limit=2).model_dump(mode='json')).model_dump(mode='json'))
    result=compile_scenario_request('Require all voltages 0.95-1.05 pu and loading <=1.',model=RelaxingModel())
    assert result['status']=='ready'
    assert result['plan']['baseline']['voltage_min_pu']==.95
    assert result['plan']['baseline']['loading_limit']==1


def test_zero_demand_channel_is_safe_under_energy_preservation():
    base=build_profiles(feeder(),plan())
    for c in base['channels']:
        c['p_load_kw']=[0.]*96;c['q_load_kvar']=[0.]*96;c['base_kw']=0;c['base_kvar']=0
    out=transform_profiles(base,design(),[.5])
    assert all(c['p_load_kw']==[0.]*96 for c in out['channels'])


def test_later_prohibition_does_not_erase_positive_source_reference():
    from feeder_agents.timeseries_language import explicit_daily_fields
    source='Use SimBench. Interpret saved load kW as individual daily peaks and saved PV kW as nameplate. Do not change PV.'
    assert explicit_daily_fields(source)['pv_reference']=='saved_kw_as_nameplate'
    assert explicit_daily_fields(source)['load_reference']=='individual_peak'


def test_language_schema_error_gets_one_bounded_repair_not_an_outer_loop():
    from feeder_agents.scenario_language import compile_scenario_request
    class RepairModel:
        def __init__(self):self.calls=0
        def with_structured_output(self,*a,**k):return self
        def invoke(self,prompt):
            self.calls+=1
            if self.calls==1:return dict(parsed=None,parsing_error=ValueError('Bad selector'),raw=None)
            return dict(parsed=dict(plan=design().model_dump(mode='json')),parsing_error=None,raw=None)
    model=RepairModel();result=compile_scenario_request('Shift the daily peak to 19:00-21:00.',model=model)
    assert result['status']=='ready' and model.calls==2
    assert len(result['compilation_attempts'])==2


def test_failed_research_compilation_returns_without_repeating_outer_model(tmp_path,monkeypatch):
    from test_m98_agent_boundary import invoke,CallModel
    import feeder_agents.timeseries_language as daily
    import feeder_agents.scenario_language as scenario
    monkeypatch.setattr(daily,'saved_daily_parent',lambda *a,**k:(tmp_path/'feeder.json',{'artifact_kind':'daily_scenario'}))
    monkeypatch.setattr(scenario,'design_scenario_from_request',lambda *a,**k:dict(
        status='compilation_failed',issues=['Contract compiler failed twice; no changes executed.'],retryable=False))
    result=invoke(tmp_path,'Design a one-day 96-point research scenario.',CallModel(
        call_name='design_research_scenario',call_args=dict(request='Design',parent_id='base',scenario_id='out'),fail_after_tool=True))
    assert 'no changes' in result['messages'][-1].content
