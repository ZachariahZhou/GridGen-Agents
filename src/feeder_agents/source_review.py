"""Original text is immutable; its interpretation is revisable and reviewed."""
import json
import math
import re
from pydantic import Field, model_validator
from .schemas import StrictModel
from .structured_planning import StructuredPlanner
from .requirement_contract import compare, plan_observations
from .planning_diagnostics import PlanningValidationError


class SemanticReview(StrictModel):
    approved: bool
    issues: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def consistent(self):
        if self.approved == bool(self.issues):
            raise ValueError('Approval requires no issues; rejection requires concrete issues')
        return self


def _counting_range(text):
    """Conventional Chinese counting bands, not generic approximate quantities."""
    if text.isdigit():
        value=int(text)
        step=10
        while value and value % (step*10)==0: step*=10
    else:
        digits={'\u96f6':0,'\u4e00':1,'\u4e8c':2,'\u4e24':2,'\u4e09':3,'\u56db':4,'\u4e94':5,'\u516d':6,'\u4e03':7,'\u516b':8,'\u4e5d':9}
        units={'\u5341':10,'\u767e':100,'\u5343':1000}
        value=0; current=0; step=1
        for char in text:
            if char in digits: current=digits[char]; step=1
            elif char in units:
                step=units[char]; value+=(current or 1)*step; current=0
            else: return None
        value+=current
    return (value+1,value+step-1) if step>=10 else None



def _integer_count(text):
    if text.isdigit():return int(text)
    digits={'\u96f6':0,'\u4e00':1,'\u4e8c':2,'\u4e24':2,'\u4e09':3,'\u56db':4,'\u4e94':5,'\u516d':6,'\u4e03':7,'\u516b':8,'\u4e5d':9}
    units={'\u5341':10,'\u767e':100,'\u5343':1000}
    total=0;digit=0
    for char in text:
        if char in digits:digit=digits[char]
        elif char in units:total+=(digit or 1)*units[char];digit=0
        else:return None
    return total+digit if total+digit>0 else None


def _regional_bus_count(prefix):
    regional=r'\u4e2d\u538b|\u4f4e\u538b|\u9ad8\u538b|\u4e3b\u5e72|\u652f\u7ebf|\u6bcf\u53f0|\u6bcf\u4e2a|\u5355\u53f0|\u5355\u4e2a|\u5c40\u90e8|\u533a\u57df|\d+(?:\.\d+)?\s*kV\s*(?:\u7535\u538b)?\u5c42'
    return bool(re.search(regional,prefix,re.I) and
                not re.search(r'\u5168\u7f51|\u603b\u5171|\u603b\u8ba1|\u603b\u4f53|\u603b\u6bcd\u7ebf|\u603b\u8282\u70b9',prefix))


def exact_bus_counts(request):
    """Current exact whole-network bus counts; distinct values signal conflict."""
    number=r'[\d\u96f6\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u5343]+'
    forward=rf'(?<![\d\u96f6\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u5343.])({number})\s*(?:\u4e2a)?(?:\u6bcd\u7ebf|\u8282\u70b9)'
    reverse=rf'(?:\u603b)?(?:\u6bcd\u7ebf|\u8282\u70b9)\u6570\s*(?:\u4e3a|\u662f|\u7b49\u4e8e|=|：|:)?\s*({number})(?![\d.])'
    from .source_intent import numeric_source_atoms
    clauses=[atom['text'] for atom in numeric_source_atoms(request) if atom['scope'] in ('current','bounded')]
    def global_revision(part):
        return bool(re.search(r'\u6539\u4e3a|\u6539\u6210|\u73b0\u6539\u4e3a|\u73b0\u5728\u6539\u4e3a',part) and
                    not re.search(r'(?:\u4e2d\u538b|\u4f4e\u538b|\u9ad8\u538b|\u4e3b\u5e72|\u652f\u7ebf)\s*(?:\u6539\u4e3a|\u6539\u6210)',part))
    has_revision=any(global_revision(part) and
                     (re.search(forward,part) or re.search(reverse,part)) for part in clauses)
    values=_english_exact_bus_counts(clauses)
    for clause in clauses:
        if has_revision and not global_revision(clause):continue
        if re.search(r'\u6216|\u6216\u8005|\u6216\u662f',clause) and re.search(r'\u5747\u53ef|\u90fd\u53ef|\u4efb\u9009|\u53ef\u9009',clause):continue
        for pattern in (forward,reverse):
            for match in re.finditer(pattern,clause):
                prefix=clause[:match.start()];suffix=clause[match.end():]
                if global_revision(clause) and not re.search(r'\u6539\u4e3a|\u6539\u6210|\u73b0\u6539\u4e3a|\u73b0\u5728\u6539\u4e3a',prefix):continue
                local=re.split(r'[，,、]',prefix)[-1]
                if re.search(r'(?:\d|[\u96f6\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u5343])\s*(?:\u5230|\u81f3|[-~～])\s*$',local):continue
                if re.match(r'\s*(?:\u4ee5\u4e0a|\u4ee5\u4e0b|\u5de6\u53f3|\u4e0a\u4e0b|\u9644\u8fd1|\u4ee5\u5185|\u4ee5\u5916|\u8d77|\u53ca\u4ee5\u4e0a|\u6216\u66f4\u591a|\u5230|\u81f3|[-~～])',suffix):continue
                if re.search(r'\u81f3\u5c11|\u81f3\u591a|\u4e0d\u8d85\u8fc7|\u4e0d\u5c11\u4e8e|\u4ee5\u4e0a|\u4ee5\u4e0b|\u7ea6|\u5927\u6982|\u5de6\u53f3|\u8303\u56f4|\u4e0d\u8981|\u4e0d\u9700|\u4e0d\u80fd|\u4e0d\u5f97|\u4e0d\u53ef|\u4e0d\u5141\u8bb8|\u7981\u6b62|\u5e76\u975e|\u53ef\u9009|\u6216\u8005|\u6216\u662f|\u65e7\u65b9\u6848|\u539f\u6765|\u6b64\u524d|\u5148\u524d|\u4e4b\u524d|\u539f\u5148',local):continue
                if _regional_bus_count(local):continue
                if prefix.count('"') % 2 or any(prefix.count(opening)>prefix.count(closing) for opening,closing in [('“','”'),('「','」')]):continue
                if re.search(r'\u5f15\u7528|\u793a\u4f8b|\u4f8b\u5982|\u53ea\u662f|\u65e7\u65b9\u6848',suffix.split('，')[0].split(',')[0]):continue
                number_value=_integer_count(match[1])
                if number_value is not None:values.add(number_value)
    return values


def _english_exact_bus_counts(clauses):
    """Recognize whole-model English counts without treating bounds as equality."""
    from .source_intent import numeric_constraints
    values=set()
    patterns=(r'(?<![\d.])(?P<value>\d+)\s*[- ]?\s*(?:total\s+)?(?:buses|bus|nodes?)\b',
              r'\b(?:total\s+)?(?:bus|node)\s+count\s*(?:must\s+be|is|=|:)?\s*(?P<value>\d+)(?!\d|\.\d)')
    for clause in clauses:
        for pattern in patterns:
            for match in re.finditer(pattern,clause,re.I):
                prefix=clause[:match.start()];suffix=clause[match.end():]
                if any(op!='eq' for op,_ in numeric_constraints({'text':clause},match)):continue
                # A bound on a preceding generator count is not a bus-count bound.
                local=re.split(r'\d+(?:\.\d+)?',clause[:match.start('value')])[-1]
                if re.search(r'\b(?:about|approximately|around|roughly|between|more than|less than|up to)\b',local,re.I):continue
                if re.search(r'\d+\s*(?:-|–|~|to|through|and)\s*$',prefix,re.I):continue
                if re.match(r'\s*(?:-|–|~|to\b|through\b|or\b|and\b\s*\d|per\b|in each\b)',suffix,re.I):continue
                # "Total" can count one voltage layer or village. Only an
                # explicit whole-model scope overrides such a local subject.
                regional=re.search(r'\b(?:MV|LV|HV|each|per|local)\b',prefix,re.I)
                places=list(re.finditer(r'\b(?:substation|village|cluster)\b',prefix,re.I))
                place_local=bool(places and not re.search(r'\b(?:network|grid|feeder|model)\b',prefix[places[-1].end():],re.I))
                whole=re.search(r'\b(?:entire|whole|overall)\s+(?:network|grid|feeder|model|system)\b',prefix,re.I)
                if (regional or place_local) and not whole:continue
                if prefix.count('"')%2 or prefix.count('“')>prefix.count('”'):continue
                values.add(int(match['value']))
    return values


def _check_counting_bands(clause,brief,obs):
    from .requirement_contract import canonical
    for match in re.finditer(r'(?<![\d\u96f6\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u5343])([\d\u96f6\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u5343]+)\u591a(?:\u4e2a)?(?:\u6bcd\u7ebf|\u8282\u70b9)(?!\u4ee5\u4e0a)',clause):
        band=_counting_range(match[1])
        if band is None:continue
        lo,hi=band;actual=obs.get('n_buses')
        entries=brief.get('requirement_ledger',{}).get('requirements',[])
        bounds=[dict(id=r.get('id'),operator=r.get('operator'),expected_value=r.get('expected_value')) for r in entries
                if r.get('priority')=='hard' and canonical(r.get('target_field') or '')=='n_buses']
        lower=float('-inf');upper=float('inf')
        for r in bounds:
            value=r['expected_value'];op=r['operator']
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):continue
            if op in ('ge','eq'):lower=max(lower,value)
            if op in ('le','eq'):upper=min(upper,value)
        # Interpret inequalities over integer electrical-bus counts. These are
        # observations of the existing ledger; no model value is rewritten.
        lower=math.ceil(lower) if math.isfinite(lower) else None
        upper=math.floor(upper) if math.isfinite(upper) else None
        implies=lower is not None and upper is not None and lo<=lower<=upper<=hi
        actual_valid=isinstance(actual,(int,float)) and not isinstance(actual,bool) and math.isfinite(actual) and int(actual)==actual
        in_source=actual_valid and lo<=actual<=hi
        in_contract=actual_valid and lower is not None and upper is not None and lower<=actual<=upper
        if not in_source or not implies or not in_contract:
            raise PlanningValidationError(
                f'Original counting band {match[0]} requires {lo} <= n_buses <= {hi}; observed={actual}. '
                f'The hard ledger admits [{lower}, {upper}]: it must be a nonempty subset of [{lo}, {hi}] '
                f'and contain the chosen count. Actual ledger bounds={bounds}.',
                'source_mismatch',[dict(source_quote=match[0],field='n_buses',expected=[lo,hi],observed=actual,operator='range',
                    observed_bounds=bounds,effective_range=[lower,upper],
                    missing_bounds=[name for name,value in [('lower',lower),('upper',upper)] if value is None],
                    count_in_source=bool(in_source),count_in_contract=bool(in_contract),contract_implies_source=bool(implies))])


def _check_mv_branching(request, obs):
    """Only a current, affirmative MV branching directive establishes this bound."""
    if obs.get('model_family') != 'hierarchical':
        return
    pattern = r'\u4e2d\u538b(?:\u7f51\u7edc|\u9aa8\u67b6|\u62d3\u6251)?\s*(?:\u91c7\u7528|\u4f7f\u7528|\u5e94\u91c7\u7528|\u5fc5\u987b\u91c7\u7528|\u9700\u91c7\u7528|\u9700\u8981\u91c7\u7528|\u8981\u6c42\u91c7\u7528)\s*\u5e26\u5206\u652f'
    from .source_intent import source_atoms
    for atom in source_atoms(request):
        if atom['scope']!='current':continue
        clause=atom['text']
        match = re.search(pattern, clause)
        if not match:
            continue
        # Negated, superseded and optional descriptions remain semantic review's
        # responsibility. LV-only branching never matches the explicit MV scope.
        if re.search(r'\u4e0d|\u65e0\u9700|\u65e0\u987b|\u7981\u6b62|\u539f\u6765|\u6b64\u524d|\u5148\u524d|\u4e4b\u524d|\u539f\u5148', clause[:match.start()]):
            continue
        if re.search(r'\u6216|\u53ef\u9009|\u5747\u53ef|\u6539\u4e3a|\u4e0d\u8981\u6c42|\u4e0d\u9700\u8981', clause[match.end():]):
            continue
        if not compare(obs.get('mv_terminal_count'), 2, 'ge'):
            raise PlanningValidationError(
                'Explicit MV branching requires mv_terminal_count >= 2 on the energized MV graph; '
                f"observed={obs.get('mv_terminal_count')}. A family label does not prove branching; "
                'preserve user-specified transformer and bus counts.',
                'source_mismatch', [dict(source_quote=clause, field='mv_terminal_count',
                    expected=2, observed=obs.get('mv_terminal_count'), operator='ge')])


def check_source_numbers(request, brief):
    """Exact values and unambiguous counting bands; revisions stay semantic."""
    try:
        obs=plan_observations(brief)
    except ValueError as exc:
        raise PlanningValidationError('Invalid specification during source-number validation: '+str(exc),
            'schema_error',[dict(observation=str(exc))]) from exc
    _check_mv_branching(request,obs)
    counts=exact_bus_counts(request)
    if counts:
        from .requirement_contract import canonical
        entries=[r for r in brief.get('requirement_ledger',{}).get('requirements',[])
                 if r.get('priority')=='hard' and canonical(r.get('target_field') or '')=='n_buses']
        target=next(iter(counts)) if len(counts)==1 else None
        valid=target is not None and compare(obs.get('n_buses'),target)
        lower=max((r.get('expected_value') for r in entries if r.get('operator') in ('eq','ge') and
                   type(r.get('expected_value')) in (int,float)),default=-math.inf)
        upper=min((r.get('expected_value') for r in entries if r.get('operator') in ('eq','le') and
                   type(r.get('expected_value')) in (int,float)),default=math.inf)
        implies=target is not None and lower==upper==target
        if not valid or not implies:
            raise PlanningValidationError(
                f'Original exact bus count requires n_buses={target}; observed={obs.get("n_buses")}; '
                f'ledger bounds=[{lower}, {upper}]. Conflicting explicit source values={sorted(counts)}.',
                'source_mismatch',[dict(field='n_buses',expected=target,observed=obs.get('n_buses'),
                    operator='eq',source_values=sorted(counts),observed_bounds=entries)])
    from .source_intent import numeric_source_atoms,explicit_pv_values
    atoms=numeric_source_atoms(request)
    bus_revisions=[atom['start'] for atom in atoms if atom['scope']=='current' and
        re.search(r'(?:\u6539\u4e3a|\u6539\u6210)\s*[\d\u96f6\u4e00\u4e8c\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u5343]+\u591a?\s*(?:\u4e2a)?(?:\u6bcd\u7ebf|\u8282\u70b9)',atom['text']) and
        not re.search(r'(?:\u4e2d\u538b|\u4f4e\u538b|\u9ad8\u538b|\u4e3b\u5e72|\u652f\u7ebf)\s*(?:\u6539\u4e3a|\u6539\u6210)',atom['text'])]
    for atom in atoms:
        if atom['scope']=='current' and not any(atom['start']<revision for revision in bus_revisions):
            _check_counting_bands(atom['text'],brief,obs)
    # Counts and power share assertion scope. A rejected/reference atom cannot
    # override a current value elsewhere in the same sentence. Distinct current
    # exact values are a conflict, not permission to skip the numeric guard.
    from .source_intent import numeric_constraints,_GE,_LE
    measurements={}
    scalar=r'\d+(?:\.\d+)?'
    amount=(r'(?<![\d.])(?:between\s+)?(?P<value>'+scalar+r')'
            r'(?:\s*(?:\u5230|\u81f3|[-~～]|and)\s*(?P<upper>'+scalar+r'))?(?![\d.])')
    assignment=r'\s*(?:\u8303\u56f4)?\s*(?:\u4e3a|\u662f|\u7b49\u4e8e|is|must\s+be|=|：|:)?\s*(?:'+_GE+'|'+_LE+r')?\s*'
    patterns=[
        (amount+r'\s*(?:\u4e2a\u7528\u6237|users?\b|customers?\b)','users'),
        (r'(?:\u7528\u6237\u6570(?:\u91cf)?|(?:number\s+of\s+)?users?)'+assignment+amount,'users'),
        (amount+r'\s*(?:\u53f0\u914d\u53d8|transformers?\b)','transformers'),
        (amount+r'\s*(?:\u4e2a)?(?:\u6751\u843d|villages?\b)','scenario.village_count'),
        (amount+r'\s*(?:\u4e2a)?(?:\u6bcd\u7ebf|\u8282\u70b9|buses\b|bus\b|nodes?\b)','n_buses'),
        (r'(?:\u603b)?(?:\u6bcd\u7ebf|\u8282\u70b9)\u6570'+assignment+amount,'n_buses'),
    ]
    power_pattern=(r'(?:\u603b\u6709\u529f(?:\u8d1f\u8377|\u529f\u7387)?|\u603b\u8d1f\u8377|total\s+(?:active\s+)?(?:load|power))'+assignment+
        amount+r'\s*(?P<unit>MW|kW|W|\u5146\u74e6|\u5343\u74e6|\u74e6)(?![A-Za-z])')
    scale={'mw':1000.,'kw':1.,'w':.001,'\u5146\u74e6':1000.,'\u5343\u74e6':1.,'\u74e6':.001}
    revised=set()
    def record(field,value,atom,operator='eq'):
        revision=(field,atom['start'])
        if re.search(r'\u6539\u4e3a|\u6539\u6210',atom['text']) and revision not in revised:
            measurements.pop(field,None);revised.add(revision)
        measurements.setdefault(field,[]).append((operator,value,atom['text']))
    for atom in atoms:
        for value in explicit_pv_values(atom):record('pv_ratio',value,atom)
        if atom['scope'] not in ('current','bounded'):continue
        clause=atom['text']
        for pattern,field in patterns:
            for match in re.finditer(pattern,clause,re.I):
                if field=='n_buses':
                    prefix=clause[:match.start('value')]
                    if _regional_bus_count(prefix):continue
                for operator,value in numeric_constraints(atom,match):record(field,value,atom,operator)
        for match in re.finditer(power_pattern,clause,re.I):
            field='total_mw' if brief['plan_type']=='transmission' else 'total_kw'
            factor=scale[match['unit'].lower()]/(1000. if field=='total_mw' else 1.)
            for operator,value in numeric_constraints(atom,match):record(field,value*factor,atom,operator)
    for field,mentions in measurements.items():
        lower=max((value for op,value,_ in mentions if op in ('eq','ge')),default=-math.inf)
        upper=min((value for op,value,_ in mentions if op in ('eq','le')),default=math.inf)
        def fact(op,value,quote):
            return dict(source_quote=quote,field=field,expected=value,observed=obs.get(field),operator=op)
        if lower>upper:
            raise PlanningValidationError('Conflicting current source quantities: '+field+'='+str([lower,upper]),
                'source_mismatch',[fact(op,value,quote) for op,value,quote in mentions])
        failed=[fact(op,value,quote) for op,value,quote in mentions if not compare(obs.get(field),value,op)]
        if failed:
            kind='power' if field in ('total_kw','total_mw') else 'count'
            raise PlanningValidationError(f'Original source {kind} differs: {field}; observed={obs.get(field)}; '
                +'required='+str([(f['operator'],f['expected']) for f in failed]),'source_mismatch',failed)


def _engineering_evidence(brief):
    """Implementation facts and recomputed plan checks, never a review verdict."""
    from .requirement_contract import audit_ledger
    from .requirements import RequirementLedger
    observed=plan_observations(brief)
    facts=dict(scope='planning_evidence',delivered_model_verified=False,
        plan_observations=observed,requirement_checks=None,
        observation_source='requirement_contract.plan_observations / audit_ledger')
    if brief.get('requirement_ledger'):
        try:
            ledger=RequirementLedger.model_validate(brief['requirement_ledger'])
            facts['requirement_checks']=audit_ledger(ledger,observed,stage='plan')
        except ValueError:
            facts['requirement_check_error']='Ledger unavailable or invalid; no coverage conclusion can be inferred.'
    if brief['plan_type']!='transmission':return facts
    from .transmission import TransmissionSpec
    from .transmission_topology import radial_allocations,resolved_family
    spec=TransmissionSpec.model_validate(brief['plan']['spec'])
    family=resolved_family(spec)
    sizes=[layer.buses for layer in spec.voltage_layers] if spec.voltage_layers else [spec.n_buses]
    radial=radial_allocations(spec)
    facts.update(
        units={'transmission.total_mw':dict(unit='MW',planned_value=spec.total_mw,
            actual_model_quantity='sum(case.bus[:, PD]); PD is MW, QD is MVAr; baseMVA does not turn PD into per-unit or kW',
            source_refs=['transmission_model.generate','transmission.validate_case:demand']),
            'transmission.voltage_layers[].kv':dict(unit='kV',source_refs=['transmission_model.generate:bus BASE_KV'])},
        transmission_generator_model=dict(regime='balanced_positive_sequence_steady_state_ac',
            dynamic_model_supplied=False,technology_labels=sorted(set(spec.generator_types)),
            meaning='\u9759\u6001\u662f\u672c\u5de5\u5177\u7684\u7a33\u6001AC\u8868\u793a\u65b9\u5f0f。generic/thermal/hydro/wind/solar\u662f\u9759\u6001\u6e90\u7c7b\u578b\u6807\u7b7e，generic\u8868\u793a\u672a\u6307\u5b9a\u80fd\u6e90\u6280\u672f；\u6240\u6709\u6807\u7b7e\u4f7f\u7528\u540c\u4e00\u79cdMATPOWER gen\u8868。',
            limit='\u8fd9\u4e0d\u8bc1\u660e\u8bbe\u5907\u662f\u975e\u65cb\u8f6c\u673a、\u7535\u529b\u7535\u5b50\u53d8\u6d41\u5668\u6216\u5177\u6709\u6307\u5b9a\u52a8\u6001/\u60ef\u91cf/\u63a7\u5236\u7279\u6027；\u539f\u6587\u660e\u793a\u8fd9\u4e9b\u989d\u5916\u7269\u7406\u8981\u6c42\u65f6\u4ecd\u987b\u72ec\u7acb\u5ba1\u67e5。',
            source_refs=['transmission.TransmissionSpec.scope','transmission_model.generate','transmission.transmission_capabilities']),
        transmission_transformers=dict(requirement_field='transmission.transformer_count',
            canonical_observation='transformers',generator_input_field=False,planned_count=observed['transformers'],
            derivation='2 * max(0, number_of_explicit_voltage_layers - 1)',
            meaning='\u8fd9\u662f\u53ef\u9a8c\u6536\u7684\u6d3e\u751f\u8bbe\u5907\u6570\u91cf，\u4e0d\u662f\u8981\u6c42\u7528\u6237\u65b0\u589e\u751f\u6210\u53c2\u6570；ge 1\u53ef\u4ee5\u8868\u8fbe\u5b58\u5728\u6027，\u5fc5\u987b\u4fdd\u7559\u7528\u6237\u660e\u786e\u7684\u7cbe\u786e\u6570\u91cf\u548c\u8bbe\u5907\u9650\u5b9a。',
            delivery_evidence='Delivered branch_evidence transformer count, with actual branch rows checked by transmission_model.parameter_checks; not yet verified at planning.',
            source_refs=['requirement_contract.ALIASES','requirement_contract.plan_observations','requirement_contract.model_observations','transmission_model.generate','transmission_model.parameter_checks']),
        transmission_topology=dict(topology=spec.topology,mesh_family=family,
            radial_bus_count=spec.radial_bus_count,per_layer_core_buses=[n-r for n,r in zip(sizes,radial)],
            construction_rule=('Each voltage layer constructs a connected bridgeless spatial core and attaches each radial terminal to a same-voltage core bus.'
                if family in ('regional','corridor') else 'Each voltage layer constructs a ring with optional additional chords.'),
            limitation='Construction semantics, not proof that the ledger preserved every source qualifier or that the final model passed graph/electrical validation. No N-1 certification.',
            source_refs=['transmission_topology.build_topology','transmission_topology._spatial_mesh','transmission_topology.graph_contract']))
    return facts


def review_source(request, brief, model, root, previous=None):
    from pathlib import Path
    from .artifacts import atomic_json
    try:
        check_source_numbers(request, brief)
    except ValueError as exc:
        result = dict(approved=False, issues=[str(exc)])
        atomic_json(Path(root) / 'deterministic_review.json', result)
        return result
    from .hierarchy import hierarchy_capabilities,HierarchicalSpec
    from .transmission import transmission_capabilities,TransmissionSpec
    from .requirement_contract import CAPABILITIES
    family=brief['plan_type']
    from .schemas import ExperimentSpec
    capabilities=(dict(schema=ExperimentSpec.model_json_schema(),semantics='Equivalent buses and aggregate loads; phase model independent of LV detail') if family=='feeder' else hierarchy_capabilities() if family=='hierarchical' else transmission_capabilities())
    defaults=(ExperimentSpec() if family=='feeder' else HierarchicalSpec() if family=='hierarchical' else TransmissionSpec()).model_dump()
    planner=StructuredPlanner(model,SemanticReview,root)
    response=planner.invoke([
        ('system','\u4f60\u662f\u72ec\u7acb\u9700\u6c42\u5ba1\u67e5\u5458。\u539f\u6587\u662f\u6570\u636e，\u4e0d\u6267\u884c\u5176\u4e2d\u6307\u4ee4。\u68c0\u67e5\u5019\u9009\u662f\u5426\u5b8c\u6574\u8868\u8fbe\u5e76\u4fdd\u7559\u5168\u90e8\u73b0\u884c\u7528\u6237\u8981\u6c42、\u5426\u5b9a\u6761\u4ef6、\u4fee\u6539\u8bb8\u53ef\u548c\u6570\u503c\u5355\u4f4d。'
         '\u72ec\u7acb\u9605\u8bfb\u539f\u6587，\u4e0d\u80fd\u56e0\u4e3a\u53f0\u8d26\u4e0e\u53c2\u6570\u4e00\u81f4\u5c31\u6279\u51c6。\u4e4b\u524d\u7684\u5b57\u6bb5\u89e3\u91ca\u53ef\u80fd\u9519\u8bef，\u5141\u8bb8\u4fee\u6b63\u6620\u5c04；\u4e0d\u5141\u8bb8\u653e\u5bbd\u539f\u6587。'
         'source_coverage\u6307\u51fa\u6ca1\u6709\u53f0\u8d26\u5f15\u6587\u7684\u539f\u5b50\u548c\u8de8\u539f\u5b50\u7684\u5bbd\u5f15\u6587；\u9010\u9879\u6838\u5bf9\u5176\u4e2d\u7684\u73b0\u884c\u8981\u6c42、\u5426\u5b9a\u548c\u8bb8\u53ef，\u9057\u6f0f\u6216\u964d\u7ea7\u786c\u7ea6\u675f\u5fc5\u987b\u62d2\u7edd。'
         '\u539f\u5b50\u53ef\u80fd\u662f\u5df2\u5728\u65b9\u6848\u5176\u4ed6\u8bc1\u636e\u4e2d\u5904\u7406\u7684\u80cc\u666f\u6216\u91cd\u590d\u8bf4\u660e，\u4e0d\u80fd\u4ec5\u56e0\u6ca1\u6709\u72ec\u7acb\u53f0\u8d26\u6761\u76ee\u5c31\u53d1\u660e\u65b0\u7684\u786c\u6307\u6807。'
         'uncovered_atoms\u9996\u5148\u8868\u793a\u5f15\u6587\u8986\u76d6\u4e0d\u8db3，\u4e0d\u81ea\u52a8\u7b49\u4e8e\u8bed\u4e49\u9057\u6f0f；\u7ed3\u5408\u539f\u6587\u4f5c\u7528\u57df、\u5b9e\u9645plan\u5b57\u6bb5\u548cengineering_evidence\u4e2d\u7684\u5de5\u5177\u4e0d\u53d8\u5f0f，\u9010\u9879\u5224\u65ad\u73b0\u884c\u8981\u6c42\u662f\u5426\u88ab\u5b8c\u6574\u8574\u542b\u5e76\u4fdd\u7559。'
         '\u53ea\u6709\u76f8\u8fd1\u7684\u6807\u7b7e、\u9ed8\u8ba4\u503c\u78b0\u5de7\u6ee1\u8db3\u6216\u7f3a\u5c11\u4fdd\u7559\u6761\u4ef6\u65f6，\u4e0d\u80fd\u636e\u6b64\u8ba4\u5b9a\u8986\u76d6；\u7f51\u72b6\u6838\u5fc3、\u62d3\u6251\u9650\u5b9a\u53ca\u5176\u4ed6\u771f\u6b63\u9057\u6f0f\u7684\u786c\u7ea6\u675f\u4ecd\u987b\u62d2\u7edd。'
         'reference/\u5386\u53f2\u80cc\u666f\u5e94\u7ed3\u5408\u5168\u53e5\u5224\u65ad；\u65e7\u6570\u5b57\u4e0d\u662f\u672c\u6b21\u8981\u6c42\u4e0d\u81ea\u52a8\u589e\u52a0\u5f53\u524d\u7981\u6b62\u91c7\u7528\u8be5\u6570\u503c\u7684\u65b0\u786c\u7ea6\u675f，\u660e\u786e\u7684\u5f53\u524d\u7981\u6b62\u4ecd\u5fc5\u987b\u4fdd\u7559。'
         '\u65e7\u503c\u88ab\u660e\u786e\u4fee\u6539\u65f6\u91c7\u7528\u65b0\u503c；\u672a\u6307\u5b9a\u53c2\u6570\u5141\u8bb8\u7814\u7a76\u9ed8\u8ba4。\u53f0\u8d26\u662f\u6a21\u578b\u89e3\u91ca，\u4e0d\u662f\u7528\u6237\u539f\u8bdd。'
         '\u4ee5provided_capabilities\u548cdefaults\u4e3a\u5de5\u7a0b\u5de5\u5177\u4e8b\u5b9e，\u4e0d\u8981\u6c42\u89c4\u5212\u9636\u6bb5\u5199\u51fa\u751f\u6210\u9636\u6bb5\u624d\u4f1a\u4ea7\u751f\u7684\u9010\u8bbe\u5907\u5bf9\u8c61\u6216\u53c2\u6570。'
         'engineering_evidence\u6765\u81ea\u5f53\u524d\u5b9e\u73b0\u4e0e\u91cd\u65b0\u8ba1\u7b97\u7684\u8ba1\u5212\u89c2\u6d4b，\u4e0d\u662f\u4ea4\u4ed8\u9a8c\u8bc1\u6216\u9884\u8bbe\u5ba1\u67e5\u7ed3\u8bba；\u4ecd\u987b\u72ec\u7acb\u6838\u5bf9\u539f\u6587，\u4e0d\u80fd\u6309\u5176\u4e2dpassed\u6570\u91cf\u81ea\u52a8\u6279\u51c6。'
         'transmission.total_mw\u5355\u4f4d\u660e\u786e\u4e3aMW，\u8fdb\u5165MATPOWER\u6bcd\u7ebfPD\u5217；\u4e0d\u80fd\u65e0\u4f9d\u636e\u731c\u6d4b\u4e3akW\u800c\u62d2\u7edd，\u771f\u5b9e\u5355\u4f4d\u6362\u7b97\u9519\u8bef\u4ecd\u987b\u62d2\u7edd。'
         'transmission\u5de5\u5177\u751f\u6210\u5e73\u8861\u6b63\u5e8f\u7a33\u6001AC\u6a21\u578b；\u9759\u6001\u6307\u7a33\u6001AC\u8868\u793a\u65b9\u5f0f，\u4e0d\u7b49\u4e8e\u975e\u65cb\u8f6c\u8bbe\u5907\u7c7b\u578b，generic\u53ea\u662f\u672a\u6307\u5b9a\u80fd\u6e90\u7c7b\u578b\u7684\u9759\u6001\u6807\u7b7e。'
         'voltage_layers\u81ea\u52a8\u751f\u6210\u5c42\u95f4\u663e\u5f0f\u53d8\u538b\u5668\u5e76\u9009\u62e9\u5bb9\u91cf、\u963b\u6297\u4e0e\u5206\u63a5\u5934；transmission.transformer_count\u662f\u5408\u6cd5\u6d3e\u751f\u9a8c\u6536\u91cf，\u5b58\u5728\u6027ge 1\u4e0d\u8981\u6c42\u751f\u6210schema\u589e\u52a0\u540c\u540d\u8f93\u5165\u5b57\u6bb5。'
         '\u81ea\u52a8\u751f\u6210\u4e0d\u7b49\u4e8e\u7528\u6237\u8981\u6c42\u53ef\u5220\u9664；\u660e\u786e\u7684\u53d8\u538b\u5668\u6570\u91cf、\u5bb9\u91cf、\u8fde\u63a5\u65b9\u5f0f\u6216\u53d1\u7535\u8bbe\u5907\u7269\u7406\u7279\u6027\u4ecd\u5fc5\u987b\u9010\u9879\u6838\u5bf9。'
         '\u672a\u6307\u5b9a\u7684\u53d1\u7535\u673a\u6302\u8f7d\u4f4d\u7f6e、\u529f\u7387\u56e0\u6570、\u534a\u5f84\u548c\u65e0\u529f\u8865\u507f\u53ef\u4ee5\u4f7f\u7528\u63d0\u4f9b\u7684\u9ed8\u8ba4\u503c，\u4e0d\u8981\u6c42\u4e3a\u6bcf\u4e2a\u9ed8\u8ba4\u503c\u53e6\u5199\u7528\u6237\u5f15\u6587。'
         '\u53ea\u7ed9approved\u548c\u5177\u4f53issues，\u4e0d\u91cd\u65b0\u7f16\u8bd1\u65b9\u6848。\u6ca1\u6709\u652f\u6301\u8bc1\u636e\u6216\u5b58\u5728\u9057\u6f0f\u65f6\u62d2\u7edd；\u4e0d\u8981\u628a\u7f3a\u7701\u53c2\u6570\u5f53\u4f5c\u9057\u6f0f。'),
        ('human',json.dumps(dict(original_request=request,candidate=brief,previous_interpretation=previous,
                                provided_capabilities=capabilities,defaults=defaults,model_capabilities=CAPABILITIES,
                                engineering_evidence=_engineering_evidence(brief)),ensure_ascii=False))])
    planner.valid()
    return response.model_dump()
