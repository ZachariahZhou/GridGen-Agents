"""Common study purposes and the actual scope of the available construction tools.

Recognition retrieves guidance, not proof of scientific suitability. Explicit
requirements and engineering schemas always take precedence over suggestions.
"""
import copy
import re
from typing import Literal

ResearchFamily = Literal['power_flow','voltage_control','pv_integration','hosting_capacity',
    'phase_balancing','loss_loading','network_reconfiguration','transmission_transfer',
    'topology_analysis','load_distribution','voltage_hierarchy','line_construction','other']


def entry(title, pattern, domains, support, conditions, metrics, additional, boundary):
    return dict(title=title,pattern=pattern,domains=domains,support=support,
        design_considerations=conditions,measurements=metrics,additional_inputs=additional,boundary=boundary)


VOLTAGE=['min_voltage_pu','max_voltage_pu']
BOTH=['distribution','transmission']
CATALOG={
    'power_flow':entry('Power-flow methods',r'power[ -]?flow|\u6f6e\u6d41',BOTH,'model_and_snapshot',
        ['Choose a representation matching the algorithm; phase-resolved distribution or positive-sequence transmission.',
         'Preserve requested counts and injections; disclose inferred topology, loading and generator placement.'],
        VOLTAGE+['loss_kw'],['External algorithm and comparison tolerances'],
        'A converged reference does not establish difficulty or accuracy of an external solver.'),
    'voltage_control':entry('Voltage and reactive-power control',r'voltage (?:control|regulation)|Volt.?VAR|\u7535\u538b\u63a7\u5236|\u7535\u538b\u8c03\u8282|\u65e0\u529f.{0,8}(?:\u63a7\u5236|\u4f18\u5316)',BOTH,'model_preparation',
        ['Select load distribution, path impedance and phase representation to suit the stated control question.',
         'Use a numerical Q-voltage response contract only when explicitly requested.'],
        VOLTAGE+['loss_kw'],['Controller, actuator locations and limits, control law and tuning'],
        'No controller performance or dynamic stability is inferred from static voltage sensitivity.'),
    'pv_integration':entry('Static PV integration and reverse flow',r'(?:PV|photovoltaic).{0,25}(?:integration|penetration|impact|effect)|reverse[ -]flow|\u5149\u4f0f.{0,12}(?:\u5f71\u54cd|\u63a5\u5165|\u6e17\u900f)|\u53cd\u5411\u6f6e\u6d41',
        BOTH,'paired_screening',
        ['For distribution, select PV capacity levels on one frozen base network when a comparison is requested.',
         'Transmission can prepare a static generator-injection model; the distribution PV sweep cannot be reused as a transmission study.',
         'For a requested reverse-flow contrast, include a PV level above the chosen load multiplier when user bounds permit; verify import/export signs with AC results rather than assuming a 100% ratio produces export.',
         'Keep the original demand denominator, topology, equipment and phase connections fixed.'],
        VOLTAGE+['source_kw','max_loading_ratio'],['PV location/controller variants need an additional study executor'],
        'Capacity sweeps do not implement PV-location sweeps or certify hosting capacity.'),
    'hosting_capacity':entry('PV hosting-capacity screening',r'hosting.?capacity|\u627f\u8f7d\u80fd\u529b|\u6d88\u7eb3\u80fd\u529b',
        ['distribution'],'paired_screening',
        ['Use a disclosed PV-capacity grid and report operating checks at each sampled level.',
         'Specify the voltage/loading criteria and preserve the comparison network.'],
        VOLTAGE+['max_loading_ratio','source_kw'],['A dedicated search and operating-condition set for a maximum-capacity claim'],
        'A finite level scan is screening, not a maximum hosting-capacity certificate.'),
    'phase_balancing':entry('Phase balancing and unbalance mitigation',r'phase[ -]balancing|\u76f8\u5e73\u8861(?:\u7814\u7a76|\u63a7\u5236|\u4f18\u5316)|\u4e0d\u5e73\u8861\u6cbb\u7406|\u4e0d\u5e73\u8861\u8c03\u8282',
        ['distribution'],'model_preparation',
        ['Use phase_design.mode=unbalanced or an explicitly phase-resolved MV-LV hierarchy.',
         'Choose phase weights and eligible single-phase laterals; explain assumptions without inventing a VUF target.'],
        VOLTAGE+['max_vuf_percent','loss_kw'],['Phase reassignment algorithm and permitted switching actions'],
        'Representation capability does not guarantee a specified level of numerical imbalance.'),
    'loss_loading':entry('Loss reduction and equipment loading',r'network losses|loss (?:reduction|analysis)|line loading|equipment loading|\u7f51\u635f|\u964d\u635f|\u8d1f\u8f7d\u7387|\u8bbe\u5907\u8f7d\u8377',
        BOTH,'model_and_snapshot',
        ['Choose reasonable equipment and dispersed/concentrated demand according to the question.',
         'For distribution load-level comparisons freeze PV capacity and the physical network.'],
        ['loss_kw','max_loading_ratio']+VOLTAGE,['External loss-minimization optimizer if requested'],
        'Measured losses and loading are not an optimized operating solution.'),
    'network_reconfiguration':entry('Feeder reconfiguration model preparation',r'(?:feeder|network) reconfiguration|service restoration|\u914d\u7535\u7f51\u91cd\u6784|\u7f51\u7edc\u91cd\u6784|\u9988\u7ebf\u91cd\u6784|\u4f9b\u7535\u6062\u590d',
        ['distribution'],'model_preparation',
        ['For switch-based comparisons infer a small nonzero normally-open tie count unless the user specifies otherwise.',
         'Keep the energized base radial; record physical ties separately from closed branches.'],
        VOLTAGE+['loss_kw','max_loading_ratio'],['Switching optimizer, outage specification and restoration objective'],
        'A network with ties is not a completed reconfiguration or restoration study.'),
    'transmission_transfer':entry('Transmission transfer and congestion',r'transmission.{0,20}(?:transfer|congestion)|\u8f93\u7535.{0,10}(?:\u8f6c\u79fb|\u4f20\u8f93|\u963b\u585e)|\u529f\u7387\u8f6c\u79fb',
        ['transmission'],'model_preparation',
        ['Select meshed corridors and source/sink generator/load placement matching the transfer question.',
         'Use the specialized transfer-response contract for explicitly quantified response requirements.'],
        VOLTAGE+['max_loading_ratio','loss_kw'],['Transfer ports and finite MW protocol for a transfer experiment'],
        'Base-case feasibility is not a transfer-capacity or congestion-security guarantee.'),
    'topology_analysis':entry('Topology and structural benchmarking',r'topolog(?:y|ical|ies).{0,20}(?:benchmark|research|analysis|stud)|network structure research|\u62d3\u6251\u7ed3\u6784\u7814\u7a76|\u62d3\u6251\u5206\u6790|\u62d3\u6251\u57fa\u51c6|\u7f51\u7edc\u7ed3\u6784\u7814\u7a76',
        BOTH,'model_preparation',
        ['Choose a supported radial distribution or meshed transmission family matching the structural question.',
         'Use separate ordinary designs for different families or sizes; the paired engine only varies PV/load levels.',
         'Report actual degrees and connectivity from exported model objects; geographic layout is not electrical topology.'],
        VOLTAGE+['loss_kw'],['External graph algorithm; matched-network experimental design for causal comparisons'],
        'A structural benchmark is not evidence of statistically realistic topology or N-1 security.'),
    'load_distribution':entry('Spatial load-distribution effects',r'load (?:spatial )?(?:distribution|allocation).{0,20}(?:research|stud|effect|analysis)|\u8d1f\u8377\u7a7a\u95f4\u5206\u5e03|\u8d1f\u8377\u5206\u5e03\u7814\u7a76|\u8d1f\u8377\u914d\u7f6e\u7814\u7a76',
        BOTH,'model_preparation',
        ['For a single-voltage feeder use scenario.load_shape uniform, downstream_heavy or upstream_heavy when requested.',
         'Directional load_shape needs a compatible structured layout, not empirical_tree, rural_villages or reference_conditioned placement.',
         'For transmission use load_pattern dispersed or concentrated; keep explicit total demand fixed.'],
        VOLTAGE+['loss_kw','max_loading_ratio'],['Separate designs for spatial-policy comparisons; the paired engine does not vary load locations'],
        'Spatial policies do not establish an exact load-distance correlation or causal effect across independently generated networks.'),
    'voltage_hierarchy':entry('MV-LV coordination model preparation',r'MV[ -]LV (?:coordination|research|stud)|multi[ -]voltage.{0,15}(?:coordination|research)|\u4e2d\u4f4e\u538b\u534f\u540c|\u591a\u7535\u538b\u5c42\u7ea7\u7814\u7a76',
        ['distribution'],'model_preparation',
        ['Use task=hierarchical with explicit MV, transformer, LV and customer layers.',
         'Use hierarchy.n_buses for an exact total count; avoid inventing user counts that conflict with that total.',
         'Retain transformer ratings, phase connections and voltage bases in exported objects.'],
        VOLTAGE+['loss_kw','max_loading_ratio'],['An external coordinated controller or planning optimizer'],
        'A multi-voltage physical model does not execute coordinated control.'),
    'line_construction':entry('Line installation and equipment-parameter studies',r'line (?:installation|construction).{0,15}(?:research|stud|effect)|\u7ebf\u8def\u6577\u8bbe\u7814\u7a76|\u5bfc\u7ebf\u53c2\u6570\u7814\u7a76|\u7535\u7f06\u67b6\u7a7a\u5f71\u54cd',
        ['distribution'],'model_preparation',
        ['Use task=hierarchical for documented LV overhead, directly buried or ducted product catalogs.',
         'Set hierarchy.lv_installation from explicit requirements or a disclosed installation decision; urban/rural alone does not determine construction.',
         'Retain catalog R/X matrices, current ratings, installation method and source provenance.'],
        VOLTAGE+['loss_kw','max_loading_ratio'],['A dedicated matched-equipment comparison or thermal/cost model if requested'],
        'Catalog selection and base AC acceptance do not certify thermal transients, cost optimality or a paired installation sweep.'),
}

# Recognition here only explains scope boundaries; it supplies no design recipes
# and never advertises these families as supported research-intent workflows.
OUT_OF_SCOPE = {
    'state_estimation': dict(title='State estimation', pattern=r'state estimation|measurement placement|\u72b6\u6001\u4f30\u8ba1|\u91cf\u6d4b\u914d\u7f6e|\u91cf\u6d4b\u5e03\u7f6e',
        boundary='Measurement synthesis, observability and estimation are outside core model generation.'),
    'opf_dispatch': dict(title='OPF and dispatch', pattern=r'\bOPF\b|optimal power flow|economic dispatch|\u6700\u4f18\u6f6e\u6d41|\u7ecf\u6d4e\u8c03\u5ea6',
        boundary='Cost models, optimization formulation and optimal dispatch are outside core model generation.'),
    'contingency_analysis': dict(title='Contingency analysis', pattern=r'\bN[ -]1\b|contingenc|\u5b89\u5168\u6821\u6838|\u6545\u969c\u6821\u6838|\u9759\u6001\u5b89\u5168',
        boundary='Base-case feasibility does not certify post-contingency security.'),
    'time_series': dict(title='Time-series synthesis', pattern=r'time[ -]?series|daily (?:scenario|profile|load)|\u65f6\u5e8f|\u65e5\u5185\u573a\u666f|\u65e5\u8d1f\u8377',
        boundary='Daily-profile tools are separate optional extensions, outside this static-model workflow.'),
    'ev_storage': dict(title='EV and storage studies', pattern=r'\bEV\b|electric vehicle|charging|battery|storage|\u7535\u52a8\u6c7d\u8f66|\u5145\u7535|\u50a8\u80fd',
        boundary='Fleet models, storage states and scheduling are outside core model generation; an explicit static injection remains an ordinary model input.'),
    'fault_protection': dict(title='Fault and protection studies', pattern=r'short[ -]?circuit|fault protection|protection coordination|\u77ed\u8def|\u6545\u969c\u5b9a\u4f4d|\u7ee7\u7535\u4fdd\u62a4|\u4fdd\u62a4\u914d\u5408',
        boundary='Validated sequence/grounding data and protection settings are not delivered by this workflow.'),
    'dynamic_stability': dict(title='Dynamic stability', pattern=r'transient stability|dynamic stability|small[ -]signal|\u6682\u6001\u7a33\u5b9a|\u52a8\u6001\u7a33\u5b9a|\u5c0f\u6270\u52a8\u7a33\u5b9a',
        boundary='Machine/controller dynamics and transient simulation are outside core model generation.'),
}


def public_catalog():
    return {key:copy.deepcopy({k:v for k,v in item.items() if k!='pattern'}) for key,item in CATALOG.items()}


def _match_catalog(request, catalog):
    from .source_intent import source_atoms
    found={}
    for atom in source_atoms(request):
        if atom['scope'] not in ('current','bounded'):
            continue
        for key,item in catalog.items():
            match=re.search(item['pattern'],atom['text'],re.I)
            if match and key not in found:
                found[key]=dict(family=key,evidence=match[0],requested_delivery='model_preparation')
    return list(found.values())


def match_purposes(request):
    return _match_catalog(request, CATALOG)


def planning_catalog(request):
    matched=match_purposes(request)
    return dict(matched_cues=matched, guidance_is_not_a_requirement=True,
        available_families={k:v['title'] for k,v in CATALOG.items()},
        guidance={p['family']:public_catalog()[p['family']] for p in matched},
        out_of_scope_cues=[dict(family=p['family'], evidence=p['evidence'],
            title=OUT_OF_SCOPE[p['family']]['title'], boundary=OUT_OF_SCOPE[p['family']]['boundary'])
            for p in _match_catalog(request, OUT_OF_SCOPE)],
        fallback='Only the twelve available families are core research purposes. Use other only for a genuinely unlisted purpose, never to relabel an excluded workflow. An explicitly requested static input for external research remains ordinary model generation; do not claim suitability for the excluded analysis.')


def execution_guard(request):
    """Reject recognized demands to run absent downstream solvers, not their inputs."""
    from .source_intent import source_atoms
    unsupported={'opf_dispatch','state_estimation','contingency_analysis','fault_protection','dynamic_stability'}
    for atom in source_atoms(request):
        if atom['scope'] not in ('current','bounded'):
            continue
        clause=atom['text']
        commands=list(re.finditer(r'(?:^|\band\s+|\u5e76\u4e14|\u5e76)(?:please\s+|\u8bf7)?(?:run|execute|solve|\u6267\u884c|\u8fd0\u884c|\u6c42\u89e3|\u5b8c\u6210)\s*',clause,re.I))
        for index,command in enumerate(commands):
            end=commands[index+1].start() if index+1<len(commands) else len(clause)
            tail=clause[command.end():end]
            # A purpose or an explicitly external continuation is not the
            # object of the current executable command.
            tail=re.split(r'\bfor\b|\bto prepare\b|\band\s+(?:I|we)\b|\u7528\u4e8e|\u4ee5\u4fbf|\u7531\u6211',tail,maxsplit=1,flags=re.I)[0]
            for key in unsupported:
                if re.search(OUT_OF_SCOPE[key]['pattern'],tail,re.I):
                    return dict(status='unsupported',issues=[f"Executing {OUT_OF_SCOPE[key]['title']} is outside the current tool workflow. Model preparation cannot replace the requested analysis. "+OUT_OF_SCOPE[key]['boundary']])
    return None


def annotate_purposes(request, frame, task, spec):
    from .source_intent import source_atoms
    selected=[p.model_dump() for p in frame.purposes]
    names=[p['family'] for p in selected]
    if len(names)!=len(set(names)):
        raise ValueError('Duplicate research purpose; combine its evidence and requirements')
    # A partial LLM list must not erase another current, explicit purpose cue.
    # Cues supplement semantic planning; they do not certify arbitrary language.
    cues=match_purposes(request)
    selected += [p for p in cues if p['family'] not in names]
    atoms=source_atoms(request)
    domain='transmission' if task=='transmission' else 'distribution'
    rows=[]
    for purpose in selected:
        key=purpose['family']
        if not purpose['evidence'] or purpose['evidence'] not in request:
            # Bind only a family already found in the current source. This is
            # not fuzzy quotation repair and never manufactures an intention.
            cue=next((p for p in cues if p['family']==key),None)
            if cue is None:
                raise ValueError(f'{key}: research purpose evidence must be an exact current source quote; received {purpose["evidence"]!r}')
            purpose=dict(purpose,proposed_evidence=purpose['evidence'],evidence=cue['evidence'],
                source_binding='current_catalog_span')
        if key=='other':
            if _match_catalog(purpose['evidence'], OUT_OF_SCOPE):
                raise ValueError('This purpose is outside the core research catalog; do not relabel it as other. An explicitly requested static input can use ordinary model generation.')
            rows.append(dict(**purpose,support='needs_review',analysis_executed=False,
                additional_inputs=['Review the specific purpose against available tools']))
            continue
        occurrences=[a for a in atoms if re.search(CATALOG[key]['pattern'],a['text'],re.I)]
        if occurrences and not any(a['scope'] in ('current','bounded') for a in occurrences):
            raise ValueError(f'{key}: purpose appears only in negated or noncurrent source context')
        info=public_catalog()[key]
        if domain not in info['domains']:
            raise ValueError(f'{key} guidance requires a compatible network domain; preserve explicit user requirements or explain the conflict')
        if key in ('voltage_hierarchy','line_construction') and task!='hierarchical':
            raise ValueError(f'{key} requires a hierarchical model with explicit transformers and LV equipment')
        if domain=='transmission' and key=='pv_integration':
            info['support']='partial_model'
            info['measurements']=VOLTAGE+['loss_kw','max_loading_ratio']
            info['additional_inputs']=['External transmission scenario executor and operating profiles',
                'PV generator-specific controls and capability data if needed']
            info['boundary']='Static transmission model preparation only; distribution PV sweeps and daily-scenario executors are not compatible with this parent.'
        if key=='phase_balancing' and task!='hierarchical' and spec.get('phase_design',{}).get('mode')!='unbalanced':
            raise ValueError('Phase balancing needs a phase-resolved model; use phase_design.mode=unbalanced or a hierarchical model')
        if purpose['requested_delivery']=='execute_analysis':
            supported=key in ('power_flow','loss_loading') or (key in ('pv_integration','hosting_capacity') and task=='paired_study')
            if not supported:
                raise ValueError(f'{key}: selected tools prepare models only; explicitly requested execution must be reported unsupported, not moved into downstream_work')
        rows.append(dict(**purpose,**info,analysis_executed=False,
            scope='Purpose guidance and planned model conditions; scientific suitability still needs study-specific evidence'))
    return rows
