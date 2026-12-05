"""Bounded initial-spec normalization; never patch prose or revision authority."""
import copy
import re


def normalize_initial_proposal(raw, request):
    """Return (typed proposal, audit) only for an unambiguous mechanical repair.

    This runs before diagnosis on an initial single-voltage proposal. It cannot
    change a ledger, an existing parent model, a numeric electrical target, or
    explicit geometry. Full source and electrical verification still follow.
    Unknown/ambiguous representations return None to the existing failure loop.
    """
    from .adaptive_planning import AdaptiveProposal, _compile
    from .artifacts import digest
    from .planning_diagnostics import check_adjustment
    from .planning_patches import _assign
    from .planning_representation import representation_repairs
    from .requirement_contract import canonical
    from .requirements import RequirementLedger
    from .source_bindings import bind_payload_sources
    from .source_review import check_source_numbers

    if not isinstance(raw, dict) or raw.get('status') != 'ready' or raw.get('family') != 'single_voltage':
        return None
    if any(raw.get(k) is not None for k in ('edits', 'ledger_additions', 'base_candidate_hash')):
        return None
    if not isinstance(raw.get('single_voltage_spec'), dict) or not isinstance(raw.get('ledger'), dict):
        return None
    try:
        AdaptiveProposal.model_validate(copy.deepcopy(raw))
    except (ValueError, TypeError):
        pass
    else:
        return None  # Do not redesign an already valid representation.
    try:
        base, bindings = bind_payload_sources(raw, request)
        ledger = RequirementLedger.model_validate(base['ledger'])
        if any(not r.evidence or r.evidence not in request for r in ledger.requirements):
            return None
        options = representation_repairs(base)
    except (ValueError, TypeError, KeyError):
        return None

    def field_name(field):
        for prefix in ('single_voltage_spec.', 'plan.spec.', 'spec.'):
            if field.startswith(prefix):
                field = field[len(prefix):]
                break
        return canonical(field)

    # Preferences are preserved too; "unbound" is not merely "not hard".
    bound = {field_name(r.target_field) for r in ledger.requirements if r.target_field}
    allowed = {'scenario.aspect_ratio', 'scenario.layout', 'n_loads_min', 'n_loads_max'}
    topology_guards = {
        'scenario.topology.branch_count': r'branch[ _-]*count|branches|\u5206\u652f\u6570|\u652f\u7ebf\u6570',
        'scenario.topology.branching_factor': r'branching[ _-]*factor|\u5206\u652f\u56e0\u5b50|\u5206\u53c9\u56e0\u5b50',
        'scenario.topology.trunk_fraction': r'trunk[ _-]*fraction|\u4e3b\u5e72.*(?:\u6bd4\u4f8b|\u5360\u6bd4)',
    }
    allowed.update(topology_guards)
    accepted = []
    for option in options:
        if option['id'] not in {'compatible_layout', 'compatible_layout_and_load_counts'}:
            continue
        edits = option['edits']
        leaves = {e['path'].removeprefix('single_voltage_spec.') for e in edits}
        if not leaves or not leaves <= allowed:
            continue
        if any(a == b or a.startswith(b + '.') or b.startswith(a + '.')
               for a in leaves for b in bound):
            continue
        if any(field in leaves and re.search(pattern, request, re.I)
               for field, pattern in topology_guards.items()):
            continue
        if leaves & {'scenario.aspect_ratio', 'scenario.layout'}:
            # Protect explicit geometry even when the LLM omitted its binding.
            if re.search(r'aspect[ _-]*ratio|coordinates?|positions?_km|layout|\u5e03\u5c40|\u5750\u6807|\u957f\u5bbd\u6bd4|\u7eb5\u6a2a\u6bd4', request, re.I):
                continue
        if leaves & {'n_loads_min', 'n_loads_max'}:
            if 'n_loads' in bound or re.search(r'load[ _-]*(?:bus(?:es)?|points?|count)|\u8d1f\u8377(?:\u8282\u70b9|\u70b9|\u6570\u91cf)|\u7528\u6237\u6570', request, re.I):
                continue
            # Derive load slots only from a source-bound, unchanged total count.
            if not any(field_name(r.target_field or '') == 'n_buses' and r.priority == 'hard'
                       and r.operator == 'eq' and type(r.expected_value) is int
                       and r.expected_value == base['single_voltage_spec'].get('n_buses')
                       for r in ledger.requirements):
                continue
        candidate = copy.deepcopy(base)
        try:
            for edit in edits:
                _assign(candidate, edit)
            action = dict(id='repair_representation', paths=[e['path'] for e in edits])
            check_adjustment(base, candidate, action, request=request)
            if candidate['ledger'] != base['ledger']:
                continue
            proposal = AdaptiveProposal.model_validate(candidate)
            # Compile a private copy: compilation may normalize its own ledger.
            brief = _compile(proposal.model_copy(deep=True), request)
            if brief['status'] != 'ready':
                continue
            check_source_numbers(request, brief)
        except (ValueError, TypeError, KeyError):
            continue
        accepted.append((candidate, proposal, option))
    # Multiple equivalent schema-normalized outputs are one result. Otherwise
    # leave the choice to diagnosis, never pick a design using an arbitrary order.
    unique = {}
    for candidate, proposal, option in accepted:
        unique.setdefault(digest(proposal.model_dump()), (candidate, proposal, option))
    if len(unique) != 1:
        return None
    candidate, proposal, option = next(iter(unique.values()))
    proposal._source_bindings.extend(bindings)
    return proposal, dict(kind='initial_representation', base_candidate_hash=digest(raw),
        normalized_candidate_hash=digest(candidate), edits=option['edits'],
        rule=option['id'], original_ledger_preserved=True,
        checks=['schema', 'scope', 'source_bindings', 'requirement_contract', 'source_numbers'],
        physical_validation_pending=True, semantic_review_pending=True)
