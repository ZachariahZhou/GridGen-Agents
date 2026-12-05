from pathlib import Path
import hashlib
from feeder_agents.artifacts import atomic_json
from feeder_agents.hierarchy import HierarchicalSpec,generate_hierarchy,export_hierarchy,evaluate_hierarchy
from feeder_agents.simulation import simulate
from test_requirement_contract import ledger,brief
from feeder_agents.delivery_recovery import recover_delivery


def artifact(root,wrong=False,*,spec=None):
    """Persist actual measurements for the spec passed to the generation stub."""
    spec=HierarchicalSpec(users=12,total_kw=48) if spec is None else HierarchicalSpec.model_validate(spec)
    assert spec.count==1
    seed=int.from_bytes(hashlib.sha256(f'{spec.seed}:0'.encode()).digest()[:4],'big')
    # The wrong delivery has a coherent electrical model but exceeds the pinned
    # load by 10 kW. Its manifest and evaluation retain the requested contract.
    actual_spec=spec.model_copy(update={'total_kw':spec.total_kw+10}) if wrong else spec
    f=generate_hierarchy(actual_spec,seed)
    folder=root/'sample_00000'
    measured=simulate(export_hierarchy(f,folder/'opendss'))
    checked=evaluate_hierarchy(f,spec,measured)
    assert checked['checks']['measurements_complete'] and checked['checks']['delivered_element_power']
    assert checked['accepted'] is not wrong
    atomic_json(folder/'feeder.json',f.model_dump())
    atomic_json(folder/'simulation.json',measured)
    atomic_json(folder/'validation.json',checked)
    atomic_json(root/'manifest.json',dict(spec=spec.model_dump()))
    accepted=int(checked['accepted'])
    return dict(directory=str(root),attempted=1,accepted=accepted,failed_or_unaccepted=1-accepted,experiment_id=root.name,
                samples=[dict(sample_id='sample_00000',seed=seed,**checked)],
                verified_report='\u7535\u6c14\u901a\u8fc7' if accepted else '\u4ea4\u4ed8\u8d1f\u8377\u4e0e\u8bf7\u6c42\u4e0d\u7b26')


def plan():
    b=brief(users=12,total_kw=48)
    b.update(requirement_ledger=ledger('hierarchy.total_kw',48).model_dump(),intent=dict(summary='\u7814\u7a76',assumptions=[]),parameter_evidence=[])
    return b


def test_final_requirement_failure_recovers_and_preserves_initial(tmp_path,monkeypatch):
    import feeder_agents.delivery_recovery as m
    original=artifact(tmp_path/'original',True)
    candidate=plan();candidate['plan']['spec']['loading_margin']=.7
    monkeypatch.setattr(m,'adaptive_plan',lambda *a,**kw:candidate)
    monkeypatch.setattr(m,'generate',lambda generated,*a,**kw:artifact(tmp_path/'candidate',spec=generated['plan']['spec']))
    out=recover_delivery(plan(),original,'\u751f\u6210\u79d1\u7814\u9988\u7ebf',tmp_path,'test',None)
    assert out['audit']['jointly_accepted']==1
    assert out['trace']['stop_reason']=='accepted'
    assert out['output']['directory']!=original['directory']
    assert (Path(original['directory'])/'sample_00000/feeder.json').exists()


def test_recovery_cannot_weaken_pinned_requirement(tmp_path,monkeypatch):
    import feeder_agents.delivery_recovery as m
    bad=plan();bad['plan']['spec']['total_kw']=58
    bad['requirement_ledger']=ledger('hierarchy.total_kw',58).model_dump()
    monkeypatch.setattr(m,'adaptive_plan',lambda *a,**kw:bad)
    monkeypatch.setattr(m,'generate',lambda *a,**kw:(_ for _ in ()).throw(AssertionError('Must not execute')))
    out=recover_delivery(plan(),artifact(tmp_path/'original',True),'\u751f\u6210\u9988\u7ebf',tmp_path,'test',None)
    assert out['audit']['jointly_accepted']==0
    assert out['trace']['stop_reason']=='invalid_redesign'


def test_explicit_position_preservation_prevents_regeneration(tmp_path,monkeypatch):
    import feeder_agents.delivery_recovery as m
    monkeypatch.setattr(m,'adaptive_plan',lambda *a,**kw:(_ for _ in ()).throw(AssertionError('Must not replan')))
    out=recover_delivery(plan(),artifact(tmp_path/'original',True),'\u4fdd\u6301\u7528\u6237\u4f4d\u7f6e\u4e0d\u53d8',tmp_path,'test',None)
    assert out['trace']['stop_reason']=='preservation_requires_local_revision'


def test_already_accepted_needs_no_extra_agent(tmp_path,monkeypatch):
    import feeder_agents.delivery_recovery as m
    monkeypatch.setattr(m,'adaptive_plan',lambda *a,**kw:(_ for _ in ()).throw(AssertionError('Must not call')))
    out=recover_delivery(plan(),artifact(tmp_path/'original'),'\u751f\u6210\u9988\u7ebf',tmp_path,'test',None)
    assert out['trace']['stop_reason']=='accepted'


def test_missing_sample_cannot_report_complete_acceptance(tmp_path):
    from feeder_agents.requirements import RequirementLedger
    from feeder_agents.requirement_contract import audit_delivery
    out=artifact(tmp_path/'missing');out['attempted']=2
    assert not audit_delivery(RequirementLedger.model_validate(plan()['requirement_ledger']),plan(),out)['all_satisfied']


def test_failed_candidate_cannot_replace_original(tmp_path,monkeypatch):
    import feeder_agents.delivery_recovery as m
    original=artifact(tmp_path/'original',True)
    candidate=plan();candidate['plan']['spec']['loading_margin']=.7
    monkeypatch.setattr(m,'adaptive_plan',lambda *a,**kw:candidate)
    monkeypatch.setattr(m,'generate',lambda generated,*a,**kw:artifact(tmp_path/'candidate',True,spec=generated['plan']['spec']))
    out=recover_delivery(plan(),original,'\u751f\u6210\u9988\u7ebf',tmp_path,'test',None)
    assert out['trace']['stop_reason']=='no_improvement'
    assert out['output']['directory']==original['directory']


def test_voltage_acceptance_cannot_be_relaxed(tmp_path,monkeypatch):
    import feeder_agents.delivery_recovery as m
    candidate=plan();candidate['plan']['spec']['lv_voltage_min_pu']=.8
    monkeypatch.setattr(m,'adaptive_plan',lambda *a,**kw:candidate)
    out=recover_delivery(plan(),artifact(tmp_path/'original',True),'\u751f\u6210\u9988\u7ebf',tmp_path,'test',None)
    assert out['trace']['stop_reason']=='invalid_redesign'


def test_frontdoor_selects_recovered_delivery(tmp_path,monkeypatch):
    # Load the shared entry point before patching its dependency; otherwise its
    # module-level import retains the mock after pytest restores the dependency.
    import feeder_agents.delivery
    import feeder_agents.adaptive_planning as planning
    import feeder_agents.delivery_recovery as recovery
    import feeder_agents.hierarchy_workflow as workflow
    from feeder_agents.design import design_from_request
    initial=plan();initial.update(interpreter_model='test',request='\u751f\u6210\u9988\u7ebf',adaptive_trace=dict(route='direct',stop_reason='validated'))
    candidate=plan();candidate.update(interpreter_model='test',request='\u751f\u6210\u9988\u7ebf');candidate['plan']['spec']['loading_margin']=.7
    monkeypatch.setattr(planning,'adaptive_plan',lambda *a,**kw:initial)
    monkeypatch.setattr(recovery,'adaptive_plan',lambda *a,**kw:candidate)
    monkeypatch.setattr(workflow,'run_hierarchy',lambda spec,*a,**kw:artifact(tmp_path/'original',True,spec=spec))
    monkeypatch.setattr(recovery,'generate',lambda generated,*a,**kw:artifact(tmp_path/'candidate',spec=generated['plan']['spec']))
    out=design_from_request('\u751f\u6210\u9988\u7ebf',tmp_path,'live',planning_mode='adaptive')
    assert out['status']=='completed'
    assert out['outcome']['requirement_accepted']==1
    assert out['outcome']['directory']==str(tmp_path/'candidate')
    assert out['delivery_recovery']['stop_reason']=='accepted'
