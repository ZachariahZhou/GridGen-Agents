"""Complete-case claims must remain tied to executable contract evidence."""
import json
from pathlib import Path

import pytest

from test_daily_scenarios import feeder
from test_research_timeseries import design
from feeder_agents.artifacts import atomic_json,file_digest
from feeder_agents.scenario_design import run_scenario_design,read_scenario_design


@pytest.fixture
def case(tmp_path):
    model=tmp_path/'feeder.json';model.write_text(feeder().model_dump_json())
    directory=tmp_path/'case'
    result=run_scenario_design(model,design(goals=[dict(id='peak',metric='peak_load_kw',upper=100)]),directory)
    return directory,result


def test_new_case_contains_requirement_evidence_without_inventing_language(case):
    directory,result=case
    assert (directory/'research_case.json').exists()
    card=json.loads((directory/'research_case.json').read_text())
    assert card['accepted_under_declared_contract'] is True
    assert card['intent']['entry']=='structured_contract'
    assert card['intent']['original_request'] is None
    assert card['model']['bus_count']==2
    checks={r['id']:r for r in card['requirements']}
    assert checks['load_energy_preserved']['passed']
    assert checks['research:peak']['observed']==pytest.approx(90)
    assert checks['model_unchanged']['passed']
    assert (directory/'requirements.csv').is_file()
    assert (directory/'reproduce_case.py').is_file()
    assert result['research_case']['accepted_under_declared_contract']


def test_rehashed_case_card_cannot_invent_a_met_requirement(case):
    directory,_=case
    assert (directory/'research_case.json').exists()
    card=json.loads((directory/'research_case.json').read_text());card['model']['bus_count']=223
    atomic_json(directory/'research_case.json',card)
    manifest=json.loads((directory/'manifest.json').read_text());manifest['files']['research_case.json']=file_digest(directory/'research_case.json')
    atomic_json(directory/'manifest.json',manifest)
    with pytest.raises(ValueError,match='case card'):read_scenario_design(directory)


def test_unmet_target_is_not_an_accepted_complete_case(tmp_path):
    model=tmp_path/'feeder.json';model.write_text(feeder().model_dump_json());directory=tmp_path/'case'
    contract=design(goals=[dict(id='impossible_peak',metric='peak_load_kw',lower=200)],max_evaluations=2)
    result=run_scenario_design(model,contract,directory)
    assert not result['accepted']
    assert (directory/'research_case.json').exists()
    card=json.loads((directory/'research_case.json').read_text())
    assert not card['accepted_under_declared_contract']
    assert any(not r['passed'] for r in card['requirements'] if r['required'])
    assert card['execution']['converged_steps']==96


def test_replay_cannot_modify_source_and_runs_a_fresh_solver(case,tmp_path):
    import feeder_agents.research_case_delivery as delivery
    directory,_=case
    before={str(p.relative_to(directory)):file_digest(p) for p in directory.rglob('*') if p.is_file()}
    with pytest.raises(ValueError,match='source'):delivery.replay_case(directory,directory/'overwritten')
    result=delivery.replay_case(directory,tmp_path/'replay')
    assert result['accepted'] and result['converged_steps']==96
    assert result['solver_accounting']['total_ac_calls']==96
    assert before=={str(p.relative_to(directory)):file_digest(p) for p in directory.rglob('*') if p.is_file()}


def test_legacy_artifact_can_omit_case_card(case):
    directory,_=case
    # Simulate the established manifest before this optional delivery extension.
    manifest=json.loads((directory/'manifest.json').read_text())
    for name in ['research_case.json','requirements.csv','RESEARCH_CASE.md','reproduce_case.py']:
        if name in manifest['files']:
            del manifest['files'][name];(directory/name).unlink()
    summary=json.loads((directory/'summary.json').read_text());summary.pop('research_case',None)
    atomic_json(directory/'summary.json',summary);manifest['files']['summary.json']=file_digest(directory/'summary.json')
    atomic_json(directory/'manifest.json',manifest)
    assert read_scenario_design(directory)['accepted']


def test_external_pv_rule_keeps_loads_and_never_invents_solar():
    import importlib.util
    spec=importlib.util.spec_from_file_location('case_study',Path(__file__).resolve().parents[1]/'scripts/run_complete_case_study.py')
    study=importlib.util.module_from_spec(spec);spec.loader.exec_module(study)
    from test_daily_scenarios import plan
    from feeder_agents.timeseries_profiles import build_profiles
    profiles=build_profiles(feeder(),plan());before=json.loads(json.dumps(profiles))
    measurements=[dict(source_kw=-4. if i==48 else 20.) for i in range(96)]
    edited=study.curtail_existing_pv(profiles,measurements,import_margin_kw=.5)
    assert profiles==before
    for a,b in zip(profiles['channels'],edited['channels']):
        assert a['p_load_kw']==b['p_load_kw'] and a['q_load_kvar']==b['q_load_kvar']
        assert all(0<=y<=x+1e-9 for x,y in zip(a['p_pv_kw'],b['p_pv_kw']))
        assert a['pv_capacity_kw']==b['pv_capacity_kw']
    reduction=sum(a['p_pv_kw'][48]-b['p_pv_kw'][48] for a,b in zip(profiles['channels'],edited['channels']))
    assert reduction==pytest.approx(4.5)


def _study_module():
    import importlib.util
    spec=importlib.util.spec_from_file_location('complete_case_study',Path(__file__).resolve().parents[1]/'scripts/run_complete_case_study.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def test_resumed_new_case_must_match_frozen_contract_and_model(case):
    directory,_=case;module=_study_module()
    task=dict(origin='new_predeclared_task',contract=json.loads((directory/'contract.json').read_text()),
        model_sha256=file_digest(directory/'feeder.json'))
    module.validate_source(task,directory)
    task['contract']['goals'][0]['upper']=89
    with pytest.raises(ValueError,match='contract'):module.validate_source(task,directory)
    task['contract']['goals'][0]['upper']=100;task['model_sha256']='wrong'
    with pytest.raises(ValueError,match='model'):module.validate_source(task,directory)


def test_resumed_downstream_must_match_frozen_policy(tmp_path):
    module=_study_module();atomic_json(tmp_path/'study_settings.json',dict(import_margin_kw=.5))
    module.validate_downstream_settings(tmp_path,dict(import_margin_kw=.5))
    with pytest.raises(ValueError,match='policy'):
        module.validate_downstream_settings(tmp_path,dict(import_margin_kw=13))
