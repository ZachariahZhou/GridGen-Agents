"""Transmission acceptance semantics shared by planning and delivery audit.

Planning observations describe mandatory checks, never a completed solve.
Delivered observations require the corresponding finite, converged AC result.
"""


MANDATORY_CHECKS = ('converged', 'finite', 'branch_limits', 'generator_p_limits', 'generator_q_limits')
PARAMETER_CHECKS = ('line_unit_consistency', 'transformer_consistency', 'shunt_consistency',
                    'nominal_voltage_consistency', 'parameter_catalogue_consistency')
VALIDATION_CONTRACT = dict(
    source='transmission.validate_case',
    boolean_requirements={
        'validation.finite': 'All bus, generator and branch values, including declared limits, are finite.',
        'validation.parameter_consistency': 'Equipment parameters satisfy existing physical-unit, voltage and catalogue consistency checks; not proof of exact real-grid statistics.',
        'validation.converged': 'Converged finite steady-state AC operating point.',
        'validation.no_branch_overload': 'Positive branch ratings and apparent power loading at both ends at most 1.0.',
        'validation.gen_limits_respected': 'Every generator satisfies both PMIN/PMAX and QMIN/QMAX after the AC solve.',
        'validation.generator_p_limits': 'Every generator satisfies PMIN/PMAX after the AC solve.',
        'validation.generator_q_limits': 'Every generator satisfies QMIN/QMAX after the AC solve.',
    },
    numeric_requirements={
        'transmission.voltage_min_pu': 'Requested lower voltage bound; delivered minimum voltage is checked with ge.',
        'transmission.voltage_max_pu': 'Requested upper voltage bound; delivered maximum voltage is checked with le.',
        'transmission.max_branch_loading': 'Upper loading bound, operator le. The mandatory bound is 1.0; a stricter bound requires a matching targets entry.',
    },
    rule='These are mandatory acceptance checks, not new specification switches. Use boolean expected_value=true for boolean requirements. '
         'Basic voltage, overload and generator-limit requirements do not require validation_conditions or duplicate targets. '
         'validation_conditions are additional named load-scale experiments. allowed_repairs controls permitted actions, never generator-limit compliance. '
         'Planning confirms enforcement only; delivery requires actual AC evidence. Preserve all source quantities and tighter explicit bounds.',
)


def validation_observations(checks):
    """Expose only known check outcomes; missing solver evidence stays missing."""
    observed = {}
    solved = checks.get('converged') is True and checks.get('finite') is True
    if all(type(checks.get(key)) is bool for key in PARAMETER_CHECKS):
        observed['validation.parameter_consistency'] = solved and all(checks[key] for key in PARAMETER_CHECKS)
    for key in MANDATORY_CHECKS:
        if type(checks.get(key)) is bool:
            observed['validation.' + key] = checks[key] and (key == 'finite' or solved)
    branch = observed.get('validation.branch_limits')
    if branch is not None:
        observed['validation.no_branch_overload'] = branch
        observed['validation.branch_loading'] = 'no_overload' if branch else 'overload'
    if all('validation.' + key in observed for key in ('generator_p_limits', 'generator_q_limits')):
        respected = observed['validation.generator_p_limits'] and observed['validation.generator_q_limits']
        observed['validation.gen_limits_respected'] = respected
        observed['validation.generator_limits'] = 'respected' if respected else 'violated'
    return observed


def planned_observations(spec):
    """The base validator always enforces loading <= 1, even without targets."""
    bounds = {'le': 1.0}
    for target in spec.get('targets', []):
        if target['metric'] != 'max_branch_loading':
            continue
        operator, threshold = target['operator'], target['threshold']
        bounds[operator] = (min if operator == 'le' else max)(bounds.get(operator, threshold), threshold)
    return dict(max_branch_loading_bounds=bounds,
                **validation_observations(dict.fromkeys(MANDATORY_CHECKS + PARAMETER_CHECKS, True)))
