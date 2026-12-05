"""Source-bound language compilation for the aggregate native DSS generator."""
from pathlib import Path
from typing import Any
import json,re,hashlib
from pydantic import BaseModel,ConfigDict,Field
from .native_distribution import NativeDistributionSpec,native_capabilities,generate_native,dump
from .structured_planning import StructuredPlanner

class SourceBinding(BaseModel):
    model_config=ConfigDict(extra='forbid')
    field:str
    evidence:str=Field(min_length=1)
    value:Any
class UnsupportedEvidence(BaseModel):
    model_config=ConfigDict(extra='forbid')
    reason:str=Field(min_length=1)
    evidence:str=Field(min_length=1,description='Verbatim requested condition this route cannot meet; not unused capabilities.')

class NativePlan(BaseModel):
    model_config=ConfigDict(extra='forbid')
    spec:NativeDistributionSpec|None=None
    bindings:list[SourceBinding]=Field(default_factory=list)
    unsupported:list[str]=Field(default_factory=list)
    unsupported_evidence:list[UnsupportedEvidence]=Field(default_factory=list)
    assumptions:list[str]=Field(default_factory=list)

def explicit_native_constraints(request):
    """Conservative guard for recognized English numerical forms and frequency units.

    This supplements the LLM ledger, never silently edits it. Ambiguous/conflicting
    extracted values are rejected. Unrecognized phrasing remains a ledger task;
    this finite parser is not claimed to understand arbitrary human language.
    """
    number=r'([0-9]+(?:\.[0-9]+)?)'
    patterns={
      'n_buses':r'(?:exactly\s+)?'+number+r'\s+(?:compiled\s+|total\s+)?buses\b',
      'occupied_load_buses':number+r'\s+occupied\s+load\s+buses',
      'voltage_kv':r'(?:primary(?:\s+line-to-line)?(?:\s+voltage)?|nominal\s+line-to-line\s+voltage)\s*(?:is\s*)?'+number+r'\s*kV',
      'frequency_hz':number+r'\s*Hz\b',
      'total_kw':number+r'\s*kW\b',
      'total_kvar':r'\band\s+'+number+r'\s*kvar\b',
      'single_phase_laterals':number+r'\s+single[- ]phase\s+lateral\s+lines',
      'two_phase_laterals':number+r'\s+two[- ]phase\s+lateral\s+lines',
      'regulator_banks':number+r'\s+regulator\s+banks?\b',
      'capacitor_kvar':r'capacitor\s+banks?\s+(?:totalling|totaling|total)\s*'+number+r'\s*kvar',
      'secondary_kv':number+r'\s*kV\s+secondary\s+bus',
      'seed':r'\bseed\s*'+number,
    }
    patterns.update(source_voltage_pu=r'source voltage is\s*'+number+r'\s*p\.?u',source_mvasc3=r'source three-phase short-circuit strength is\s*'+number+r'\s*MVA',trunk_fraction=r'trunk fraction is\s*'+number)
    result={}
    def assign(field,values):
        if not values:return
        numbers={float(v) for v in values}
        if len(numbers)>1:raise ValueError('Conflicting explicit source values for '+field)
        result[field]=next(iter(numbers))
    for field,pattern in patterns.items():assign(field,re.findall(pattern,request,re.I))
    for a,b in re.findall(r'total\s+physical\s+line\s+length[^.]*?between\s*'+number+r'\s*(?:and|to|–|-)\s*'+number+r'\s*km',request,re.I):
        assign('length_km_min',[a,*([result['length_km_min']] if 'length_km_min' in result else [])]);assign('length_km_max',[b,*([result['length_km_max']] if 'length_km_max' in result else [])])
    for prefix,phrase,unit in [('line_r1','effective line R1','ohm/km'),('line_x1','effective line X1','ohm/km'),('mean_path_km','mean source path length','km')]:
        for a,b in re.findall(phrase+r' is between\s*'+number+r'\s*and\s*'+number+r'\s*'+unit,request,re.I):assign(prefix+'_min',[a,*([result[prefix+'_min']] if prefix+'_min' in result else [])]);assign(prefix+'_max',[b,*([result[prefix+'_max']] if prefix+'_max' in result else [])])
    for targets in re.findall(r'regulator target voltages are\s*\[([^]]+)\]\s*V',request,re.I):
        values=[float(x.strip()) for x in targets.split(',')]
        if 'regulator_targets_v' in result and result['regulator_targets_v']!=values:raise ValueError('Conflicting regulator targets')
        result['regulator_targets_v']=values
    counts={'one':1,'two':2,'three':3,'four':4,'five':5}
    vals=re.findall(r'\b(one|two|three|four|five|[0-9]+)\s+(?:fixed\s+)?capacitor\s+banks?\b',request,re.I)
    assign('capacitor_banks',[counts.get(v.lower(),v) for v in vals])
    limits=re.findall(r'within\s*'+number+r'\s*(?:to|and|–|-)\s*'+number+r'\s*p\.?u\.?',request,re.I)
    for a,b in limits:assign('voltage_min_pu',[a]);assign('voltage_max_pu',[b])
    if re.search(r'\blong[- ]trunk\b',request,re.I):result['morphology']='long_trunk'
    elif re.search(r'\bbranched\b',request,re.I):result['morphology']='branched'
    return result

def validate_bindings(request,plan):
    if len(plan.unsupported)!=len(set(plan.unsupported)):
        raise ValueError('Duplicate unsupported reasons')
    if len(plan.unsupported_evidence)!=len(plan.unsupported) or {x.reason for x in plan.unsupported_evidence}!=set(plan.unsupported):
        raise ValueError('Each unsupported reason needs its own exact source evidence')
    for issue in plan.unsupported_evidence:
        if issue.evidence not in request:
            raise ValueError('Unsupported source evidence must be a verbatim requested condition')
        if re.search(r'not requested|not required|\u672a\u8981\u6c42|\u672a\u8bf7\u6c42',issue.reason,re.I):
            raise ValueError('A feature not requested cannot justify an unsupported result')
        alternatives=list(re.finditer(r'opendss\s*(?:or|\u6216\u8005|\u6216)\s*matpower|matpower\s*(?:or|\u6216\u8005|\u6216)\s*opendss',request,re.I))
        mentions=list(re.finditer(r'\bmatpower\b',request,re.I))
        only_alternative=bool(alternatives) and all(any(a.start()<=m.start() and m.end()<=a.end() for a in alternatives) for m in mentions)
        if (only_alternative
                and re.search(r'matpower.*(?:unavailable|unsupported|not supported|only)|only.*opendss',issue.reason,re.I)):
            raise ValueError('OpenDSS satisfies the stated export alternative; do not reject for absent MATPOWER')
    if plan.spec is None:
        if not plan.unsupported:raise ValueError('A missing specification requires an explicit unsupported reason')
        return
    fields=plan.spec.model_dump()
    explicit=explicit_native_constraints(request)
    for field,value in explicit.items():
        actual=fields[field]
        same=(actual==value) if isinstance(value,(str,list)) else isinstance(actual,(int,float)) and abs(actual-value)<=1e-6
        if not same:raise ValueError('Explicit source requirement differs from proposed '+field+': '+str(value)+' vs '+str(actual))
    if 'constant-PQ' in request and 'constant-impedance' in request and 'constant-current' in request and min(plan.spec.load_model_weights)<=0:raise ValueError('Source requires all three load models')
    if re.search(r'both\s+wye\s+and\s+delta',request,re.I) and not 0<plan.spec.delta_load_fraction<1:raise ValueError('Source requires both connection types')
    for b in plan.bindings:
        if b.field not in fields:raise ValueError('Unknown bound field: '+b.field)
        if b.evidence not in request:raise ValueError('Evidence must be verbatim human source')
        if b.value!=fields[b.field]:raise ValueError('Bound value differs from executable specification: '+b.field)
    # Essential explicit quantities must have a source binding. Other fields
    # must appear either in source bindings or in the disclosed assumption list.
    required={'n_buses','voltage_kv','frequency_hz','total_kw','total_kvar','length_km_min','length_km_max'}
    absent=required-{b.field for b in plan.bindings}
    if absent:raise ValueError('Missing essential source bindings: '+', '.join(sorted(absent)))

def design_native_from_request(request,project_root,design_id,execute=True,model=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',design_id):raise ValueError('Invalid design ID')
    root=Path(project_root)/'native_designs'/design_id
    if (root/'result.json').exists():
        old=json.loads((root/'request.json').read_text())
        if old['request']!=request:raise ValueError('Design ID belongs to a different request')
        return read_native_result(root)
    root.mkdir(parents=True,exist_ok=True);dump(root/'request.json',dict(request=request))
    if model is None:
        from .agent import configured_model
        model=configured_model(timeout=60,max_retries=0,max_tokens=6500,disable_thinking=True)
    planner=StructuredPlanner(model,NativePlan,root/'compilation')
    messages=[('system','Compile the complete human request into the native radial DSS specification. This is generation from aggregate requirements, never benchmark import. Preserve exact quantities including seed and all compiled buses (source + regulator auxiliaries + secondary). Copy verbatim evidence for every explicit field in bindings. total_kvar may be computed from supplied aggregate power factor; document the conversion. Bind lower/upper total physical line length independently. Choose reasonable missing device parameters using the documented research priors, disclose assumptions. No PV is installed in base models. Wye/delta, PQ/Z/I mixtures and regulated secondary voltage are supported. Executable OpenDSS export is ALWAYS supported by this workflow: compilation is followed by generation and replay. Requested control comparison is external; do not claim it was executed or make up response targets. Optional source_voltage_pu, source_mvasc3, trunk_fraction, mean_path_km_min/max, line_r1_min/max, line_x1_min/max and regulator_targets_v are supported: preserve all explicit values, with R1/X1 at operating frequency, never reinterpret as per-device recipes. Exact per-device impedances, coordinate constraints, multiple secondary populations, explicit neutral, dynamic, time-series and protection features are unsupported; preserve and explain them. Contradictory or unsupported requests require spec=null and explicit unsupported reasons. Do not drop requirements. If a numerical field is not supported by schema, report it. A request for generally reasonable equipment is supported, not a reason to reject. If no load mixture is specified use the schema defaults and disclose them.'),('human',json.dumps(dict(request=request,capabilities=native_capabilities()))) ]
    messages[0]=('system',messages[0][1] + ' Put only genuinely unmet user requirements in unsupported. For every reason, provide one unsupported_evidence entry with the same reason and a verbatim requested condition. Features that were not requested are not blockers. OpenDSS OR MATPOWER is an alternative: OpenDSS alone satisfies it; requesting both is different. Generation/replay checks convergence, the specified voltage band and branch loading; their not-yet-executed state at compilation is not an unsupported feature. Do not claim unimplemented device-limit checks; report those precisely so the outer Agent can select another supported route.')
    for attempt in range(2):
        try:plan=planner.invoke(messages);validate_bindings(request,plan);planner.valid();break
        except ValueError as e:
            if attempt:raise
            messages.append(('human',json.dumps(dict(validation_error=str(e),instruction='Correct source bindings/schema; do not alter the human request.'))))
    dump(root/'plan.json',plan.model_dump())
    if plan.unsupported or plan.spec is None:return dict(status='unsupported',issues=plan.unsupported,directory=str(root))
    if not execute:return dict(status='draft',directory=str(root),spec=plan.spec.model_dump())
    result=generate_native(plan.spec,root/'generation');ready=result['accepted'];accepted=root/'generation'/'accepted'
    report=('Native feeder generated and reloaded; compiled aggregate specification, recognized explicit source quantities and base-point checks passed. ' if ready else 'No native candidate passed all specified base-model checks within the fixed candidate budget. ')
    report+='Equipment values are disclosed research priors; no reference feeder topology, per-bus data or downstream outcome was used.'
    output=dict(status='completed' if ready else 'generation_failed',family='native_distribution',directory=str(root),result_id=design_id,spec=plan.spec.model_dump(),audit=result['audit'],attempts=len(result['attempts']),assumptions=plan.assumptions,delivery=dict(ready=ready,directory=str(accepted if ready else root),result_id=design_id,master_file=str(accepted/'Master.dss') if ready else None,model_file=str(accepted/'model.json') if ready else None,verified_report=report))
    dump(root/'result.json',output)
    if ready:write_native_manifest(root)
    return output


def write_native_manifest(root):
    root=Path(root)
    paths=[root/'result.json',*[p for p in (root/'generation'/'accepted').iterdir() if p.is_file()]]
    for name in ('request.json','plan.json'):
        if (root/name).is_file():paths.append(root/name)
    dump(root/'manifest.json',{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})

def read_native_result(root):
    root=Path(root)
    result=json.loads((root/'result.json').read_text())
    if result.get('delivery',{}).get('ready'):
        manifest=json.loads((root/'manifest.json').read_text())
        required={'result.json','generation/accepted/Master.dss','generation/accepted/model.json','generation/accepted/audit.json'}
        if not required<=set(manifest):raise ValueError('Native artifact manifest is incomplete')
        for path,expected in manifest.items():
            p=(root/path).resolve()
            if not p.is_relative_to(root.resolve()) or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise ValueError('Native artifact integrity mismatch: '+path)
    return result|{'verified_report':result.get('delivery',{}).get('verified_report','')}
