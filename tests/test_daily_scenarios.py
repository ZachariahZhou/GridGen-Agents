"""Daily scenario contract and real isolated OpenDSS integration."""
import json
from datetime import datetime

import pytest

from feeder_agents.schemas import Bus, Feeder, Line, Load, PhasePower
from feeder_agents.timeseries_schema import DailyScenarioPlan
from feeder_agents.timeseries_profiles import build_profiles


def feeder():
    return Feeder(seed=3, voltage_kv=10, frequency_hz=50, total_kw=90,
        phase_mode='unbalanced', buses=[Bus(id='source', x_km=0, y_km=0),
            Bus(id='end', x_km=1, y_km=0)],
        lines=[Line(id='branch', bus1='source', bus2='end', length_km=1,
            conductor='research_small')], loads=[Load(id='house', bus='end',
            kw=90, kvar=9, pv_kw=12, contract_kva=130, category='residential',
            phase_powers=[PhasePower(phase=1, kw=60, kvar=0, pv_kw=8),
                          PhasePower(phase=3, kw=30, kvar=9, pv_kw=4)], phases=[1,3])],
        assumptions=[])


def plan(**overrides):
    return DailyScenarioPlan.model_validate(dict(date='2026-07-15', timezone='Asia/Shanghai',
        profile_source='research_prior', load_reference='individual_peak',
        pv_reference='saved_kw_as_nameplate') | overrides)


def test_contract_requires_scaling_and_rejects_non_96_day():
    with pytest.raises(ValueError):
        DailyScenarioPlan.model_validate({'date': '2026-07-15'})
    with pytest.raises(ValueError):
        plan(interval_minutes=30)
    with pytest.raises(ValueError):
        plan(date='2026-03-29', timezone='Europe/Berlin')


def test_phase_profiles_time_energy_and_reproducibility():
    f=feeder(); before=f.model_dump()
    p=build_profiles(f, plan())
    assert p == build_profiles(f, plan())
    assert f.model_dump() == before
    assert len(p['timestamps']) == 96
    assert p['timestamps'][0].endswith('00:00:00+08:00')
    assert p['timestamps'][-1].endswith('23:45:00+08:00')
    assert (datetime.fromisoformat(p['timestamps'][1])-datetime.fromisoformat(p['timestamps'][0])).total_seconds()==900
    assert {c['element_id'] for c in p['channels']} == {'house_p1','house_p3'}
    for c in p['channels']:
        assert len(c['p_load_kw'])==len(c['q_load_kvar'])==len(c['p_pv_kw'])==96
        assert max(c['p_load_kw']) == pytest.approx(c['base_kw'])
        assert min(c['p_pv_kw']) == 0
        assert max(c['p_pv_kw']) <= c['pv_capacity_kw']
    assert p['channels'][0]['q_load_kvar'] == [0]*96
    assert p['energy']['load_kwh'] == pytest.approx(sum(sum(c['p_load_kw']) for c in p['channels'])*.25)


def test_real_daily_solve_reads_back_all_intervals_and_preserves_model(tmp_path):
    from feeder_agents.timeseries_workflow import run_daily_scenario, read_daily_result
    from feeder_agents.solver_accounting import SolverMeter
    model=tmp_path/'feeder.json'; model.write_text(feeder().model_dump_json())
    original=model.read_bytes()
    with SolverMeter() as meter:
        result=run_daily_scenario(model,plan(),tmp_path/'daily')
    assert model.read_bytes()==original
    assert result['completed_steps']==result['converged_steps']==96
    assert result['accepted']
    assert meter.snapshot()['total_ac_calls']==96
    profiles=json.loads((tmp_path/'daily/profiles.json').read_text())
    steps=[json.loads(x) for x in (tmp_path/'daily/measurements.jsonl').read_text().splitlines()]
    for i,s in enumerate(steps):
        assert s['index']==i and s['timestamp']==profiles['timestamps'][i]
        assert s['solver_hour']==pytest.approx((i+1)*.25)
        for c in profiles['channels']:
            assert s['load_element_kw'][c['element_id']] == pytest.approx(c['p_load_kw'][i],abs=2e-4)
            assert s['load_element_kvar'][c['element_id']] == pytest.approx(c['q_load_kvar'][i],abs=2e-4)
            assert s['generation_element_kw']['pv_'+c['element_id']] == pytest.approx(c['p_pv_kw'][i],abs=2e-4)
    assert read_daily_result(tmp_path/'daily')['accepted']
    # An independent Compile of the exported batch must reach the same final
    # interval as the streaming native worker, including nonconstant Q/PV.
    from feeder_agents.simulation import simulate
    replay=simulate(tmp_path/'daily/opendss/RunDaily.dss')
    assert replay['load_element_kw']==pytest.approx(steps[-1]['load_element_kw'],abs=2e-4)
    assert replay['load_element_kvar']==pytest.approx(steps[-1]['load_element_kvar'],abs=2e-4)
    (tmp_path/'daily/profiles.json').write_text('{}')
    with pytest.raises(ValueError,match='integrity'):
        read_daily_result(tmp_path/'daily')


def test_existing_pv_cannot_silently_disappear():
    with pytest.raises(ValueError,match='silently remove'):
        build_profiles(feeder(),plan(pv_reference='no_pv'))


def test_failed_intervals_retained_and_stress_does_not_excuse_misapplied_power():
    from feeder_agents.timeseries_evaluation import evaluate_daily
    p=build_profiles(feeder(),plan())
    r=evaluate_daily(p,[dict(index=0,timestamp=p['timestamps'][0],converged=False,error='test failure')],plan(purpose='stress_test'))
    assert not r['accepted'] and len(r['rows'])==96
    assert r['failed_intervals']==list(range(96))


def test_time_scope_is_specific_to_daily_tool():
    from feeder_agents.request_contract import request_guard
    request='Generate a one-day time series with 96 points at 15-minute resolution.'
    assert request_guard(request)['status']=='unsupported'
    assert request_guard(request,allow_daily=True) is None
    assert request_guard('Generate an 8760-hour time series',allow_daily=True)['status']=='unsupported'


def test_language_compiler_does_not_drop_unsupported_horizon():
    from feeder_agents.timeseries_language import compile_daily_request
    class NeverCalled:
        def with_structured_output(self,*args,**kwargs):
            raise AssertionError('Known unsupported horizon should be rejected without an LLM')
    result=compile_daily_request('Generate 7 days of time series at 15-minute resolution',model=NeverCalled())
    assert result['status']=='unsupported'


def test_daily_result_recomputes_acceptance(tmp_path):
    from feeder_agents.timeseries_workflow import run_daily_scenario,read_daily_result
    from feeder_agents.artifacts import file_digest
    model=tmp_path/'feeder.json';model.write_text(feeder().model_dump_json())
    run_daily_scenario(model,plan(),tmp_path/'out')
    summary=tmp_path/'out/summary.json';payload=json.loads(summary.read_text());payload['converged_steps']=95
    summary.write_text(json.dumps(payload))
    manifest=tmp_path/'out/manifest.json';payload=json.loads(manifest.read_text());payload['files']['summary.json']=file_digest(summary)
    manifest.write_text(json.dumps(payload))
    with pytest.raises(ValueError,match='acceptance'):
        read_daily_result(tmp_path/'out')


def test_public_profile_library_preserves_source_and_distinct_conditions():
    p=build_profiles(feeder(),plan(profile_source='simbench'))
    cloudy=build_profiles(feeder(),plan(profile_source='simbench',condition='cloudy'))
    assert p['provenance']['revision']=='876e7a7be470258cefa524a36eeb08293008b5dc'
    assert p['energy']['pv_kwh']>cloudy['energy']['pv_kwh']>0
    assert p['energy']['load_kwh']==cloudy['energy']['load_kwh']
    assert len(p['provenance']['sources']['LoadProfile.csv']['sha256'])==64


def test_daily_outer_tool_preserves_complete_source(tmp_path,monkeypatch):
    from test_m98_agent_boundary import CallModel,invoke
    import feeder_agents.timeseries_language as language
    captured=[]
    monkeypatch.setattr(language,'saved_daily_parent',lambda *a,**k:(tmp_path/'feeder.json',{'artifact_kind':'experiment'}))
    def capture(request,*a,**k):
        captured.append(request);return dict(status='needs_clarification',questions=['Date?'])
    monkeypatch.setattr(language,'design_daily_from_request',capture)
    source='Generate a one-day time series at 15-minute resolution on the saved rural feeder. Preserve all equipment.'
    invoke(tmp_path,source,CallModel(call_name='design_daily_scenario',call_args=dict(
        request='Generate a static feeder and replace equipment',parent_id='rural',scenario_id='daily')))
    assert captured==[source]


def test_balanced_no_pv_model(tmp_path):
    from feeder_agents.timeseries_workflow import run_daily_scenario
    f=feeder();f.phase_mode='balanced';f.loads[0].pv_kw=0;f.loads[0].phase_powers=[]
    path=tmp_path/'base.json';path.write_text(f.model_dump_json())
    result=run_daily_scenario(path,plan(pv_reference='no_pv'),tmp_path/'daily')
    assert result['accepted'] and result['measured_energy']['pv_kwh']==0


@pytest.mark.parametrize('change',['archive','plan','measurement_escape'])
def test_daily_bundle_cannot_accept_changed_contract_or_external_readback(tmp_path,change):
    from feeder_agents.timeseries_workflow import run_daily_scenario,read_daily_result
    from feeder_agents.artifacts import file_digest
    path=tmp_path/'base.json';path.write_text(feeder().model_dump_json())
    out=tmp_path/'daily';run_daily_scenario(path,plan(),out)
    manifest=json.loads((out/'manifest.json').read_text())
    if change=='archive':(out/'daily_scenario.zip').write_text('not an archive')
    elif change=='plan':
        value=json.loads((out/'plan.json').read_text());value['date']='2026-07-16';value['load_scale']=1.2
        (out/'plan.json').write_text(json.dumps(value));manifest['files']['plan.json']=file_digest(out/'plan.json')
    else:
        p=out/'measurements.jsonl';external=tmp_path/'outside.jsonl';p.rename(external);p.symlink_to(external)
        manifest['files'].pop('measurements.jsonl')
    (out/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError):read_daily_result(out)


def test_base_multiplier_preserves_source_reactive_magnitude():
    from pathlib import Path
    from feeder_agents import timeseries_profiles
    p=build_profiles(feeder(),plan(profile_source='simbench',reactive_mode='source_shape',
        load_reference='base_multiplier',diversity=0))
    library=json.loads((Path(timeseries_profiles.__file__).parent/'data/daily_simbench_profiles.json').read_text())
    channel=p['channels'][1]
    q=library['days']['2016-07-15']['loads'][channel['profile_id']]['q']
    assert channel['q_load_kvar']==pytest.approx([x*channel['base_kvar'] for x in q])


def test_explicit_reference_meanings_override_invalid_model_guess():
    from feeder_agents.timeseries_language import compile_daily_request
    request=('Use SimBench on 2026-07-15 in Asia/Shanghai. '
        'Treat saved load kW as individual daily peaks and saved PV kW as installed nameplate. '
        'Use seed=103, load_scale=1.2 and pv_scale=0.7.')
    class WrongReferenceModel:
        def with_structured_output(self,*args,**kwargs):return self
        def invoke(self,prompt):return dict(plan=plan(pv_reference='no_pv').model_dump(mode='json'))
    result=compile_daily_request(request,model=WrongReferenceModel())
    assert result['status']=='ready'
    assert result['plan']['pv_reference']=='saved_kw_as_nameplate'
    assert result['plan']['profile_source']=='simbench'
    assert result['plan']['load_scale']==1.2 and result['plan']['pv_scale']==.7 and result['plan']['seed']==103
