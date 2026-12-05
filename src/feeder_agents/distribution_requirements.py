"""Single-voltage acceptance checks, distinct from upstream machine ratings."""
import math


GENERATOR_LIMIT_SCOPE = 'embedded_fixed_pq_only; upstream_external_grid_has_no_machine_pq_limits'
VALIDATION_CONTRACT = dict(
    source='evaluation.evaluate; injection_contract.element_injections_match',
    boolean_requirements={
        'validation.converged': 'Complete finite AC solution, power balance and per-element model injections.',
        'validation.no_branch_overload': 'Every energized line current is at most its catalogue ampacity.',
        'validation.gen_limits_respected': 'All embedded fixed-PQ PV elements match their active-power setpoints and zero reactive power.',
        'validation.generator_p_limits': 'Measured embedded PV active powers match their fixed setpoints.',
        'validation.generator_q_limits': 'Measured embedded PV reactive powers match their fixed zero setpoints.',
    },
    numeric_requirements={
        'voltage_min_pu': 'Lower AC voltage bound; use ge. Intersects the native research band.',
        'voltage_max_pu': 'Upper AC voltage bound; use le. Intersects the native research band.',
        'max_loading_ratio': 'Maximum current/catalogue-ampacity ratio; use le. Cannot exceed 1.',
    },
    generator_limit_scope=GENERATOR_LIMIT_SCOPE,
    rule='Use boolean expected_value=true with operator=eq for boolean checks. These are acceptance policies, '
         'not specification switches or completed solves. Normal mode enforces voltage and ampacity; stress mode '
         'may retain operational violations and cannot promise no overload. No DG requires empty measured PV maps. '
         'The upstream supply is an external-grid boundary, not a bounded thermal generator. Explicit upstream '
         'P/Q capability curves or adjustable generator dispatch are unsupported. MATPOWER slack bounds are '
         'conversion placeholders, not physical upstream capability. Preserve tighter numeric limits separately.',
)


def _checks(*, no_overload=None):
    result = {'validation.' + name: True for name in
              ('converged', 'finite', 'generator_p_limits', 'generator_q_limits', 'gen_limits_respected')}
    result['validation.generator_limits'] = 'respected'
    if no_overload is not None:
        result.update({'validation.no_branch_overload': no_overload,
                       'validation.branch_limits': no_overload,
                       'validation.branch_loading': 'no_overload' if no_overload else 'overload'})
    return result


def planned_observations(spec):
    """Describe checks required by the configured evaluator, never solved facts."""
    from .rules import load_rules
    from .schemas import ExperimentSpec
    spec = ExperimentSpec.model_validate(spec)
    rules = load_rules(spec)
    if rules['model.solver']['category'] != 'validity':
        return {}
    ampacity = rules['research.ampacity']
    no_overload = (spec.mode == 'normal' and ampacity['category'] == 'operational'
                   and ampacity['parameters']['max_loading_ratio'] <= 1)
    return {**_checks(no_overload=True if no_overload else None),
            'load_model': 'constant_power',
            'generator_limit_scope': GENERATOR_LIMIT_SCOPE}


def operating_observations(network, simulation):
    """Require complete AC measurements and exact model-element correspondence."""
    from .injection_contract import element_injections_match
    from .rules import data
    if not simulation or simulation.get('converged') is not True:
        return {}
    finite = lambda value: isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    voltages = simulation.get('bus_voltage_pu', {})
    currents = simulation.get('line_current_a', {})
    catalogue = data('conductors.json')
    if not isinstance(voltages, dict) or not isinstance(currents, dict) or not network.buses or not network.lines:
        return {}
    complete = (all(isinstance(voltages.get(bus.id), list) and len(voltages[bus.id]) == len(bus.phases)
                    and all(finite(value) and value > 0 for value in voltages[bus.id]) for bus in network.buses)
                and all(finite(currents.get(line.id)) and currents[line.id] >= 0
                        and line.conductor in catalogue and finite(catalogue[line.conductor].get('normamps'))
                        and catalogue[line.conductor]['normamps'] > 0 for line in network.lines))
    power_keys = ('source_kw', 'load_kw', 'generation_kw', 'loss_kw',
                  'source_kvar', 'load_kvar', 'generation_kvar', 'loss_kvar')
    if not complete or not all(finite(simulation.get(key)) for key in power_keys):
        return {}
    injections = element_injections_match(network, simulation, split_phases=network.phase_mode == 'unbalanced')
    if not all(injections.values()):
        return {}
    total = sum(load.kw for load in network.loads)
    tolerance = max(.1, total * 1e-4)
    errors = [abs(simulation['load_kw'] - total),
              abs(simulation['generation_kw'] - sum(load.pv_kw for load in network.loads))]
    errors.extend(abs(simulation['source_' + unit] - simulation['load_' + unit]
                      + simulation['generation_' + unit] - simulation['loss_' + unit]) for unit in ('kw', 'kvar'))
    if max(errors) > tolerance:
        return {}
    values = [value for bus in network.buses for value in voltages[bus.id]]
    loading = max(currents[line.id] / catalogue[line.conductor]['normamps'] for line in network.lines)
    load_models=simulation.get('load_element_model')
    load_observation={}
    if (isinstance(load_models,dict) and load_models
            and load_models.keys()==simulation['load_element_kw'].keys()
            and all(type(v) is int and v==1 for v in load_models.values())):
        load_observation['load_model']='constant_power'
    return dict(min_voltage_pu=min(values), max_voltage_pu=max(values), max_loading_ratio=loading,
                generator_limit_scope=GENERATOR_LIMIT_SCOPE,
                embedded_generator_count=len(simulation['generation_element_kw']),
                **_checks(no_overload=loading <= 1),**load_observation)
