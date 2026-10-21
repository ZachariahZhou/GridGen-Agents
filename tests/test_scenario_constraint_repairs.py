"""Constraint-aware redistribution must use existing permission, not loosen it."""
import json
from copy import deepcopy

import numpy as np
import pytest

from test_daily_scenarios import feeder, plan
from test_research_timeseries import design
from feeder_agents.scenario_curves import transform_profiles, LEGACY_CURVE_ALGORITHM
from feeder_agents.timeseries_profiles import build_profiles


def task(ramp=5, **overrides):
    return design(goals=[dict(id='ramp',metric='max_load_ramp_kw',upper=ramp),
        dict(id='peak',metric='peak_load_kw',upper=90)],
        controls=[dict(id='dip',kind='load_window',start_hour=10,end_hour=14,transition_hours=2)],**overrides)


def test_same_contract_can_redistribute_energy_without_violating_ramp():
    base=build_profiles(feeder(),plan());before=deepcopy(base);contract=task()
    prior=transform_profiles(base,contract,[-.9],algorithm=LEGACY_CURVE_ALGORITHM)
    diag={};actual=transform_profiles(base,contract,[-.9],diagnostics=diag)
    aggregate=lambda profiles: np.sum([c['p_load_kw'] for c in profiles['channels']],axis=0)
    assert np.max(np.abs(np.diff(aggregate(prior))))>10
    assert np.max(np.abs(np.diff(aggregate(actual))))<=5+1e-7
    assert aggregate(actual).max()<=90+1e-7
    assert diag['status']=='projected' and base==before
    for original,old,new in zip(base['channels'],prior['channels'],actual['channels']):
        assert new['p_load_kw'][40:56]==old['p_load_kw'][40:56]
        assert sum(new['p_load_kw'])==pytest.approx(sum(original['p_load_kw']),abs=1e-7)
        assert max(new['p_load_kw'])<=max(original['p_load_kw'])+1e-7
        assert new['p_pv_kw']==original['p_pv_kw']
        assert new['q_load_kvar']==pytest.approx(np.array(new['p_load_kw'])*original['base_kvar']/original['base_kw'])
    assert np.array(actual['channels'][0]['p_load_kw'])==pytest.approx(2*np.array(actual['channels'][1]['p_load_kw']))


def test_infeasible_projection_keeps_original_candidate_and_reports_local_scope():
    base=build_profiles(feeder(),plan());contract=task(ramp=0)
    diag={};out=transform_profiles(base,contract,[-.9],diagnostics=diag)
    assert out==transform_profiles(base,contract,[-.9],algorithm=LEGACY_CURVE_ALGORITHM)
    assert diag['status']=='projection_infeasible'
    assert 'not the full research task' in diag['scope']


def test_projection_does_not_modify_unselected_customers_or_inactive_controls():
    from feeder_agents.scenario_projection import project_redistribution
    from feeder_agents.scenario_curves import _mask
    base=build_profiles(feeder(),plan())
    other=deepcopy(base['channels'][1]);other['load_id']='other';other['element_id']='other_p3'
    base['channels'].append(other)
    contract=task();contract.controls[0].load_ids=['house']
    out=transform_profiles(base,contract,[-.9])
    assert out['channels'][-1]==other
    # A forbidden PV-only action cannot activate load redistribution.
    contract.controls[0].kind='pv_window';diag={}
    before=transform_profiles(base,contract,[-.9],algorithm=LEGACY_CURVE_ALGORITHM)
    after,diag=project_redistribution(base,before,contract,[-.9],[_mask(contract.controls[0])])
    assert after==before
    assert diag['status'] in ('already_satisfied','no_free_redistribution_intervals')


def bound_diagnosis():
    from feeder_agents.scenario_diagnostics import diagnose_scenario
    contract=design(goals=[dict(id='tx_evening',metric='transformer_loading',element_id='tx_2',lower=.8,upper=.85)])
    goal=dict(id='tx_evening',metric='transformer_loading',value=.7624656187478205,passed=False)
    summary=dict(accepted=False,selected_parameters=[1.],goals=[goal])
    return diagnose_scenario(contract,summary,[dict(goals=[goal])])


def test_peak_permission_failure_has_measured_actionable_diagnosis():
    diagnosis=bound_diagnosis()
    assert diagnosis['classification']=='observed_control_bound'
    assert diagnosis['infeasibility_proven'] is False
    assert diagnosis['goals'][0]['best_observed']==pytest.approx(.7624656187478205)
    assert diagnosis['goals'][0]['required_lower']==.8
    assert diagnosis['permission_change_required'] is False
    assert diagnosis['suggested_action_requires_permission'] is True
    assert 'explicit' in diagnosis['suggested_next_step']


@pytest.mark.parametrize('kind,value',[('load_window',0.),('pv_window',1.)])
def test_zero_or_pv_bound_is_not_a_load_permission_diagnosis(kind,value):
    from feeder_agents.scenario_diagnostics import diagnose_scenario
    contract=design(goals=[dict(id='tx',metric='transformer_loading',lower=.8)])
    contract.controls[0].kind=kind;contract.controls[0].lower=0
    diag=diagnose_scenario(contract,dict(accepted=False,selected_parameters=[value],
        goals=[dict(id='tx',passed=False,value=.7)]),[])
    assert diag['classification']=='targets_unmet_within_search'
    assert not diag['permission_change_required'] and not diag['suggested_action_requires_permission']


def test_saved_projection_validates_without_optimizer_and_rejects_permission_changes(monkeypatch):
    from feeder_agents.scenario_projection import validate_redistribution
    from feeder_agents.scenario_curves import _mask
    import scipy.optimize
    base=build_profiles(feeder(),plan());contract=task();diag={}
    preferred=transform_profiles(base,contract,[-.9],algorithm=LEGACY_CURVE_ALGORITHM)
    actual=transform_profiles(base,contract,[-.9],diagnostics=diag)
    monkeypatch.setattr(scipy.optimize,'linprog',lambda *a,**k:pytest.fail('Artifact validation must not optimize'))
    validate=lambda profiles:validate_redistribution(base,preferred,profiles,contract,[-.9],[_mask(contract.controls[0])],diag)
    validate(actual)
    bad=deepcopy(actual);bad['channels'][0]['p_pv_kw'][0]=1
    with pytest.raises(ValueError,match='protected'):validate(bad)
    bad=deepcopy(actual);bad['channels'][0]['p_load_kw'][40]+=.01
    with pytest.raises(ValueError,match='fixed-window'):validate(bad)
    bad=deepcopy(actual);bad['channels'][0]['p_load_kw'][0]+=.1
    with pytest.raises(ValueError,match='daily energy'):validate(bad)


def test_projected_real_artifact_remains_readable_if_optimizer_is_unavailable(tmp_path,monkeypatch):
    from feeder_agents.scenario_design import run_scenario_design,read_scenario_design
    import scipy.optimize
    source=tmp_path/'feeder.json';source.write_text(feeder().model_dump_json());directory=tmp_path/'result'
    payload=task().model_dump(mode='json')
    payload['goals'].append(dict(id='midday_energy',metric='load_energy_kwh',upper=40,start_hour=10,end_hour=14))
    result=run_scenario_design(source,payload,directory)
    assert result['accepted'] and result['selected_curve_diagnostics']['status']=='projected'
    monkeypatch.setattr(scipy.optimize,'linprog',lambda *a,**k:pytest.fail('Artifact validation must not optimize'))
    assert read_scenario_design(directory)['accepted']


def test_unmet_agent_reply_contains_measurements_and_permission_guidance(tmp_path,monkeypatch):
    from test_m98_agent_boundary import invoke,CallModel
    import feeder_agents.timeseries_language as daily
    import feeder_agents.scenario_language as scenario
    monkeypatch.setattr(daily,'saved_daily_parent',lambda *a,**k:(tmp_path/'feeder.json',{'artifact_kind':'daily_scenario'}))
    monkeypatch.setattr(scenario,'design_scenario_from_request',lambda *a,**k:dict(
        status='target_not_met',accepted=False,diagnosis=bound_diagnosis()))
    result=invoke(tmp_path,'Design a one-day 96-point research scenario.',CallModel(
        call_name='design_research_scenario',call_args=dict(request='Design',parent_id='base',scenario_id='out'),fail_after_tool=True))
    reply=result['messages'][-1].content
    assert '0.76246562' in reply and '[0.8, 0.85]' in reply
    assert 'explicit load_peak_limit_ratio amendment' in reply
    assert 'did not prove' in reply


def test_legacy_artifact_without_curve_version_remains_readable(tmp_path):
    from feeder_agents.scenario_design import run_scenario_design,read_scenario_design
    from feeder_agents.artifacts import atomic_json,file_digest
    source=tmp_path/'feeder.json';source.write_text(feeder().model_dump_json())
    directory=tmp_path/'result'
    run_scenario_design(source,design(goals=[dict(id='peak',metric='peak_load_kw',upper=100)]),directory)
    summary=json.loads((directory/'summary.json').read_text());summary.pop('curve_algorithm')
    atomic_json(directory/'summary.json',summary)
    manifest=json.loads((directory/'manifest.json').read_text());manifest['files']['summary.json']=file_digest(directory/'summary.json')
    atomic_json(directory/'manifest.json',manifest)
    assert read_scenario_design(directory)['accepted']
