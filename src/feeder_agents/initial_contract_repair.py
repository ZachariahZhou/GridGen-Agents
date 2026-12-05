"""Source-grounded initial planning reconciliation and nonblocking design notes."""
import re
import copy
import json
from pathlib import Path

from pydantic import Field, model_validator
from .schemas import StrictModel
from .requirements import Requirement, RequirementLedger
from .tool_json_schema import ToolJsonValue


class CompletedRequirement(Requirement):
    target_field: str | None = Field(...,description='Executable target for supported hard requirements; null only for other dispositions or permissions.')
    expected_value: ToolJsonValue = Field(...,description='The actual typed value, mandatory in every item. Never omit it or copy an empty input value.')

    @model_validator(mode='before')
    @classmethod
    def nonexecuting_values(cls,raw):
        if isinstance(raw,dict) and (raw.get('priority')!='hard' or raw.get('disposition')!='supported'):
            raw=dict(raw);raw.setdefault('target_field',None);raw.setdefault('expected_value',None)
        return raw

    @model_validator(mode='after')
    def executable_binding(self):
        if self.priority=='hard' and self.disposition=='supported' and (not self.target_field or self.expected_value is None):
            raise ValueError('A completed hard binding requires an executable field and non-null value')
        return self


class LedgerCompletion(StrictModel):
    replacements: list[CompletedRequirement] = Field(default_factory=list,max_length=80,
        description='Only incomplete entries, retaining their original IDs and hard priority. Supply exact original-source evidence and executable field/value.')
    additions: list[CompletedRequirement] = Field(default_factory=list,max_length=80,
        description='Missing requirements with new unique IDs and exact source evidence. Never copy existing valid entries.')

    @model_validator(mode='before')
    @classmethod
    def completion_alias(cls,raw):
        if isinstance(raw,dict) and 'incomplete_entries' in raw:
            if 'replacements' in raw:raise ValueError('Duplicate completion field aliases')
            raw=dict(raw);raw['replacements']=raw.pop('incomplete_entries')
        return raw


def incomplete_requirement(item):
    return (item.get('priority')=='hard' and item.get('disposition')=='supported'
            and (not item.get('target_field') or item.get('expected_value') is None))


def needs_contract_completion(raw):
    if not isinstance(raw,dict) or raw.get('status')!='ready' or raw.get('family')!='single_voltage':return False
    if any(raw.get(k) is not None for k in ('base_candidate_hash','edits','ledger_additions')):return False
    ledger=raw.get('ledger')
    return ledger is None or (isinstance(ledger,dict) and isinstance(ledger.get('requirements'),list)
        and any(isinstance(item,dict) and incomplete_requirement(item) for item in ledger['requirements']))


def merge_ledger_completion(raw, packet, request):
    """Append/complete source bindings without authorizing specification edits."""
    if not needs_contract_completion(raw):raise ValueError('No incomplete initial contract')
    from .source_bindings import bind_payload_sources,bind_ledger_sources
    from .requirements import validate_ledger,request_segments
    base,_=bind_payload_sources(raw,request)
    old=base.get('ledger')
    if old is None:
        old=dict(network_kind='distribution',model_family='single_voltage',summary='Source-bound initial requirements',requirements=[])
    items=old['requirements'];by_id={r['id']:r for r in items};changes={}
    if len(by_id)!=len(items):raise ValueError('Duplicate original requirement IDs')
    for new in packet.replacements:
        before=by_id.get(new.id)
        if before is None or not incomplete_requirement(before):raise ValueError('Completion cannot replace a valid binding')
        if new.id in changes:raise ValueError('Duplicate replacement')
        if before['priority']=='hard' and new.priority!='hard':raise ValueError('Completion cannot downgrade a hard requirement')
        changes[new.id]=new.model_dump()
    if any(incomplete_requirement(r) and r['id'] not in changes for r in items):
        raise ValueError('Completion left an existing hard requirement incomplete')
    merged=[changes.get(r['id'],r) for r in items]
    ids=set(by_id)
    for item in packet.additions:
        if item.id in ids:raise ValueError('Duplicate addition or replacement of an existing requirement')
        ids.add(item.id);merged.append(item.model_dump())
    ledger=RequirementLedger.model_validate(dict(old,requirements=merged))
    ledger,_=bind_ledger_sources(ledger,request)
    for item in ledger.requirements:
        item.segment_ids=[i for i,s in enumerate(request_segments(request)) if item.evidence in s or s in item.evidence]
    from .requirement_normalization import complete_closed_source_clauses
    complete_closed_source_clauses(ledger,'single_voltage',request)
    validate_ledger(request,ledger)
    if any(incomplete_requirement(r.model_dump()) for r in ledger.requirements):
        raise ValueError('Completion has no executable target for a hard requirement')
    base['ledger']=ledger.model_dump()
    return base


def align_source_quantities(raw, request):
    """Initial-only scalar assignment from closed positive clauses AND ledger.

    Unknown expressions, conflicting occurrences and mismatched ledger values
    remain errors. Values never come from the current generator defaults.
    """
    from .requirement_contract import canonical
    n=r'([0-9]+(?:\.[0-9]+)?)'
    rules=[('n_buses',r'\bwith exactly ([0-9]+) buses including the source\b',int),
           ('total_kw_min',r'\bThe total constant-power load must be '+n+r' kW\b',float),
           ('total_kw_max',r'\bThe total constant-power load must be '+n+r' kW\b',float),
           ('power_factor',r'\bat '+n+r' lagging power factor\b',float),
           ('voltage_kv',r'\brated at '+n+r' kV line-to-line\b',float),
           ('seed',r'\bUse random seed ([0-9]+) where your implementation supports seeding\b',int)]
    spec=raw.get('single_voltage_spec')
    if not isinstance(spec,dict):return []
    edits=[]
    for field,pattern,cast in rules:
        matches=list(re.finditer(pattern,request,re.I))
        if not matches or len({cast(m[1]) for m in matches})!=1:continue
        value=cast(matches[0][1])
        bindings=[r for r in raw['ledger']['requirements'] if canonical(r.get('target_field') or '')==canonical(field)
                  and r['priority']=='hard']
        accepted_ops={'eq','ge','le'} if field in ('total_kw_min','total_kw_max') else {'eq'}
        if not bindings or any(r.get('operator','eq') not in accepted_ops or type(r.get('expected_value')) not in (int,float)
                               or r['expected_value']!=value for r in bindings):continue
        if spec.get(field)!=value:
            edits.append(dict(field=field,before=spec.get(field),after=value,evidence=matches[0].group()))
            spec[field]=value
    return edits


def complete_initial_contract(raw, request, model, root):
    """One small LLM call; no full-proposal regeneration or physical acceptance."""
    if not needs_contract_completion(raw):return None
    from .structured_planning import StructuredPlanner
    from .source_bindings import bind_payload_sources,bind_proposal_sources,source_catalog
    from .requirement_contract import CAPABILITIES
    from .artifacts import digest,atomic_json
    base,_=bind_payload_sources(raw,request)
    old=(base.get('ledger') or {}).get('requirements',[])
    context=dict(request=request,family='single_voltage',source_catalog=source_catalog(request),
        entries_requiring_completion=[{k:v for k,v in r.items() if v is not None} for r in old if incomplete_requirement(r)],
        protected_entries=[r for r in old if not incomplete_requirement(r)],
        capabilities=CAPABILITIES['single_voltage'],
        target_examples={'n_buses':'integer total including source','voltage_kv':'line-to-line kV',
            'total_kw_min':'fixed total kW lower bound','total_kw_max':'fixed total kW upper bound',
            'power_factor':'positive lagging PF','source_count':'1 for a single upstream supply',
            'pv_ratio':'0 for no distributed generation','scenario.kind':'urban or rural',
            'capability.phase_model':'balanced or unbalanced','operating_topology':'radial',
            'capability.load_model':'constant_power; distinct from load_semantics aggregated/high_voltage_users',
            'deliverables':'contains a list; OpenDSS or MATPOWER permits one supported format',
            'voltage_min_pu':'ge lower voltage limit','voltage_max_pu':'le upper voltage limit',
            'workflow.requirement_preservation':'true','seed':'integer'})
    messages=[('system','Complete only the missing engineering requirement bindings from the immutable user request. '
        'Do not output or redesign a grid specification. Existing valid entries are preserved by code; do not repeat or replace them. '
        'Replace every supplied incomplete entry using the same ID; retain hard priority. Each supported hard requirement needs '
        'an executable target_field, actual typed expected_value and operator. Use exact source quotes or provided references. '
        'Split compound clauses into separate entries as needed. Do not infer requested values from design defaults. '
        'General permission to choose reasonable line parameters is not a demand for a particular catalogue/mode; preserve such permission. '
        'Fixed total load requires both total_kw_min and total_kw_max; do not omit phase, operating topology, voltage or source requirements. '
        'No DG means pv_ratio=0. Validation booleans are true policies requiring later AC verification, not achieved results. '
        'Keep unsupported or contradictory demands explicit instead of weakening them. Output replacements and additions only.'),
        ('human',json.dumps(context,ensure_ascii=False))]
    planner=StructuredPlanner(model,LedgerCompletion,Path(root)/'contract_completion')
    packet=planner.invoke(messages)
    candidate=merge_ledger_completion(base,packet,request)
    scalar_changes=align_source_quantities(candidate,request)
    from .mechanical_planning import normalize_initial_proposal
    from .adaptive_planning import AdaptiveProposal,_compile
    normalized=normalize_initial_proposal(candidate,request)
    proposal=normalized[0] if normalized else AdaptiveProposal.model_validate(candidate)
    proposal=bind_proposal_sources(proposal,request)
    scene_changes=reconcile_initial_scene(proposal,request)
    from .source_review import check_source_numbers
    brief=_compile(proposal.model_copy(deep=True),request)
    if brief['status']!='ready':raise ValueError('Completed ledger requires clarification or is unsupported')
    check_source_numbers(request,brief)
    planner.valid()
    audit=dict(model_calls=1,base_candidate_hash=digest(raw),scalar_changes=scalar_changes,scene_changes=scene_changes,
        representation_normalization=normalized[1] if normalized else None,
        preserved_binding_ids=[r['id'] for r in old if not incomplete_requirement(r)],
        semantic_review_pending=True,physical_validation_pending=True)
    atomic_json(Path(root)/'contract_completion'/'result.json',dict(candidate=proposal.model_dump(),audit=audit))
    return proposal,audit


def reconcile_initial_scene(proposal, request):
    """Reconcile an explicit current scene with an initial default, not a parent."""
    if (proposal.status!='ready' or proposal.family!='single_voltage'
            or proposal.single_voltage_spec is None or proposal.ledger is None
            or proposal.base_candidate_hash is not None or proposal.edits is not None
            or proposal.ledger_additions is not None):
        return []
    match=re.match(r'\s*(?:Generate|Create)\s+(?:one|a)\s+[^.;!?]*?\bfor an? (urban|rural) setting\b',request,re.I)
    if not match:return []
    scene=match[1].lower()
    if {s.lower() for s in re.findall(r'\b(urban|rural)\b',request,re.I)}!={scene}:return []
    from .requirement_contract import canonical
    bound=[r for r in proposal.ledger.requirements if canonical(r.target_field or '')=='scene']
    if not bound or any(r.priority!='hard' or r.disposition!='supported' or r.operator!='eq'
                       or r.expected_value!=scene or r.evidence not in request
                       or not re.search(r'\bfor an? '+scene+r' setting\b',r.evidence,re.I) for r in bound):
        return []
    spec=proposal.single_voltage_spec
    if spec.scenario.kind==scene:return []
    before=spec.scenario.kind
    # Revalidate the entire spec, including consistency with engineering profile.
    payload=spec.model_dump();payload['scenario']['kind']=scene
    try:corrected=type(spec).model_validate(payload)
    except ValueError:return []
    proposal.single_voltage_spec=corrected
    proposal._single_voltage_input.setdefault('scenario',{})['kind']=scene
    return [dict(field='scenario.kind',before=before,after=scene,evidence=[r.evidence for r in bound],
                 reason='Initial specification follows the explicit current-source scene; ledger unchanged.')]


def resolve_default_notes(proposal, request):
    """Move only closed, verifiable generator-choice notes to assumptions."""
    if proposal.family!='single_voltage' or proposal.single_voltage_spec is None:return []
    spec=proposal.single_voltage_spec
    permitted=bool(re.search(r'(?:^|[.!?]\s+)Select reasonable line parameters\.',request,re.I))
    if not permitted:return []
    resolved=[];remaining=[]
    number=r'([0-9]+(?:\.[0-9]+)?)'
    for note in proposal.uncertainties:
        equipment=re.fullmatch(r'Exact conductor type and ampacity catalogue for the '+number+
            r' kV MV lines are not specified by the user; illustrative parameters are used\.',note,re.I)
        allocation=re.fullmatch(r'Exact per-bus load split and line lengths are generator-chosen within the stated segment bounds; '
            r'only the aggregate '+number+r' kW and '+number+r' PF are fixed\.',note,re.I)
        valid=False
        if equipment and float(equipment[1])==spec.voltage_kv:
            valid=not re.search(r'conductor|ampacity|catalog(?:ue)?|linecode|\u5bfc\u7ebf\u578b\u53f7|\u8f7d\u6d41\u91cf|\u76ee\u5f55',request,re.I)
        if allocation and float(allocation[1])==spec.total_kw_min==spec.total_kw_max and float(allocation[2])==spec.power_factor:
            valid=not re.search(r'per[- ]bus|line lengths?|segment bounds?|\u9010\u8282\u70b9|\u9010\u6bcd\u7ebf|\u7ebf\u8def\u957f\u5ea6|\u7ebf\u6bb5\u957f\u5ea6',request,re.I)
        if valid:
            resolved.append(dict(note=note,classification='generator_choice',evidence='Select reasonable line parameters.',
                                 requires_physical_validation=True))
            if note not in proposal.assumptions:proposal.assumptions.append(note)
        else:remaining.append(note)
    proposal.uncertainties=remaining
    return resolved
