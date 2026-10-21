"""Retired study families must not be offered as executable model-design purposes."""
import pytest
from pydantic import ValidationError

from test_research_intent import proposal
from feeder_agents.schemas import DesignIntent


def test_planning_context_separates_external_opf_from_core_voltage_design():
    from feeder_agents.research_catalog import planning_catalog

    context = planning_catalog('Generate a feeder for voltage control and external OPF research.')
    assert set(context['available_families']) == {
        'power_flow', 'voltage_control', 'pv_integration', 'hosting_capacity',
        'phase_balancing', 'loss_loading', 'network_reconfiguration', 'transmission_transfer',
        'topology_analysis', 'load_distribution', 'voltage_hierarchy', 'line_construction',
    }
    assert set(context['guidance']) == {'voltage_control'}
    assert [p['family'] for p in context['out_of_scope_cues']] == ['opf_dispatch']
    assert context['out_of_scope_cues'][0]['boundary']


@pytest.mark.parametrize('family', [
    'state_estimation', 'opf_dispatch', 'contingency_analysis', 'time_series',
    'ev_storage', 'fault_protection', 'dynamic_stability',
])
def test_retired_family_cannot_be_submitted_as_a_supported_design(family):
    payload = proposal('Generate a model for the requested study.')
    payload['research_design']['purposes'] = [
        dict(family=family, evidence='requested study', requested_delivery='model_preparation'),
    ]
    with pytest.raises(ValidationError, match='family'):
        DesignIntent.model_validate(payload)


def test_external_research_does_not_remove_ordinary_static_model_generation(tmp_path):
    from feeder_agents.design import compile_intent

    request = 'Generate a 19-bus static feeder. I will use it for external OPF research.'
    brief = compile_intent(request, DesignIntent.model_validate(proposal(request)), tmp_path)
    assert brief['status'] == 'ready'
    assert brief['plan']['spec']['n_buses'] == 19
    assert brief['research_design']['purpose_analysis'] == []


def test_removed_purposes_still_have_execution_boundaries():
    from feeder_agents.research_catalog import execution_guard, planning_catalog

    assert execution_guard('Run AC OPF.')['status'] == 'unsupported'
    assert execution_guard('Run transient stability analysis.')['status'] == 'unsupported'
    assert not planning_catalog('Generate a feeder; do not run OPF.')['out_of_scope_cues']


def test_excluded_purpose_cannot_be_reintroduced_as_other(tmp_path):
    from feeder_agents.design import compile_intent

    request = 'Prepare a feeder for state estimation.'
    payload = proposal(request)
    payload['research_design']['purposes'] = [
        dict(family='other', evidence='state estimation', requested_delivery='model_preparation'),
    ]
    with pytest.raises(ValueError, match='outside the core'):
        compile_intent(request, DesignIntent.model_validate(payload), tmp_path)
