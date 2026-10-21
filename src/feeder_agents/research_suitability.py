"""Trace research conditions to compiler values and observable model properties.

These checks establish narrowly defined static modeling prerequisites. They do
not execute controllers, switching optimization, OPF or dynamic simulations.
"""
import math
import re
from pathlib import Path


PURPOSE_FIELDS = {
    'power_flow': ('n_buses', 'n_generators', 'topology', 'voltage_kv', 'total_kw', 'total_mw'),
    'voltage_control': ('voltage_kv', 'total_kw', 'power_factor', 'segment_km', 'scenario.load_', 'phase_design', 'equipment_design'),
    'pv_integration': ('pv_', 'total_kw', 'load_scale', 'phase_design', 'scenario.load_'),
    'hosting_capacity': ('pv_', 'total_kw', 'load_scale', 'equipment_design'),
    'phase_balancing': ('phase_design', 'phase_weights', 'customer_connection'),
    'network_reconfiguration': ('scenario.tie_count', 'scenario.layout', 'scenario.topology', 'mv_topology'),
    'loss_loading': ('total_kw', 'total_mw', 'load_scale', 'power_factor', 'equipment_design', 'segment_km'),
    'transmission_transfer': ('topology', 'mesh_family', 'n_generators', 'total_mw', 'generator', 'branch'),
    'topology_analysis': ('topology', 'mesh_family', 'scenario.layout', 'scenario.topology', 'mv_topology', 'n_buses'),
    'load_distribution': ('scenario.load_', 'load_pattern', 'total_kw', 'total_mw'),
    'voltage_hierarchy': ('voltage_kv', 'lv_voltage_kv', 'transformer_count', 'mv_buses', 'users', 'phase_weights'),
    'line_construction': ('lv_installation', 'lv_equipment_profile', 'lv_regions', 'lv_ampacity_derating'),
}
KEY_FIELDS = ('n_buses', 'count', 'voltage_kv', 'power_factor', 'pv_ratio', 'total_kw_min', 'total_kw_max',
    'total_kw', 'total_mw', 'n_generators', 'topology', 'scenario.kind', 'scenario.layout',
    'scenario.tie_count', 'scenario.load_shape', 'phase_design.mode', 'phase_design.load_phase_weights',
    'phase_design.pv_phase_weights', 'equipment_design.mode', 'segment_km_min', 'segment_km_max',
    'phase_weights', 'customer_connection', 'mv_topology', 'repair_policy.strategy')


def _value(spec, path):
    value = spec
    for key in path.split('.'):
        if not isinstance(value, dict) or key not in value:
            return None, False
        value = value[key]
    return value, True


def decision_trace(brief, frame):
    """Record effective values and provenance; field-purpose links are rule-based."""
    spec = brief['plan'].get('spec', brief['plan'].get('base_spec'))
    prefix = {'hierarchical': 'hierarchy.', 'transmission': 'transmission.'}.get(brief['plan_type'], '')
    assigned = {a['field']: a for a in brief['intent']['assignments']}
    fields = list(assigned) + [prefix + f for f in KEY_FIELDS if prefix + f not in assigned]
    purposes = [p['family'] for p in frame['purpose_analysis']]
    rows = []
    for field in fields:
        local = field[len(prefix):] if prefix and field.startswith(prefix) else field
        value, found = _value(spec, local)
        assignment = assigned.get(field)
        if not found and assignment is None:
            continue
        related = [p for p in purposes if any(local.startswith(f) for f in PURPOSE_FIELDS.get(p, ()))]
        row = dict(field=field, value=value if found else assignment['value'], purposes=related,
            association_basis='Engineering field-to-purpose mapping, not an additional user requirement')
        if assignment:
            row.update(origin=assignment['origin'], evidence=assignment['evidence'], reason=assignment['reason'],
                requested_value=assignment['value'], effective_value_observed_in_plan=found,
                compiler_adjusted=found and value != assignment['value'])
        else:
            row.update(origin='default', evidence='', reason='Compiler-resolved default or derived value; no explicit assignment.',
                effective_value_observed_in_plan=True, compiler_adjusted=False)
        rows.append(row)
    for factor in frame['factors']:
        rows.append(dict(field=factor['axis'], value=frame['factor_levels'][factor['axis']],
            origin=factor['origin'], evidence=factor['evidence'], reason=factor['reason'],
            purposes=[p for p in purposes if any(factor['axis'].startswith(f) for f in PURPOSE_FIELDS.get(p, ()))],
            association_basis='Executable comparison factor'))
    return rows


def build_suitability_contract(request, brief, frame):
    """Compile bounded prerequisites and diagnose incompatible design choices."""
    from .requirement_contract import plan_observations
    from .source_intent import source_atoms
    purposes = {p['family']: p for p in frame['purpose_analysis']}
    observations = plan_observations(brief)
    checks = []
    current = ' '.join(a['text'] for a in source_atoms(request) if a['scope'] in ('current', 'bounded'))
    if brief['plan_type'] == 'paired_study':
        # Source-level freezes remain binding even if the LLM omits preserve[].
        demand = r'\b(?:demand|(?:total\s+)?load(?:\s+power)?)(?!\s+(?:allocation|shape|locations?|distribution|phase))\b'
        fixed = r'(?:fixed|unchanged|constant)\b'
        load_frozen = re.search(r'\b(?:preserve|freeze)\b[^.!?;]{0,100}'+demand+
            r'|\b(?:keep|hold)\b[^.!?;]{0,100}'+demand+r'[^.!?;]{0,40}'+fixed+
            '|(?:\u8d1f\u8377|\u8d1f\u8f7d)(?!\u5206\u5e03|\u4f4d\u7f6e|\u66f2\u7ebf|\u6bd4\u4f8b|\u76f8\u522b).{0,12}(?:\u4fdd\u6301\u4e0d\u53d8|\u56fa\u5b9a|\u4e0d\u53d8)', current, re.I)
        pv_frozen = re.search(r'\b(?:keep|hold|preserve|freeze)\b[^.!?;]{0,30}PV\s+capacity[^.!?;]{0,30}'+fixed+
            '|PV\\s+capacity[^.!?;]{0,30}(?:remain\\s+fixed|must\\s+remain\\s+fixed)\\b|\u5149\u4f0f\u5bb9\u91cf.{0,12}(?:\u4fdd\u6301\u4e0d\u53d8|\u56fa\u5b9a|\u4e0d\u53d8)', current, re.I)
        if load_frozen and brief['plan']['load_scales'] != [1.]:
            raise ValueError('Explicit demand/load freeze prohibits changing load_scales, even when preserve[] omits load_power.')
        if pv_frozen and len(brief['plan']['pv_ratios']) != 1:
            raise ValueError('Explicit PV capacity freeze prohibits varying pv_ratios, even when preserve[] omits pv_capacity.')
    tie_prohibition = re.compile(
        r'\b(?:no|without)\s+(?:any\s+)?(?:normally[ -]open\s+)?tie(?:s|\s+lines?)\b|'
        r"\b(?:do\s+not|don['’]t|never)\s+(?:add|include|install|use)\s+(?:(?:any|new|normally[ -]open)\s+)*tie(?:s|\s+lines?)\b|"
        '(?:\u7981\u6b62|\u4e0d\u5f97|\u4e0d\u5141\u8bb8|\u4e0d\u8981)(?:\u8bbe\u7f6e|\u914d\u7f6e|\u6dfb\u52a0|\u589e\u52a0|\u5305\u542b|\u4f7f\u7528)?(?:\u4efb\u4f55)?(?:\u5e38\u5f00)?\u8054\u7edc\u7ebf', re.I)
    forbidden_ties = any(a['scope'] == 'negative' and tie_prohibition.search(a['text']) for a in source_atoms(request))
    if forbidden_ties and observations.get('tie_count', observations.get('mv_tie_count', 0)) > 0:
        raise ValueError('Explicit tie-line prohibition conflicts with the proposed ties. Preserve the prohibition; '
            'report any incompatible reconfiguration purpose instead of adding inferred equipment.')

    def add(key, families, condition, remedy):
        checks.append(dict(id=key, purposes=families, condition=condition, remedy=remedy,
            evidence=[purposes[p]['evidence'] for p in families],
            origin='research_prerequisite', scope='Static model or measured comparison; no downstream algorithm guarantee'))

    if 'phase_balancing' in purposes:
        add('phase_resolved', ['phase_balancing'], 'Every model has consistent bus/phase P, Q and PV injections.',
            'Select a phase-resolved representation and preserve scalar/per-phase injection consistency.')
    if 'voltage_hierarchy' in purposes:
        add('multi_voltage', ['voltage_hierarchy'], 'Connected MV and LV layers linked by explicit transformers with matching voltage ratings.',
            'Use a hierarchical model and preserve the transformer endpoints and voltage bases.')
    if 'line_construction' in purposes:
        add('documented_lv_equipment', ['line_construction'], 'LV lines have installation-specific catalog impedances, ratings and provenance.',
            'Select a supported LV installation and retain each selected conductor catalog record.')
    if 'network_reconfiguration' in purposes:
        ties = observations.get('tie_count', observations.get('mv_tie_count', 0))
        if ties < 1:
            raise ValueError('Feeder reconfiguration preparation needs a normally-open tie with an alternative path. '
                'Choose scenario.tie_count >= 1 (or a hierarchical MV tie). If an explicit user prohibition '
                'prevents this, preserve it and report the conflicting research condition; do not drop the purpose.')
        add('switching_paths', ['network_reconfiguration'], 'Radial energized base with at least one valid normally-open alternative path in every model.',
            'Provide a nonduplicate, phase/voltage-compatible tie between existing buses; verify the switched case separately.')
    pv_purposes = [p for p in ('pv_integration', 'hosting_capacity') if p in purposes]
    if pv_purposes and brief['plan_type'] == 'paired_study':
        if max(brief['plan']['pv_ratios']) <= 0:
            raise ValueError('A PV research comparison needs a positive PV injection case; preserve explicit bounds or report the conflict.')
        add('pv_injections', pv_purposes, 'At least one delivered comparison case has positive PV injection.',
            'Include a positive PV case within the user-authorized capacity range.')
        if re.search('reverse[ -]flow|\u53cd\u5411\u6f6e\u6d41|\u53cd\u9001\u7535', current, re.I):
            add('reverse_flow', pv_purposes, 'Each base network has at least one measured reverse-flow variant.',
                'Inspect source power and the PV/demand balance. Revise only freely inferred levels within permissions; '
                'retain explicit user bounds and disclose an unmet phenomenon if they prevent export.')
    return dict(version='research_suitability_v1', checks=checks,
        purposes=[dict(family=p, check_ids=[c['id'] for c in checks if p in c['purposes']],
            scope='Specific prerequisites' if any(p in c['purposes'] for c in checks) else 'Base model and declared measurements only')
            for p in purposes],
        scope='A finite set of static prerequisites; not comprehensive scientific suitability or research difficulty.')


def feeder_observations(model):
    """Read phase data and usable alternative paths from the electrical objects."""
    import networkx as nx
    buses = {b.id: b for b in model.buses}
    graph = nx.Graph()
    graph.add_nodes_from(buses)
    edges = [(e.bus1, e.bus2) for e in model.lines]
    edges += [(t.bus1, t.bus2) for t in getattr(model, 'transformers', [])]
    graph.add_edges_from(edges)
    radial = bool(graph) and nx.is_tree(graph) and len(edges) == len(buses) - 1
    seen = {frozenset(e) for e in edges}
    usable = 0
    invalid = []
    for tie in model.tie_lines:
        endpoints = frozenset((tie.bus1, tie.bus2))
        compatible = (tie.bus1 in buses and tie.bus2 in buses and tie.bus1 != tie.bus2
            and endpoints not in seen and set(tie.phases) <= set(buses[tie.bus1].phases)
            and set(tie.phases) <= set(buses[tie.bus2].phases)
            and getattr(buses[tie.bus1], 'voltage_kv', model.voltage_kv) == getattr(buses[tie.bus2], 'voltage_kv', model.voltage_kv)
            and nx.has_path(graph, tie.bus1, tie.bus2))
        if compatible:
            usable += 1
        else:
            invalid.append(tie.id)
        seen.add(endpoints)
    phase_resolved = model.phase_mode == 'unbalanced' and bool(model.loads) and all(
        load.bus in buses and set(load.phases) <= set(buses[load.bus].phases)
        and len(load.phase_powers) == len(load.phases)
        and {p.phase for p in load.phase_powers} == set(load.phases)
        and all(math.isclose(sum(getattr(p, field) for p in load.phase_powers), getattr(load, field), rel_tol=1e-8, abs_tol=1e-8)
                for field in ('kw', 'kvar', 'pv_kw')) for load in model.loads)
    voltage = {b.id:getattr(b, 'voltage_kv', model.voltage_kv) for b in model.buses}
    transformers = getattr(model, 'transformers', [])
    multi_voltage = bool(transformers) and nx.is_connected(graph) and all(
        t.bus1 in voltage and t.bus2 in voltage and voltage[t.bus1] > 1 > voltage[t.bus2]
        and math.isclose(voltage[t.bus1], t.primary_kv) and math.isclose(voltage[t.bus2], t.secondary_kv)
        for t in transformers)
    lv_lines = [e for e in model.lines if voltage.get(e.bus1, 99) < 1 and voltage.get(e.bus2, 99) < 1]
    catalog = getattr(model, 'equipment_catalog', {})
    documented_lv = bool(lv_lines) and all(
        e.conductor in catalog and e.construction in ('overhead', 'cable')
        and catalog[e.conductor].get('construction') == e.construction
        and catalog[e.conductor].get('installation') in ('aerial_bundle','buried_direct','buried_duct')
        and catalog[e.conductor].get('normamps', 0) > 0
        and catalog[e.conductor].get('rmatrix') and catalog[e.conductor].get('xmatrix')
        and catalog[e.conductor].get('source_sha256') for e in lv_lines)
    return dict(radial=radial, usable_ties=usable, invalid_ties=invalid,
        multi_voltage=multi_voltage, documented_lv_equipment=bool(documented_lv),
        voltage_levels_kv=sorted(set(voltage.values())), transformer_count=len(transformers),
        phase_resolved=phase_resolved, pv_kw=sum(load.pv_kw for load in model.loads),
        total_kw=sum(load.kw for load in model.loads),
        single_phase_loads=sum(len(load.phases) == 1 for load in model.loads))


def preview_suitability(brief, model):
    contract = brief.get('research_design', {}).get('suitability_contract', {})
    observed = feeder_observations(model)
    for check in contract.get('checks', []):
        if check['id'] == 'phase_resolved' and not observed['phase_resolved']:
            raise ValueError('Generated preview lacks consistent phase-resolved injections. ' + check['remedy'])
        if check['id'] == 'switching_paths' and not (observed['radial'] and observed['usable_ties'] and not observed['invalid_ties']):
            raise ValueError('Generated preview has no valid tie alternative. ' + check['remedy'])
        if check['id'] in ('multi_voltage','documented_lv_equipment') and not observed[check['id']]:
            raise ValueError('Generated preview lacks the required hierarchical equipment. ' + check['remedy'])
    return observed


def audit_suitability(brief, folder, verified, measurements):
    """Consume full verified sample lists, never LLM labels or display summaries."""
    contract = brief['research_design'].get('suitability_contract')
    if contract is None:
        return dict(status='legacy_not_evaluated', satisfied=True, checks=[], model_observations=[], recommendations=[],
            scope='Historical design has no research-suitability contract; original acceptance retained.')
    observed = []
    if brief['plan_type'] != 'transmission':
        from .schemas import Feeder
        from .hierarchy import HierarchicalFeeder
        cls = HierarchicalFeeder if brief['plan_type'] == 'hierarchical' else Feeder
        for row in verified['samples']:
            path = Path(folder)
            if brief['plan_type'] == 'paired_study':
                path = path / 'experiments' / row['experiment_id']
            path = path / row['sample_id'] / 'feeder.json'
            try:
                evidence = feeder_observations(cls.model_validate_json(path.read_text()))
            except (OSError, ValueError, KeyError) as exc:
                evidence = dict(unavailable=type(exc).__name__)
            observed.append(dict(sample_id=row['sample_id'], experiment_id=row.get('experiment_id'), **evidence))
    groups = {}
    for row in measurements:
        groups.setdefault(row.get('base_case_id', row['sample_id']), []).append(row.get('source_kw'))
    reverse = bool(groups) and all(any(isinstance(p, (int, float)) and math.isfinite(p) and p < -1e-6
        for p in powers) for powers in groups.values())
    outcomes = {
        'phase_resolved': bool(observed) and all(m.get('phase_resolved', False) for m in observed),
        'switching_paths': bool(observed) and all(m.get('radial', False) and m.get('usable_ties', 0) > 0
            and not m.get('invalid_ties') for m in observed),
        'pv_injections': any(m.get('pv_kw', 0) > 1e-8 for m in observed),
        'reverse_flow': reverse,
        'multi_voltage': bool(observed) and all(m.get('multi_voltage', False) for m in observed),
        'documented_lv_equipment': bool(observed) and all(m.get('documented_lv_equipment', False) for m in observed),
    }
    checks = [dict(c, passed=bool(outcomes.get(c['id'], False))) for c in contract['checks']]
    return dict(status='evaluated', satisfied=all(c['passed'] for c in checks), checks=checks,
        model_observations=observed, recommendations=[c['remedy'] for c in checks if not c['passed']],
        purpose_coverage=contract['purposes'], scope=contract['scope'])
