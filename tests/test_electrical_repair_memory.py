import pytest
from feeder_agents.hierarchy import HierarchicalSpec,generate_hierarchy
from feeder_agents.electrical_memory import electrical_context,metric_effects,similar_context


def assessment(metric='max_transformer_loading_ratio',actual=1.8,threshold=1.):
    return dict(valid=True,constraints=[dict(metric=metric,operator='le',actual=actual,threshold=threshold,deficit=max(0,actual-threshold)/threshold)],score=max(0,actual-threshold)/threshold)


def test_context_transfer_changes_size_but_not_electrical_domain():
    s=HierarchicalSpec(users=12,transformer_count=2,total_kw=48)
    t=HierarchicalSpec(users=18,transformer_count=3,total_kw=72)
    a=electrical_context(generate_hierarchy(s,42),s,assessment())
    assert a['lv_line_r_over_x_median']>0
    b=electrical_context(generate_hierarchy(t,43),t,assessment(actual=1.6))
    assert similar_context(a,b)>0
    other=HierarchicalSpec(users=18,transformer_count=3,total_kw=72,voltage_kv=20)
    assert similar_context(a,electrical_context(generate_hierarchy(other,43),other,assessment()))==0
    assert similar_context(a,electrical_context(generate_hierarchy(s,42),s,assessment('max_line_loading_ratio')))==0


def test_effects_retain_side_effect_direction():
    a=assessment();a['constraints'] += [dict(metric='lv_min_voltage_pu',operator='ge',actual=.88,threshold=.9,deficit=.02/.9)]
    b=assessment(actual=.8);b['constraints'] += [dict(metric='lv_min_voltage_pu',operator='ge',actual=.86,threshold=.9,deficit=.04/.9)]
    effects=metric_effects(a,b)
    assert effects['max_transformer_loading_ratio']['deficit_reduction']>0
    assert effects['lv_min_voltage_pu']['deficit_reduction']<0
    assert effects['lv_min_voltage_pu']['value_change']==pytest.approx(-.02)


def test_feedback_refreshes_electrical_advice_for_current_actions(tmp_path,monkeypatch):
    import json
    import feeder_agents.hierarchy_feedback as loop
    from feeder_agents.hierarchy import export_hierarchy
    from feeder_agents.simulation import simulate
    from test_hierarchy_feedback import ChoiceModel
    monkeypatch.setattr(loop,'solve_isolated',simulate)
    class Store:
        calls=0
        def retrieve(self,spec):return []
        def retrieve_electrical(self,feeder,spec,measured,options):
            self.calls+=1
            assert measured['score']>0 and options
            return [dict(kind='upgrade_transformer',electrical_effects={'max_transformer_loading_ratio':{'mean_deficit_reduction':.5}})]
        def ingest(self,*args):return 0
    class Model(ChoiceModel):
        def invoke(self,messages):
            assert json.loads(messages[-1][1])['verified_experience'][0]['electrical_effects']
            return super().invoke(messages)
    s=HierarchicalSpec(users=12,transformer_count=2,total_kw=48)
    f=generate_hierarchy(s,42);f.transformers[0].kva=5
    sim=simulate(export_hierarchy(f,tmp_path/'initial'));store=Store()
    out=loop.run_feedback(f,s,sim,tmp_path/'feedback',model=Model(),experience_store=store)
    assert store.calls>0 and out['checks']['accepted']


def test_independent_ac_evidence_transfer_permissions_and_tamper(tmp_path,monkeypatch):
    import json
    from test_hierarchy_feedback import ChoiceModel
    from feeder_agents.electrical_memory import ElectricalRepairMemory
    from feeder_agents.hierarchy import export_hierarchy
    from feeder_agents.hierarchy_feedback import run_feedback,assessment as actual_assessment
    from feeder_agents.hierarchy_actions import transformer_upgrade
    from feeder_agents.hierarchy_workflow import solve_isolated
    s=HierarchicalSpec(users=12,transformer_count=2,total_kw=48)
    f=generate_hierarchy(s,42);f.transformers[0].kva=5
    sim=solve_isolated(export_hierarchy(f,tmp_path/'initial'))
    store=ElectricalRepairMemory(tmp_path/'physical.sqlite')
    out=run_feedback(f,s,sim,tmp_path/'feedback',model=ChoiceModel(),experience_store=store,max_rounds=4)
    status=json.loads((tmp_path/'feedback/memory_status.json').read_text())
    assert status.get('stored_events',0)>0,status
    proof=json.loads((tmp_path/'feedback/electrical_verification/audit.json').read_text())
    assert proof['independent_solver_calls']>=2
    query=generate_hierarchy(s,43);query.transformers[0].kva=5
    measured=solve_isolated(export_hierarchy(query,tmp_path/'query'))
    a=actual_assessment(query,s,measured)
    options={'a0':transformer_upgrade(query,query.transformers[0].id,'current overload')}
    hints=store.retrieve_electrical(query,s,a,options)
    assert hints and hints[0]['electrical_effects']['max_transformer_loading_ratio']['mean_deficit_reduction']>0
    assert hints[0]['independent_networks']==1
    assert not store.retrieve_electrical(query,s,a,{})
    frozen=ElectricalRepairMemory(store.path,read_only=True)
    assert frozen.ingest(tmp_path/'does_not_exist',s,out['feeder'])==0
    assert frozen.retrieve_electrical(query,s,a,options)==hints
    store.ingest(tmp_path/'feedback',s,out['feeder'])
    assert store.retrieve_electrical(query,s,a,options)==hints
    (tmp_path/'feedback/candidate_0000/simulation.json').write_text('{}')
    assert not store.retrieve_electrical(query,s,a,options)


def test_nonimproving_authorized_action_is_retained_as_negative_evidence(tmp_path,monkeypatch):
    import json
    import sqlite3
    import feeder_agents.hierarchy_feedback as loop
    from test_hierarchy_feedback import ChoiceModel
    from feeder_agents.electrical_memory import ElectricalRepairMemory
    from feeder_agents.hierarchy import export_hierarchy
    from feeder_agents.hierarchy_actions import transformer_upgrade
    from feeder_agents.hierarchy_workflow import solve_isolated
    s=HierarchicalSpec(users=18,transformer_count=3,total_kw=72)
    f=generate_hierarchy(s,43);f.transformers[0].kva=15.0
    sim=solve_isolated(export_hierarchy(f,tmp_path/'initial'))
    # Deliberately select another supply area's transformer as a negative control.
    # Only candidate selection is controlled; physical acceptance remains unchanged.
    wrong=transformer_upgrade(f,f.transformers[1].id,'Negative control: unrelated transformer')
    monkeypatch.setattr(loop,'propose_actions',lambda *args,**kwargs:[wrong])
    store=ElectricalRepairMemory(tmp_path/'memory.sqlite')
    out=loop.run_feedback(f,s,sim,tmp_path/'feedback',model=ChoiceModel(),max_rounds=1,experience_store=store)
    status=json.loads((tmp_path/'feedback/memory_status.json').read_text())
    assert status.get('stored_events')==1,status
    assert out['report']['accepted_steps']==0
    with sqlite3.connect(store.path) as db:
        key,payload=db.execute('SELECT id,payload FROM electrical_episodes').fetchone()
    assert not json.loads(payload)['improved']
    store.invalidate(key,'Controlled negative record retired')
    with sqlite3.connect(store.path) as db:
        assert db.execute('SELECT invalid_reason FROM electrical_episodes').fetchone()[0]
