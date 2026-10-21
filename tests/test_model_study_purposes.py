"""Additional model studies require distinct, observable construction conditions."""
import pytest

from feeder_agents.design import compile_intent
from feeder_agents.schemas import DesignIntent
from test_research_intent import proposal


@pytest.mark.parametrize('text,family', [
    ('Generate a network for topology benchmarking.', 'topology_analysis'),
    ('Generate a feeder for load spatial distribution research.', 'load_distribution'),
    ('\u751f\u6210\u7528\u4e8e\u4e2d\u4f4e\u538b\u534f\u540c\u7814\u7a76\u7684\u9988\u7ebf\u3002', 'voltage_hierarchy'),
    ('Prepare a feeder for line installation research.', 'line_construction'),
])
def test_model_study_is_recognized_as_a_core_purpose(text, family):
    from feeder_agents.research_catalog import planning_catalog
    context = planning_catalog(text)
    assert family in context['available_families']
    assert family in {p['family'] for p in context['matched_cues']}


@pytest.mark.parametrize('purpose', ['MV-LV coordination', 'line installation research'])
def test_hierarchical_study_cannot_be_satisfied_by_flat_feeder(tmp_path, purpose):
    request = f'Prepare a feeder for {purpose}.'
    with pytest.raises(ValueError, match='hierarchical'):
        compile_intent(request, DesignIntent.model_validate(proposal(request)), tmp_path)


def test_hierarchy_and_installation_evidence_comes_from_actual_model():
    from feeder_agents.hierarchy import HierarchicalSpec, generate_hierarchy
    from feeder_agents.research_suitability import feeder_observations
    model = generate_hierarchy(HierarchicalSpec(transformer_count=2, users=12, total_kw=48), 2137)
    obs = feeder_observations(model)
    assert obs.get('multi_voltage') is True
    assert obs.get('documented_lv_equipment') is True
    assert obs.get('voltage_levels_kv') == [.4, 10.]
    broken = model.model_copy(deep=True)
    broken.transformers[0].primary_kv = .4
    assert feeder_observations(broken).get('multi_voltage') is False


@pytest.mark.parametrize('text', [
    'Generate a feeder. Prepare a reference for power-flow algorithm research.',
    'Prepare a PV hosting capacity screening comparison with three different PV levels.',
    'Prepare a feeder for voltage control research; do not invent a sensitivity target.',
    'Prepare a transmission network for power transfer studies, without a specified electrical-response target.',
])
def test_model_purpose_does_not_get_lost_or_become_a_response_target(text):
    from feeder_agents.research_intent import research_route
    assert research_route(text) == 'intent'


def test_requesting_reference_model_does_not_activate_historical_reference():
    from feeder_agents.research_catalog import match_purposes
    assert match_purposes('Prepare a reference for power-flow research.')[0]['family'] == 'power_flow'
    assert not match_purposes('Previous reference model was for power-flow research.')


def test_explicit_positive_response_survives_an_independent_exclusion():
    from feeder_agents.research_intent import research_route
    assert research_route('Do not execute a controller; design voltage-control sensitivity between 1.1 and 1.2 times the baseline.') == 'response_task'


def test_explicit_lateral_counts_are_observed_from_phase_supply_edges():
    from test_phases import phase_case
    from feeder_agents.phases import assign_phases
    from feeder_agents.research_case import single_voltage_observations
    spec, model = phase_case(single_phase_laterals=2, two_phase_laterals=1)
    assign_phases(model, spec)
    actual = single_voltage_observations(model)
    assert actual.get('phase_design.single_phase_laterals') == 2
    assert actual.get('phase_design.two_phase_laterals') == 1
    model.design_evidence['phase_design']['single_phase_laterals'] = 999
    assert single_voltage_observations(model)['phase_design.single_phase_laterals'] == 2


def test_topology_assignment_checks_specified_fields_without_inventing_null_constraints():
    from test_requirement_contract import ledger
    from feeder_agents.requirement_contract import audit_ledger
    actual = {'scenario.topology':dict(family='comb',branch_count=3,branching_factor=None,trunk_fraction=.4)}
    assert audit_ledger(ledger('scenario.topology', {'family':'comb'}),actual)['all_satisfied']
    assert not audit_ledger(ledger('scenario.topology', {'family':'multi_branch'}),actual)['all_satisfied']
    assert not audit_ledger(ledger('scenario.topology', {'family':'comb','branch_count':2}),actual)['all_satisfied']
    assert not audit_ledger(ledger('scenario.topology', {'family':'comb','unknown':2}),actual)['all_satisfied']
