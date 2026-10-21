import math

import pytest

from feeder_agents.phases import assign_phases, phase_contract_matches, scale_phase_load, size_phase_conductors
from feeder_agents.schemas import Bus, ExperimentSpec, Feeder, Line, Load


def phase_case(**design):
    spec = ExperimentSpec(n_buses=8, phase_design={'mode': 'unbalanced', **design})
    names = ['source', 'trunk', *[f'leaf{i}' for i in range(6)]]
    feeder = Feeder(seed=17, voltage_kv=10, frequency_hz=50, total_kw=700,
        buses=[Bus(id=name, x_km=i*.1, y_km=0) for i, name in enumerate(names)],
        lines=[Line(id=f'l{i}', bus1=a, bus2=b, length_km=.1, conductor='research_small')
               for i, (a,b) in enumerate([('source','trunk'), *[('trunk',n) for n in names[2:]]])],
        loads=[Load(id=f'd{i}', bus=name, kw=100, kvar=30, pv_kw=40, contract_kva=120)
               for i,name in enumerate(names[1:])], assumptions=[])
    return spec, feeder


def test_leaf_reductions_are_seeded_preserve_geometry_and_aggregate_loads():
    spec, feeder = phase_case(single_phase_laterals=2, two_phase_laterals=2)
    original = feeder.model_copy(deep=True)
    assign_phases(feeder,spec)
    repeat = original.model_copy(deep=True)
    assign_phases(repeat,spec)
    assert feeder == repeat
    assert feeder.buses[1].phases == [1,2,3]
    assert sum(len(b.phases)==1 for b in feeder.buses)==2
    assert sum(len(b.phases)==2 for b in feeder.buses)==2
    assert [(b.id,b.x_km,b.y_km) for b in feeder.buses] == [(b.id,b.x_km,b.y_km) for b in original.buses]
    assert [(l.kw,l.kvar,l.pv_kw,l.contract_kva,l.bus) for l in feeder.loads] == [(l.kw,l.kvar,l.pv_kw,l.contract_kva,l.bus) for l in original.loads]
    assert phase_contract_matches(feeder,spec)
    for line in feeder.lines:
        bus = next(b for b in feeder.buses if b.id==line.bus2)
        assert line.phases == bus.phases


def test_independent_pv_weights_and_actual_phase_totals():
    spec, feeder = phase_case(pv_phase_weights=[.2,.3,.5])
    assign_phases(feeder,spec)
    assert [p.kw for p in feeder.loads[0].phase_powers] == pytest.approx([50,30,20])
    assert [p.pv_kw for p in feeder.loads[0].phase_powers] == pytest.approx([8,12,20])
    assert feeder.design_evidence['phase_design']['phase_totals_kw'] == pytest.approx([350,210,140])
    scale_phase_load(feeder.loads[0], 2, 3)
    assert sum(p.kw for p in feeder.loads[0].phase_powers) == pytest.approx(200)
    assert sum(p.pv_kw for p in feeder.loads[0].phase_powers) == pytest.approx(120)


def test_phase_contract_rejects_bad_totals_duplicate_phases_and_disconnected_supply():
    spec, feeder = phase_case(single_phase_laterals=2)
    assign_phases(feeder,spec)
    for mutation in ('total','duplicate','supply','disconnected','weights'):
        invalid = feeder.model_copy(deep=True)
        if mutation=='total': invalid.loads[0].phase_powers[0].kw += 1
        elif mutation=='duplicate': invalid.buses[0].phases = [1,1,3]
        elif mutation=='supply': invalid.lines[0].phases = [1]
        elif mutation=='disconnected': invalid.lines.pop()
        else:
            invalid.loads[0].phase_powers[0].kw += 1
            invalid.loads[0].phase_powers[1].kw -= 1
        assert not phase_contract_matches(invalid,spec), mutation


def test_tie_endpoints_are_protected_and_explicit_counts_never_relaxed():
    spec, feeder = phase_case(single_phase_laterals=4)
    feeder.tie_lines = [Line(id='tie',bus1='leaf0',bus2='leaf1',length_km=.1,conductor='research_small')]
    assign_phases(feeder,spec)
    assert all(b.phases==[1,2,3] for b in feeder.buses if b.id in {'leaf0','leaf1'})
    assert feeder.tie_lines[0].phases == [1,2,3]
    assert phase_contract_matches(feeder,spec)
    spec.phase_design.single_phase_laterals = 5
    with pytest.raises(ValueError,match='eligible'):
        assign_phases(feeder,spec)


def test_balanced_legacy_vectors_and_rural_defaults():
    spec, feeder = phase_case()
    spec.scenario.engineering_profile='rural'
    assign_phases(feeder,spec)
    assert sum(len(b.phases)==1 for b in feeder.buses)==2
    assert sum(len(b.phases)==2 for b in feeder.buses)==1
    spec.phase_design.mode='balanced'
    assign_phases(feeder,spec)
    assert phase_contract_matches(feeder,spec)
    assert all(b.phases==[1,2,3] for b in feeder.buses)
    assert all(not l.phase_powers for l in feeder.loads)
    assert feeder.design_evidence['phase_design']['phase_totals_kw'] == pytest.approx([700/3]*3)


def test_conductor_sizing_uses_maximum_phase_and_both_pv_endpoints():
    spec, feeder = phase_case(pv_phase_weights=[.02,.03,.95])
    for load in feeder.loads:
        load.pv_kw=600
    assign_phases(feeder,spec)
    records = size_phase_conductors(feeder)
    expected = math.hypot(7*(20-570),7*6)/(10/math.sqrt(3))
    assert records[0]['estimated_current_a'] == pytest.approx(expected)
    assert feeder.lines[0].conductor=='research_large'
    assert records[0]['catalogue_margin_satisfied'] is False
