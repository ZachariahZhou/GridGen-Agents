"""Research purposes must not silently become numerical response targets."""
import json

import pytest

from feeder_agents.schemas import DesignIntent


def proposal(request, *, paired=False, buses=19):
    assignments = [
        dict(field='n_buses', value=buses, origin='inferred', reason='A compact test network.'),
        dict(field='total_kw_min', value=90, origin='inferred', reason='A moderate test load.'),
        dict(field='total_kw_max', value=90, origin='inferred', reason='Fixed base demand.'),
        dict(field='count', value=1, origin='inferred', reason='One common physical network.'),
        dict(field='max_repairs', value=0, origin='inferred', reason='Keep the comparison network unchanged.'),
        dict(field='repair_policy.strategy', value='none', origin='inferred', reason='No confounding repair.'),
    ]
    if 'rural' in request:
        assignments.append(dict(field='scenario.kind',value='rural',origin='user',
            evidence='rural',reason='Preserve the stated scene.'))
    return dict(summary='A model for the stated research purpose', task='paired_study' if paired else 'feeder',
        assignments=assignments, pv_ratios=[0., .3, .6] if paired else None,
        load_scales=[1.] if paired else None,
        research_design=dict(objective='Study voltage behavior', evidence=request,
            rationale='Construct a reusable network and vary only the selected study factor.',
            factors=[dict(axis='pv_ratio', origin='inferred', reason='Include a no-PV reference and two positive levels.')] if paired else [],
            preserve=['topology', 'geometry', 'equipment', 'phase_connections', 'load_power'] if paired else [],
            metrics=['min_voltage_pu', 'max_voltage_pu', 'loss_kw'],
            downstream_work=['The researcher supplies their controller or optimizer.']))


class RecordedProposalModel:
    """Replace only the remote LLM; compile, generate and solve real models."""
    model_name = 'offline_research_fixture'

    def __init__(self, payload):
        self.payload = payload

    def with_structured_output(self, schema, **kwargs):
        self.schema = schema
        return self

    def invoke(self, messages):
        return self.schema.model_validate(self.payload)


def test_purpose_without_response_target_routes_to_ordinary_model(tmp_path):
    from feeder_agents.design import design_from_request
    request = 'Generate a 19-bus rural feeder for voltage control research.'
    result = design_from_request(request, tmp_path, 'purpose', execute=False,
        model=RecordedProposalModel(proposal(request)))
    assert result['status'] == 'draft'
    assert result['plan_type'] == 'feeder'
    assert result['plan']['spec']['n_buses'] == 19
    assert result['research_design']['response_target'] is None
    assert not (tmp_path/'research_tasks').exists()


def test_agent_inferred_pv_comparison_delivers_frozen_networks_and_measured_metrics(tmp_path):
    from feeder_agents.design import design_from_request
    from feeder_agents.agent_results import design_output, read_grid_result
    request = 'Compare the effect of PV penetration on voltage in a 19-bus feeder. Choose suitable levels.'
    result = design_from_request(request, tmp_path, 'comparison',
        model=RecordedProposalModel(proposal(request, paired=True)))
    assert result['status'] == 'completed'
    assert result['research_design']['factors'][0]['origin'] == 'inferred'
    audit = result['research_design_acceptance']
    assert audit['accepted']
    assert audit['response_target'] is None
    assert len(audit['measurements']) == 3
    assert [r['pv_capacity_ratio'] for r in audit['measurements']] == [0., .3, .6]
    assert all(r['min_voltage_pu'] is not None for r in audit['measurements'])
    handoff = design_output(tmp_path, result)
    assert handoff['delivery']['ready']
    saved = read_grid_result(tmp_path, 'comparison', 'study')
    assert saved['accepted'] == saved['attempted'] == 3
    assert saved['paired_verified'] == 3
    from feeder_agents.ui_saved_records import load_verified_design_record
    displayed, warning = load_verified_design_record(tmp_path/'designs/comparison/result.json', tmp_path)
    assert warning is None
    assert displayed['research_design_acceptance']['accepted']
    path = tmp_path/'studies/comparison/experiments/variant_001/sample_00000/feeder.json'
    model = json.loads(path.read_text())
    model['loads'][0]['kw'] += 1
    path.write_text(json.dumps(model))
    with pytest.raises(ValueError):
        read_grid_result(tmp_path, 'comparison', 'study')


def test_inferred_design_cannot_override_exact_user_node_count(tmp_path):
    from feeder_agents.design import design_from_request
    request = 'Generate a 23-bus feeder for voltage control research.'
    result = design_from_request(request, tmp_path, 'wrong_count', execute=False,
        model=RecordedProposalModel(proposal(request, buses=19)))
    assert result['status'] == 'planning_failed'
    from feeder_agents.agent_results import design_output
    assert design_output(tmp_path,result)['failure_origin']=='compiler'
    assert not (tmp_path/'experiments').exists()


def test_comparison_rejects_claimed_invariance_of_a_varied_quantity(tmp_path):
    from feeder_agents.design import compile_intent
    request = 'Compare PV and demand effects.'
    payload = proposal(request, paired=True)
    payload['load_scales'] = [.8, 1.2]
    payload['research_design']['factors'].append(dict(axis='load_scale', origin='inferred', reason='Compare two loads.'))
    with pytest.raises(ValueError, match='load_power'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)


def test_inferred_factor_levels_cannot_be_labeled_as_user_requirements(tmp_path):
    from feeder_agents.design import compile_intent
    request = 'Compare PV effects using suitable levels.'
    payload = proposal(request, paired=True)
    payload['research_design']['factors'][0].update(origin='user', evidence='PV ratios 0%, 30%, 60%')
    with pytest.raises(ValueError, match='evidence'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)


def test_every_varied_factor_needs_a_reason_and_provenance(tmp_path):
    from feeder_agents.design import compile_intent
    request = 'Compare PV effects.'
    payload = proposal(request, paired=True)
    payload['research_design']['factors'] = []
    with pytest.raises(ValueError, match='factor'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)


def test_plain_generation_does_not_require_a_research_purpose(tmp_path):
    from feeder_agents.design import design_from_request
    model = RecordedProposalModel(dict(summary='A normal feeder'))
    result = design_from_request('Generate a feeder.', tmp_path, 'ordinary', execute=False, model=model)
    assert result['status'] == 'draft'
    assert result.get('research_design') is None


def test_explicit_response_request_keeps_the_specialized_response_contract():
    from feeder_agents.research_intent import research_route
    assert research_route('Generate a feeder for voltage control research, response ratio 1.1 to 1.3.') == 'response_task'
    assert research_route('Generate a feeder for voltage control research.') == 'intent'
    assert research_route('Generate a feeder; do not study voltage control.') == 'ordinary'
    assert research_route('Compare PV penetration and feeder losses.') == 'intent'
    assert research_route('Generate a transmission grid to benchmark my AC solver.') == 'intent'


def test_generation_diagnostic_corrects_inferred_phase_choice_before_execution(tmp_path):
    from feeder_agents.design import design_from_request
    request='Generate a 31-bus feeder for benchmarking a phase-balancing algorithm with single-phase laterals.'
    payload=proposal(request,buses=31)
    payload['assignments'] += [dict(field=f,value=v,origin='inferred',reason='A candidate phase-resolved research design.') for f,v in [
        ('phase_design.mode','unbalanced'),('phase_design.single_phase_laterals',20),
        ('phase_design.two_phase_laterals',0),('scenario.layout','structured_radial'),
        ('scenario.topology',{'family':'long_trunk'})]]

    class CorrectingModel(RecordedProposalModel):
        calls=0
        def invoke(self,messages):
            self.calls+=1
            if self.calls>1:
                assert 'eligible leaf buses' in str(messages)
                for a in self.payload['assignments']:
                    if a['field']=='phase_design.single_phase_laterals':a['value']=1
            return self.schema.model_validate(self.payload)

    result=design_from_request(request,tmp_path,'phase_preview',execute=False,model=CorrectingModel(payload))
    assert result['status']=='draft'
    assert result['interpretation_corrections']
    assert result['plan']['spec']['n_buses']==31
    assert result['plan']['spec']['phase_design']['single_phase_laterals']==1


def test_mandatory_unsupported_comparison_cannot_be_deferred_as_external_work(tmp_path):
    from feeder_agents.design import design_from_request
    request='Compare PV placement at different buses on the same 23-bus feeder. Execute this location comparison.'
    payload=proposal(request,buses=23)
    payload['research_design']['downstream_work']=['PV-location comparison by the researcher']
    result=design_from_request(request,tmp_path,'location',execute=False,model=RecordedProposalModel(payload))
    assert result['status']=='unsupported'
    assert not (tmp_path/'experiments').exists()
