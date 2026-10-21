"""Research intent becomes justified design choices, not invented response targets."""
import json
import re
from pathlib import Path

from .artifacts import atomic_json

RESEARCH_INTENT_VERSION = 'research_intent_v4'

GUIDANCE = '''Research intent is optional. In research-planning mode, reason from the complete purpose
to an executable case or controlled comparison. Add research_design with an exact source quote,
objective, concise engineering rationale, factors, preserved quantities, measurable outputs, and
downstream work. This is an explanation of design choices, not a hidden chain of thought.
Use the research_intent_catalog to analyze common purposes. Populate research_design.purposes with
family, exact evidence, and requested_delivery (model_preparation or execute_analysis). Multiple purposes
can be combined when their conditions are compatible; keep their evidence separate. Catalog suggestions
are not user requirements or new editing permissions. Use other when no listed purpose fits.
Use short literal purpose quotes such as "phase balancing"; never join source spans with ellipses.
For paired_study BOTH pv_ratios and load_scales must be supplied as TOP-LEVEL arrays, never entries
in assignments. A fixed-demand PV comparison uses load_scales=[1.0], not null and not three copies
of 1.0. A fixed-PV load comparison supplies one pv_ratios value. The factor axis names
inside research_design.factors are singular pv_ratio and load_scale.
For combined purposes, cover every current purpose and choose one compatible set of assignments.
Feeder reconfiguration needs a normally-open tie and radial energized base; phase-balancing needs
phase-resolved injections. When both are requested, satisfy both on the same network. Research
checks inspect the actual generated objects. A requested reverse-flow comparison must demonstrate
export in measured source power; electrical convergence alone does not establish that phenomenon.
Respect explicit exclusions and fixed values even when they prevent a requested study condition;
report the conflict instead of deleting a purpose or expanding permissions. Explain how key inferred
choices serve the combined purposes; do not label ordinary defaults as user requirements.
The core catalog contains twelve model-generation purposes. The four construction-focused purposes
are topology_analysis, load_distribution, voltage_hierarchy and line_construction. The last two use
task=hierarchical. Distribution directional load patterns require a compatible structured layout.
Topology/installation/load-placement comparisons are separate designs, not invented paired factors.
State estimation, OPF/dispatch,
contingency analysis, time-series synthesis, EV/storage studies, protection and dynamic stability
are outside this catalog. Do not propose dedicated research designs for them or relabel them as other.
Explain the scope limit if such a design is requested. Only when the user explicitly asks for a static
input to an external study, provide an ordinary grid model without claiming study-specific suitability
and omit the excluded family from purposes. Mandatory unsupported execution must be reported
unsupported, never reassigned to the user in downstream_work. For a hosting-capacity purpose,
paired_study can screen disclosed PV levels but does not compute a certified maximum capacity.
IMPORTANT: DesignIntent.unsupported is a BLOCKING decision about requested deliverables now, not a
list of every external analysis that a researcher might later perform. Explicitly deferred external
work does not prevent a static-model delivery, and does not become a supported core research purpose.
Never translate voltage-control/PV research automatically into a sensitivity target or difficulty class.
response_target must be null. Do not invent response bounds, permission to edit an existing grid,
dynamic models, optimal controllers, hosting capacity, or claims that a particular algorithm will fail.
Ordinary research cases can use feeder, hierarchical or transmission. Select topology, phase model,
load shape, equipment and size from supported fields, explaining how inferred choices serve the purpose.
For a SINGLE ordinary case, research_design.factors=[] and preserve=[]: fixed construction requirements
belong in assignments. factors and preserve describe cross-case comparisons only, not constant inputs.
Do not mix hierarchy topology names with single-voltage scenario.topology families. For single-voltage
structured_radial use long_trunk, comb, multi_branch, balanced_tree, irregular_tree or open_ring.
Engineering plausibility is not evidence of empirical realism or research difficulty. Do not promise
dynamic simulation from a static exported model; dynamic components require a separate extension.
Explicit user values and prohibitions take precedence; missing nonessential quantities can use disclosed
assumptions. User-origin assignments need exact source evidence. Keep inferred choices labeled inferred.
For controlled PV-penetration or load-level comparisons use paired_study: one generated base network,
pv_ratios and load_scales, with topology, geometry, equipment and phase connections frozen. No repairs.
PV ratios use unscaled original base demand as denominator, even when load_scale changes. If the user
leaves levels open, choose a small justified set (e.g. a reference and two contrasting levels), label
each factor origin=inferred, and state the scientific reason; do not ask for every missing parameter.
ResearchFactor.axis is pv_ratio or load_scale; its levels are the corresponding DesignIntent arrays.
Every varied axis needs a factor entry. load_power may be preserved only when load_scales=[1].
pv_capacity may be preserved across variants only when pv_ratios has one value. Do not claim varying
PV positions or phase weights is an implemented paired factor. That needs an explicit unsupported
finding, not silently substituting a penetration scan. Model size comparisons likewise are separate
ordinary designs, not this paired engine. The user may use exported cases for their own algorithms;
list those algorithms as downstream_work, never claim to have executed them.
Requested measurements are min_voltage_pu, max_voltage_pu, loss_kw, max_loading_ratio, and (distribution
only) max_vuf_percent and source_kw. Positive source_kw means import; negative means reverse flow.
Loading is current/rating for distribution lines and apparent MVA/rating for transmission branches;
it is not a common cross-domain statistical quantity. These are observations, not user-required response objectives. Numerical operating
targets still require the existing explicit inverse contract; never infer them from a vague purpose.
If the request includes a finite intervention, controller execution or other mandatory experiment that
this selected workflow cannot perform, identify it as unsupported rather than silently dropping it.
Give all newly written explanations in English. Preserve the original source quote in its language.
'''


def research_route(request, force=False):
    """Cheap routing cues only; substantive study design is performed by the LLM."""
    from .research_language import research_task_names
    from .research_source import response_constraints
    from .response_language import is_response_request
    from .source_intent import source_atoms
    names = research_task_names(request)
    affirmative='\n'.join(a['text'] for a in source_atoms(request) if a['scope'] not in ('negative','reference'))
    response = bool(response_constraints(affirmative)) or is_response_request(request)
    if names and (response or re.search('(?:default|\u9ed8\u8ba4).{0,16}(?:response|\u54cd\u5e94)', affirmative, re.I)):
        return 'response_task'
    if response:
        return 'response'
    current = ' '.join(atom['text'] for atom in source_atoms(request) if atom['scope'] in ('current', 'bounded'))
    purpose = re.search(
        '(?:\u7528\u4e8e|\u7528\u6765|\u65e8\u5728).{0,65}(?:\u7814\u7a76|\u6d4b\u8bd5|\u8bc4\u4f30)|(?:for|to)\\s+(?:research|benchmark|investigate|evaluate)|'
        r'\bfor\b.{0,65}\bresearch\b|'
        '(?:\u7814\u7a76|\u6bd4\u8f83|\u8bc4\u4f30|\u5206\u6790).{0,50}(?:\u5f71\u54cd|\u5dee\u5f02|\u7b97\u6cd5|\u4e0d\u5e73\u8861|\u63a5\u5165|\u6e17\u900f|\u7535\u538b|\u7f51\u635f|\u8d1f\u8377|\u91cd\u6784)|'
        r'(?:study|studying|compare|comparing|investigate|evaluate|benchmark).{0,70}'
        r'(?:voltage|PV|penetration|load|loss|algorithm|unbalance|topolog|control)', current, re.I)
    from .research_catalog import planning_catalog
    scientific_context=re.search('\u7814\u7a76|\u5206\u6790|\u6bd4\u8f83|\u8bc4\u4f30|\u6cbb\u7406|\u6d4b\u8bd5|\u7b5b\u67e5|\u7528\u4e8e|\u8fd0\u884c|\u6267\u884c|\u6c42\u89e3|\u4e3a.{0,40}\u51c6\u5907|\\b(?:for|study|studies|research|analysis|benchmark(?:ing)?|compare|comparison|screening|evaluate|run|execute|solve)\\b',current,re.I)
    catalog=planning_catalog(request)
    # Retired purposes still reach the boundary guard; removing their design
    # recipes must not turn an unsupported solver request into an ordinary case.
    recognized=catalog['matched_cues'] or catalog['out_of_scope_cues']
    return 'intent' if force or names or purpose or (scientific_context and recognized) else 'ordinary'


def research_request_guard(request):
    """A mandatory placement sweep cannot be replaced by a base-only deliverable."""
    from .source_intent import source_atoms
    from .research_catalog import execution_guard
    blocked=execution_guard(request)
    if blocked:return blocked
    clauses=[a['text'] for a in source_atoms(request) if a['scope'] in ('current','bounded')]
    for clause in clauses:
        placement=re.search('(?:PV|photovoltaic).{0,20}(?:placement|location|siting)|\u5149\u4f0f.{0,12}(?:\u4f4d\u7f6e|\u9009\u5740|\u63a5\u5165\u70b9)',clause,re.I)
        comparison=re.search('^\\s*(?:please\\s+)?(?:compare|execute|run)\\b|^(?:\u8bf7)?(?:\u6267\u884c|\u5b8c\u6210|\u6bd4\u8f83|\u5bf9\u6bd4)',clause,re.I)
        if placement and comparison:
            return dict(status='unsupported',issues=[
                'Executing a PV-location comparison is not implemented by the paired capacity/load-level engine. '
                'A base model or an external-work note cannot satisfy this requested experiment.'])
    return None


def bind_research_design(request, intent, brief):
    """Validate the proposed experiment against source facts and actual tool semantics."""
    frame = intent.research_design
    if frame is None or brief['status'] != 'ready':
        return brief
    if frame.evidence not in request:
        raise ValueError('Research objective evidence must be an exact source quote')
    if intent.task not in ('feeder', 'paired_study', 'hierarchical', 'transmission'):
        raise ValueError('Research framing currently supports ordinary construction and paired studies; use explicit inverse tools for targets')
    from .source_review import exact_bus_counts
    from .planning import planned_bus_range
    from .schemas import ExperimentSpec
    spec = brief['plan'].get('spec', brief['plan'].get('base_spec'))
    counts = exact_bus_counts(request)
    if intent.task in ('feeder', 'paired_study'):
        typed = ExperimentSpec.model_validate(spec)
        lower, upper = planned_bus_range(typed)
    else:
        lower = upper = spec['n_buses']
    if counts and (len(counts) != 1 or lower != upper or lower != next(iter(counts))):
        raise ValueError('Research inference cannot override the original exact bus count')
    if intent.task in ('feeder', 'paired_study', 'transmission'):
        from .research_source import construction_source_issues
        from .transmission import TransmissionSpec
        typed = (TransmissionSpec if intent.task == 'transmission' else ExperimentSpec).model_validate(spec)
        issues = construction_source_issues(request, typed)
        if intent.task == 'paired_study':
            # Factor levels have their own source evidence and denominator below.
            issues = [x for x in issues if 'PV' not in x]
        if issues:
            raise ValueError('; '.join(issues))
    if intent.task == 'transmission' and 'max_vuf_percent' in frame.metrics:
        raise ValueError('Positive-sequence transmission cannot measure phase voltage unbalance')
    if intent.task == 'transmission' and 'source_kw' in frame.metrics:
        raise ValueError('A transmission grid has no single distribution-source import metric')
    factors = {f.axis: f for f in frame.factors}
    if len(factors) != len(frame.factors):
        raise ValueError('Duplicate research factor')
    if intent.task != 'paired_study' and (factors or frame.preserve):
        raise ValueError('For feeder/hierarchical/transmission set research_design.factors=[] and preserve=[]; fixed single-case conditions belong in assignments. Use paired_study only for an actual comparison.')
    if intent.task == 'paired_study':
        axes = {'pv_ratio': intent.pv_ratios, 'load_scale': intent.load_scales}
        if any(len(values) > 1 and axis not in factors for axis, values in axes.items()):
            raise ValueError('Every varied factor requires an origin and scientific reason')
        if 'load_power' in frame.preserve and axes['load_scale'] != [1.]:
            raise ValueError('Cannot preserve load_power while changing load_scale')
        if 'pv_capacity' in frame.preserve and len(axes['pv_ratio']) != 1:
            raise ValueError('Cannot preserve pv_capacity while changing pv_ratio')
        for axis, factor in factors.items():
            if factor.origin == 'user':
                if not factor.evidence or factor.evidence not in request:
                    raise ValueError('User factor evidence must be an exact source quote')
                numbers = [float(n) for n in re.findall(r'\d+(?:\.\d+)?', factor.evidence)]
                if '%' in factor.evidence:
                    numbers = [n/100 for n in numbers]
                if not all(any(abs(v-n) < 1e-9 for n in numbers) for v in axes[axis]):
                    raise ValueError('User factor levels are absent from their source evidence')
        # A freely chosen reverse-flow comparison needs a potential export point.
        # This only rejects an unsuitable proposal; measured AC results still decide
        # whether export occurs. Explicit user levels must never be widened here.
        from .source_intent import source_atoms, explicit_pv_values
        atoms = source_atoms(request)
        current = ' '.join(a['text'] for a in atoms if a['scope'] in ('current', 'bounded'))
        explicit_pv = any(explicit_pv_values(a) for a in atoms) or re.search(
            '(?:PV|photovoltaic|\u5149\u4f0f)[^.;\u3002\uff1b\\n]{0,48}\\d+(?:\\.\\d+)?\\s*(?:[%\uff05]|kW|MW)', current, re.I)
        pv_factor = factors.get('pv_ratio')
        if (pv_factor and pv_factor.origin == 'inferred' and not explicit_pv
                and re.search('reverse[ -]flow|\u53cd\u5411\u6f6e\u6d41|\u53cd\u9001\u7535', current, re.I)
                and max(axes['pv_ratio']) <= min(axes['load_scale'])):
            raise ValueError('The inferred PV/load levels have no possible export point: PV capacity '
                'does not exceed demand at any comparison point. Choose a justified higher PV level '
                'within user permissions, with a margin for losses, then verify export using AC results. '
                'Explicit user levels or bounds must instead be preserved and any absent phenomenon disclosed.')
    metadata = frame.model_dump()
    from .research_catalog import annotate_purposes
    metadata['purpose_analysis']=annotate_purposes(request,frame,intent.task,spec)
    from .research_catalog import match_purposes
    selected={p.family for p in frame.purposes}
    metadata['purpose_coverage']=dict(source_cues=match_purposes(request),
        added_from_source=[p['family'] for p in metadata['purpose_analysis'] if p['family'] not in selected],
        scope='Current source-cue coverage supplements the LLM; not unrestricted semantic completeness.')
    metadata.update(compiler_version=RESEARCH_INTENT_VERSION, execution=intent.task,
        assumptions=intent.assumptions,
        parameter_decisions=[a.model_dump() for a in intent.assignments],
        scope='Explicit compiled design and measured artifacts; no general research-difficulty or algorithm-performance guarantee.')
    if intent.task == 'paired_study':
        metadata['preserve'] = sorted(set(frame.preserve) | {'topology', 'geometry', 'equipment', 'phase_connections'})
        metadata['factor_levels'] = axes
        metadata['pv_denominator'] = 'Original unscaled baseline active demand'
    from .research_suitability import build_suitability_contract, decision_trace
    metadata['suitability_contract']=build_suitability_contract(request,brief,metadata)
    metadata['decision_trace']=decision_trace(brief,metadata)
    return dict(brief, research_design=metadata)


def audit_research_delivery(brief, output):
    """Use saved model evidence, not research prose, to report achieved conditions."""
    folder = Path(output['directory'])
    frame = brief['research_design']
    metrics = frame['metrics']
    if brief['plan_type'] == 'paired_study':
        from .studies import read_verified_study
        verified = read_verified_study(folder)
        measurements = verified['samples']
        paired = verified['paired_verified'] == verified['attempted']
        from .workflow import read_verified_experiment
        requirement_output=read_verified_experiment(folder/'experiments/base')
        requirement_brief=dict(brief,plan_type='feeder',plan={'spec':brief['plan']['base_spec']})
    else:
        from .workflow import read_verified_experiment
        from .hierarchy_workflow import read_hierarchy_result
        from .transmission import read_transmission_result
        reader={'feeder':read_verified_experiment,'hierarchical':read_hierarchy_result,
                'transmission':read_transmission_result}[brief['plan_type']]
        # The conversational reader limits sample lists to ten for display.
        # Verification must inspect all delivered models, including batch tails.
        verified=dict(reader(folder),directory=str(folder))
        requirement_output=verified
        requirement_brief=brief
        paired = True
        measurements = []
        for sample in verified['samples']:
            path = folder / sample['sample_id']
            data = json.loads((path/'simulation.json').read_text()) if (path/'simulation.json').is_file() else {}
            if brief['plan_type'] == 'transmission':
                validation = json.loads((path/'validation.json').read_text()) if (path/'validation.json').is_file() else {}
                data = validation.get('metrics', validation)
                if data.get('losses_mw') is not None:
                    data['loss_kw']=1000*data['losses_mw']
            from .research_metrics import research_measurements
            data=research_measurements(data,transmission=brief['plan_type']=='transmission')
            measurements.append(dict(sample_id=sample['sample_id'], **{key: data.get(key) for key in set(metrics)|{'source_kw'}}))
    observed = bool(measurements) and all(all(row.get(key) is not None for key in metrics) for row in measurements)
    accepted = verified.get('accepted', 0) == verified.get('attempted', -1) > 0
    requirements=audit_compiled_requirements(requirement_brief,requirement_output)
    requirements_ok=requirements is None or requirements['all_satisfied']
    from .research_metrics import study_observations
    from .research_suitability import audit_suitability
    suitability=audit_suitability(brief,folder,verified,measurements)
    return dict(accepted=accepted and paired and observed and requirements_ok and suitability['satisfied'], electrical_accepted=accepted,
        suitability=suitability,
        observed_phenomena=study_observations(measurements),
        compiled_requirement_acceptance=requirements,
        purpose_evidence=[dict(family=p['family'],base_model_accepted=accepted,
            requested_metrics_available=observed,external_analysis_executed=False,
            additional_inputs=p['additional_inputs']) for p in frame.get('purpose_analysis',[])],
        comparability_verified=paired if brief['plan_type'] == 'paired_study' else None,
        requested_metrics_available=observed, response_target=None,
        measurements=[{k: v for k, v in row.items() if k in set(metrics) | {
            'sample_id', 'base_case_id', 'pv_capacity_ratio', 'load_scale', 'effective_pv_ratio', 'paired_verified'}} for row in measurements],
        downstream_work=frame['downstream_work'],
        scope='Model validity, declared factor transformations, protected attributes and measured static outputs only.')


def audit_compiled_requirements(brief,output):
    """Reuse actual-model observations for the compiler's source-backed assignments."""
    from .requirements import Requirement,RequirementLedger
    from .requirement_contract import audit_delivery
    assignments=[a for a in brief['intent']['assignments'] if a['origin']=='user']
    if not assignments:
        return None
    family=brief['plan_type']
    ledger=RequirementLedger(network_kind='transmission' if family=='transmission' else 'distribution',
        model_family={'feeder':'single_voltage','hierarchical':'hierarchical','transmission':'transmission'}[family],
        summary=brief['intent']['summary'],requirements=[Requirement(id=f'compiled_{i}',evidence=a['evidence'],
            meaning=a['reason'],priority='hard',disposition='supported',target_field=a['field'],
            expected_value=a['value']) for i,a in enumerate(assignments)])
    audit=audit_delivery(ledger,brief,output)
    audit['scope']='Source-backed compiled assignments only; this is not an independent proof that the LLM extracted every semantic requirement.'
    return audit


def preview_research_construction(brief):
    """Feed a deterministic first-sample construction diagnostic back to the planner."""
    if brief.get('status')!='ready' or brief.get('plan_type') not in ('feeder','paired_study'):
        return
    import hashlib
    from .schemas import ExperimentSpec
    from .generation import generate_feeder
    spec=ExperimentSpec.model_validate(brief['plan'].get('spec',brief['plan'].get('base_spec')))
    seed=int.from_bytes(hashlib.sha256(f'{spec.seed}:0'.encode()).digest()[:4],'big')
    model=generate_feeder(spec,seed)
    from .research_suitability import preview_suitability
    preview=preview_suitability(brief,model)
    brief['construction_preview']=dict(seed=seed,constructed=True,ac_validated=False,
        research_observations=preview,
        scope='First seeded network only; every delivered sample still requires physical validation')


def write_research_record(directory, brief, result):
    """Save an English rationale and distinguish inferred design from user requirements."""
    if 'research_design' not in brief:
        return
    frame = brief['research_design']
    result['research_design'] = frame
    atomic_json(Path(directory)/'research_design.json', frame)
    audit = result.get('research_design_acceptance')
    text = '# Research-intent design\n\n' + frame['objective'] + '\n\n' + frame['rationale']
    text += '\n\nExecution: `' + frame['execution'] + '`. Response target: none.\n\n'
    text += '## Purpose analysis\n\n'
    for purpose in frame.get('purpose_analysis',[]):
        text += f"- `{purpose['family']}`: {purpose['support']}. {purpose.get('boundary','Review the requested study.')}\n"
        text += '  Additional inputs: '+ '; '.join(purpose['additional_inputs'])+'\n'
    text += '## Design decisions\n\n'
    for item in frame['parameter_decisions']:
        text += f"- `{item['field']}` = `{json.dumps(item['value'])}`; origin: {item['origin']}. {item['reason']}\n"
    for factor in frame['factors']:
        text += f"- Factor `{factor['axis']}`: {frame['factor_levels'][factor['axis']]}; origin: {factor['origin']}. {factor['reason']}\n"
    if frame.get('decision_trace'):
        text += '\n## Effective values and provenance\n\n'
        for item in frame['decision_trace']:
            text += f"- `{item['field']}` = `{json.dumps(item['value'])}`; origin: {item['origin']}; purposes: {', '.join(item['purposes']) or 'general construction'}. {item['reason']}\n"
            if item['evidence']:
                text += '  Source evidence: '+item['evidence']+'\n'
    if frame.get('suitability_contract'):
        text += '\n## Model prerequisites for the research purposes\n\n'
        for check in frame['suitability_contract']['checks']:
            text += f"- `{check['id']}`: {check['condition']}\n"
    text += '\nProtected groups: ' + ', '.join(frame['preserve']) + '\n\n'
    text += 'Observed metrics: ' + ', '.join(frame['metrics']) + '\n\n'
    text += 'Measured acceptance: ' + (str(audit['accepted']) if audit else 'Not executed') + '.\n\n'
    if audit and audit.get('suitability'):
        for check in audit['suitability']['checks']:
            text += f"- `{check['id']}`: {'Passed' if check['passed'] else 'Unmet'}. {check['condition']}\n"
        for advice in audit['suitability']['recommendations']:
            text += '- Follow-up: '+advice+'\n'
    text += '## Downstream work\n\n' + '\n'.join('- ' + item for item in frame['downstream_work'])
    text += '\n\n' + frame['scope'] + '\n'
    (Path(directory)/'RESEARCH_DESIGN.md').write_text(text)
