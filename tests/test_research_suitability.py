"""Research purposes must have model evidence, not only plausible prose."""
import json

import pytest

from feeder_agents.design import compile_intent, design_from_request
from feeder_agents.schemas import DesignIntent
from test_research_intent import proposal, RecordedProposalModel


def assignment(field, value):
    return dict(field=field, value=value, origin='inferred', reason='Provide the stated research condition.')


def combined(request, *, ties=1):
    payload = proposal(request, paired=True)
    payload['assignments'] += [assignment('phase_design.mode', 'unbalanced'),
        assignment('scenario.tie_count', ties)]
    # Simulate an LLM that records only one of the two explicit purposes.
    payload['research_design']['purposes'] = [dict(family='voltage_control', evidence='voltage control')]
    return payload


def test_explicit_second_purpose_cannot_disappear_from_compiled_design(tmp_path):
    request = 'Prepare a feeder for voltage control and feeder reconfiguration.'
    result = compile_intent(request, DesignIntent.model_validate(combined(request)), tmp_path)
    families = {p['family'] for p in result['research_design']['purpose_analysis']}
    assert {'voltage_control', 'network_reconfiguration'} <= families


def test_combined_purpose_with_missing_ties_returns_actionable_planning_error(tmp_path):
    request = 'Prepare a feeder for voltage control and feeder reconfiguration.'
    with pytest.raises(ValueError, match='tie'):
        compile_intent(request, DesignIntent.model_validate(combined(request, ties=0)), tmp_path)


def test_omitted_phase_purpose_cannot_bypass_representation_guard(tmp_path):
    request = 'Prepare a feeder for voltage control and phase balancing.'
    payload = proposal(request)
    payload['research_design']['purposes'] = [dict(family='voltage_control', evidence='voltage control')]
    with pytest.raises(ValueError, match='phase-resolved'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)


def test_negated_research_purpose_cannot_be_activated_by_a_source_quote(tmp_path):
    request = 'Generate a feeder. Do not perform phase balancing.'
    payload = proposal(request)
    payload['assignments'].append(assignment('phase_design.mode', 'unbalanced'))
    payload['research_design']['purposes'] = [dict(family='phase_balancing', evidence='phase balancing')]
    with pytest.raises(ValueError, match='negated|noncurrent'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)


def test_abbreviated_purpose_quote_is_bound_to_an_existing_current_source_span(tmp_path):
    request = 'Compare PV penetration effects for voltage control and phase balancing.'
    payload = proposal(request, paired=True)
    payload['assignments'].append(assignment('phase_design.mode', 'unbalanced'))
    shortened = 'Compare PV penetration effects for ... phase balancing'
    payload['research_design']['purposes'] = [dict(family='phase_balancing', evidence=shortened)]
    result = compile_intent(request, DesignIntent.model_validate(payload), tmp_path)
    purpose = next(p for p in result['research_design']['purpose_analysis'] if p['family'] == 'phase_balancing')
    assert purpose['evidence'] == 'phase balancing'
    assert purpose['proposed_evidence'] == shortened
    assert purpose['source_binding'] == 'current_catalog_span'


def test_decision_trace_distinguishes_user_inference_and_resolved_default(tmp_path):
    request = 'Generate a 19-bus rural feeder for voltage control research.'
    payload = proposal(request)
    payload['assignments'][0].update(origin='user', evidence='19-bus')
    result = compile_intent(request, DesignIntent.model_validate(payload), tmp_path)
    trace = {row['field']: row for row in result['research_design'].get('decision_trace', [])}
    assert trace.get('n_buses', {}).get('origin') == 'user'
    assert trace['n_buses']['value'] == 19
    assert trace['n_buses']['evidence'] == '19-bus'
    assert trace['total_kw_min']['origin'] == 'inferred'
    assert trace['voltage_kv']['origin'] == 'default'
    assert 'voltage_control' in trace['total_kw_min']['purposes']
    assert trace['total_kw_min']['reason'] == 'A moderate test load.'


def test_phase_and_switching_evidence_is_read_from_generated_models(tmp_path):
    request = 'Compare PV penetration for voltage control, phase balancing and feeder reconfiguration.'
    result = design_from_request(request, tmp_path, 'combined', model=RecordedProposalModel(combined(request)))
    assert result['status'] == 'completed'
    audit = result['research_design_acceptance'].get('suitability', {})
    assert audit.get('satisfied') is True
    checks = {c['id']: c for c in audit['checks']}
    assert checks['phase_resolved']['passed'] is True
    assert checks['switching_paths']['passed'] is True
    assert checks['pv_injections']['passed'] is True
    assert len(audit['model_observations']) == 3
    assert all(m['usable_ties'] >= 1 for m in audit['model_observations'])


def test_electrically_valid_comparison_without_requested_reverse_flow_is_not_ready(tmp_path):
    request = 'Compare reverse flow at PV ratios 0%, 30%, 60% only.'
    payload = proposal(request, paired=True)
    payload['research_design']['factors'][0].update(origin='user', evidence='PV ratios 0%, 30%, 60%')
    result = design_from_request(request, tmp_path, 'bounded', model=RecordedProposalModel(payload))
    assert result['research_design_acceptance']['electrical_accepted'] is True
    assert result['status'] == 'completed_unaccepted'
    assert result['research_design']['factor_levels']['pv_ratio'] == [0., .3, .6]
    audit = result['research_design_acceptance']['suitability']
    assert audit['satisfied'] is False
    assert any(c['id'] == 'reverse_flow' and not c['passed'] for c in audit['checks'])
    assert audit['recommendations']
    from feeder_agents.agent_results import design_output
    assert design_output(tmp_path, result)['delivery']['ready'] is False


def test_failed_combination_is_corrected_before_any_case_is_delivered(tmp_path):
    request = 'Prepare a feeder for voltage control and feeder reconfiguration.'
    bad, good = combined(request, ties=0), combined(request, ties=1)

    class CorrectingModel(RecordedProposalModel):
        def invoke(self, messages):
            has_feedback = any('validation_error' in str(m) and 'tie' in str(m) for m in messages)
            return self.schema.model_validate(good if has_feedback else bad)

    result = design_from_request(request, tmp_path, 'corrected', model=CorrectingModel(bad))
    assert result['status'] == 'completed'
    brief = json.loads((tmp_path / 'designs/corrected/brief.json').read_text())
    assert any('tie' in error for error in brief['interpretation_corrections'])
    assert result['research_design_acceptance']['suitability']['satisfied'] is True


@pytest.mark.parametrize('prohibition', ['Do not add any tie lines.', '\u7981\u6b62\u8bbe\u7f6e\u8054\u7edc\u7ebf\u3002'])
def test_inferred_tie_cannot_override_explicit_prohibition(tmp_path, prohibition):
    request = 'Prepare a feeder for voltage control and feeder reconfiguration. ' + prohibition
    with pytest.raises(ValueError, match='prohibition|conflict'):
        compile_intent(request, DesignIntent.model_validate(combined(request)), tmp_path)


def small_model():
    from feeder_agents.schemas import Feeder
    return Feeder.model_validate(dict(seed=1, voltage_kv=10, frequency_hz=50, source_bus='a', total_kw=9,
        phase_mode='unbalanced', assumptions=[],
        buses=[dict(id=n, x_km=i*.1, y_km=0) for i, n in enumerate('abc')],
        lines=[dict(id=a+b, bus1=a, bus2=b, length_km=.1, conductor='fixture') for a, b in [('a','b'), ('b','c')]],
        tie_lines=[dict(id='ac', bus1='a', bus2='c', length_km=.2, conductor='fixture')],
        loads=[dict(id='load', bus='c', kw=9, kvar=3, pv_kw=3, contract_kva=20,
            phase_powers=[dict(phase=p, kw=3, kvar=1, pv_kw=1) for p in (1,2,3)])]))


def test_duplicate_tie_and_inconsistent_phase_power_do_not_establish_suitability():
    from feeder_agents.research_suitability import feeder_observations
    model = small_model()
    assert feeder_observations(model)['usable_ties'] == 1
    model.tie_lines[0].bus2 = 'b'
    assert feeder_observations(model)['usable_ties'] == 0
    model.loads[0].phase_powers[0].kvar = 8
    assert feeder_observations(model)['phase_resolved'] is False


def test_every_base_network_needs_its_own_reverse_flow_evidence(tmp_path):
    from feeder_agents.research_suitability import audit_suitability
    brief = dict(plan_type='paired_study', research_design=dict(suitability_contract=dict(
        checks=[dict(id='reverse_flow', remedy='Keep original permissions.')], purposes=[], scope='test')))
    rows = [dict(sample_id='sample_00000', base_case_id='base/sample_00000', source_kw=-10.),
            dict(sample_id='sample_00001', base_case_id='base/sample_00001', source_kw=12.)]
    audit = audit_suitability(brief, tmp_path, dict(samples=[]), rows)
    assert audit['satisfied'] is False


def test_suitability_checks_models_beyond_the_first_ten(tmp_path):
    from feeder_agents.research_suitability import audit_suitability
    brief = dict(plan_type='feeder', research_design=dict(suitability_contract=dict(
        checks=[dict(id='phase_resolved', remedy='Preserve phase injections.')], purposes=[], scope='test')))
    rows = []
    for i in range(11):
        model = small_model()
        if i == 10:
            model.loads[0].phase_powers = []
        name = f'sample_{i:05d}'
        path = tmp_path / name / 'feeder.json'
        path.parent.mkdir()
        path.write_text(model.model_dump_json())
        rows.append(dict(sample_id=name))
    audit = audit_suitability(brief, tmp_path, dict(samples=rows), [])
    assert len(audit['model_observations']) == 11
    assert audit['satisfied'] is False


@pytest.mark.parametrize('directive', ['Preserve demand across cases.', '\u5404\u6848\u4f8b\u8d1f\u8377\u4fdd\u6301\u4e0d\u53d8\u3002'])
def test_omitted_preserve_label_cannot_authorize_load_variation(tmp_path, directive):
    request = 'Compare PV penetration effects. ' + directive
    payload = proposal(request, paired=True)
    payload['load_scales'] = [.5, 1.]
    payload['research_design']['preserve'] = []
    payload['research_design']['factors'].append(dict(axis='load_scale', origin='inferred', reason='Create contrasting conditions.'))
    with pytest.raises(ValueError, match='demand|load'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)


def test_omitted_preserve_label_cannot_authorize_pv_capacity_variation(tmp_path):
    request = 'Compare line loading. Keep PV capacity fixed across cases.'
    payload = proposal(request, paired=True)
    payload['research_design']['preserve'] = []
    with pytest.raises(ValueError, match='PV capacity'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)
