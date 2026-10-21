"""Common research purposes have different representation and execution needs."""
import pytest

from test_research_intent import proposal, RecordedProposalModel
from feeder_agents.schemas import DesignIntent


@pytest.mark.parametrize('text, family', [
    ('Generate a model for power-flow research.', 'power_flow'),
    ('Build a feeder for voltage regulation research.', 'voltage_control'),
    ('Study distributed PV integration.', 'pv_integration'),
    ('Prepare a feeder for hosting capacity screening.', 'hosting_capacity'),
    ('Prepare a network for phase balancing.', 'phase_balancing'),
    ('Study network losses and line loading.', 'loss_loading'),
    ('Prepare a network for feeder reconfiguration.', 'network_reconfiguration'),
    ('Study transmission power transfer.', 'transmission_transfer'),
    ('\u751f\u6210\u7528\u4e8e\u914d\u7535\u7f51\u91cd\u6784\u7814\u7a76\u7684\u9988\u7ebf\u3002', 'network_reconfiguration'),
    ('\u4e3a\u65e0\u529f\u7535\u538b\u63a7\u5236\u7814\u7a76\u6784\u5efa\u9988\u7ebf\u3002', 'voltage_control'),
    ('\u5206\u6790\u5149\u4f0f\u627f\u8f7d\u80fd\u529b\u3002', 'hosting_capacity'),
    ('\u4e3a\u4e09\u76f8\u4e0d\u5e73\u8861\u6cbb\u7406\u51c6\u5907\u7b97\u4f8b\u3002', 'phase_balancing'),
])
def test_common_purposes_reach_research_planning(text, family):
    from feeder_agents.research_catalog import match_purposes
    from feeder_agents.research_intent import research_route
    assert family in {p['family'] for p in match_purposes(text)}
    assert research_route(text)=='intent'


def test_negated_intents_are_not_recommended():
    from feeder_agents.research_catalog import match_purposes
    assert not match_purposes('Generate a feeder; do not perform state estimation or OPF.')


@pytest.mark.parametrize('text',['Generate a phase-balanced feeder.','\u751f\u6210\u4e00\u6761\u4e09\u76f8\u5e73\u8861\u9988\u7ebf\u3002','Generate a feeder with PV penetration of 50%.'])
def test_ordinary_properties_do_not_force_a_research_purpose(text):
    from feeder_agents.research_intent import research_route
    assert research_route(text)=='ordinary'


def test_phase_balancing_requires_a_phase_resolved_representation(tmp_path):
    from feeder_agents.design import compile_intent
    request='Prepare a 19-bus feeder for phase balancing.'
    p=proposal(request)
    p['research_design']['purposes']=[dict(family='phase_balancing',evidence='phase balancing',requested_delivery='model_preparation')]
    with pytest.raises(ValueError,match='phase-resolved'):
        compile_intent(request,DesignIntent.model_validate(p),tmp_path)


def test_external_opf_input_is_an_ordinary_model_not_a_core_study(tmp_path):
    from feeder_agents.design import compile_intent
    request='Prepare a 19-bus feeder for an external OPF study.'
    p=proposal(request)
    compiled=compile_intent(request,DesignIntent.model_validate(p),tmp_path)
    assert compiled['research_design']['purpose_analysis']==[]
    assert compiled['plan_type']=='feeder'


def test_executing_opf_is_not_satisfied_by_exporting_a_base_model(tmp_path):
    from feeder_agents.design import design_from_request
    request='Prepare a 19-bus feeder and run AC OPF. Return the optimal dispatch.'
    result=design_from_request(request,tmp_path,'opf',execute=False,model=RecordedProposalModel(proposal(request)))
    assert result['status']=='unsupported'


def test_reference_power_flow_for_external_opf_is_allowed():
    from feeder_agents.research_catalog import execution_guard
    assert execution_guard('Run a power flow for my external OPF research.') is None
    assert execution_guard('Run a power flow and I will run AC OPF externally.') is None
    assert execution_guard('Run a power flow and run AC OPF.')['status']=='unsupported'


def test_static_parent_for_later_time_series_is_not_a_request_for_profiles():
    from feeder_agents.request_contract import request_guard
    assert request_guard('Generate a feeder for a later daily time-series study. Provide only the static parent now.') is None
    assert request_guard('Generate a feeder with time-series data for a later daily time-series study.')['status']=='unsupported'
    assert request_guard('Generate a feeder for a later daily time-series study. Generate hourly time-series data now.')['status']=='unsupported'


def test_catalog_purpose_cannot_invent_evidence(tmp_path):
    from feeder_agents.design import compile_intent
    request='Prepare a feeder for network loss analysis.'
    p=proposal(request)
    p['research_design']['purposes']=[dict(family='voltage_control',evidence='voltage regulation',requested_delivery='model_preparation')]
    with pytest.raises(ValueError,match='evidence'):
        compile_intent(request,DesignIntent.model_validate(p),tmp_path)


def test_loading_and_reverse_flow_metrics_are_numerical_observations():
    from feeder_agents.research_metrics import research_measurements
    raw=dict(source_kw=-12.,line_current_a={'a':30.,'b':18.},line_normamps={'a':40.,'b':60.})
    metrics=research_measurements(raw)
    assert metrics['max_loading_ratio']==pytest.approx(.75)
    assert metrics['source_kw']==-12.
    assert research_measurements(dict(raw,line_normamps={'a':40.}))['max_loading_ratio'] is None


def test_reverse_flow_evidence_uses_measurements_not_the_pv_label():
    from feeder_agents.research_metrics import study_observations
    assert study_observations([{'source_kw':20.},{'source_kw':-5.}])['import_export_contrast'] is True
    assert study_observations([{'source_kw':20.},{'source_kw':.003}])['reverse_flow_detected'] is False
    assert study_observations([{}])['reverse_flow_detected'] is None


def test_freely_inferred_reverse_flow_levels_need_a_possible_export_point(tmp_path):
    from feeder_agents.design import compile_intent
    request='Compare PV impacts and reverse flow. Choose useful capacity levels.'
    p=proposal(request,paired=True)
    with pytest.raises(ValueError,match='export'):
        compile_intent(request,DesignIntent.model_validate(p),tmp_path)


def test_explicit_pv_levels_are_preserved_even_when_export_is_not_observed(tmp_path):
    from feeder_agents.design import compile_intent
    request='Compare reverse flow at PV ratios 0%, 30%, 60% only.'
    p=proposal(request,paired=True)
    p['research_design']['factors'][0].update(origin='user',evidence='PV ratios 0%, 30%, 60%')
    compiled=compile_intent(request,DesignIntent.model_validate(p),tmp_path)
    assert compiled['plan']['pv_ratios']==[0.,.3,.6]


def test_static_transmission_preparation_is_not_rejected_by_distribution_only_executors(tmp_path):
    from feeder_agents.design import compile_intent
    request='Prepare a transmission base model for external PV integration and daily time-series studies.'
    payload=proposal(request)
    payload.update(task='transmission',assignments=[])
    payload['research_design']['purposes']=[dict(family='pv_integration',evidence=request,requested_delivery='model_preparation')]
    brief=compile_intent(request,DesignIntent.model_validate(payload),tmp_path)
    entry=brief['research_design']['purpose_analysis'][0]
    assert brief['status']=='ready'
    assert entry['support']=='partial_model'
    assert entry['analysis_executed'] is False
