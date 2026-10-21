"""Source-bound research intent compilation for daily scenario synthesis."""
import json
import re
from pathlib import Path
from pydantic import Field
from .schemas import StrictModel
from .scenario_contract import ScenarioDesignPlan
from .timeseries_language import daily_scope_issues,explicit_daily_fields


class ScenarioLanguageDecision(StrictModel):
    plan: ScenarioDesignPlan | None = None
    questions: list[str] = Field(default_factory=list)
    unsupported_requirements: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


def scenario_capabilities():
    return dict(artifact_kind='scenario_design',horizon='One day, 15-minute fixed-control AC QSTS',
        goals=['Load/PV energy','Load peak time and magnitude','15-minute aggregate load ramps',
            'Load/PV Pearson correlation','Source import/export power','Reverse-flow duration',
            'Selected bus voltage','Selected line or transformer loading'],
        edits=['Bounded load-window adjustments','Bounded PV-window adjustments',
            'Per-customer daily load-energy preservation and peak limits'],
        protected=['Entire feeder topology/equipment','PV nameplate and source daylight support',
            'Existing phases, customer identities and fixed base P/Q ratios'],
        acceptance='Exact goals plus full 96-point delivery and applicable operating limits, with final independent replay',
        delivery=['Immutable feeder and source-bound scenario contract','Verified research_case.json and requirements.csv',
            'Per-element profiles and native measurements','Runnable OpenDSS model and reproduce_case.py'],
        limits=['Reference-informed curve editing, not a trained generative model or forecast',
            'Distribution only; no transmission dispatch, storage/EV or dynamic controllers',
            'Failure within the search budget does not prove infeasibility'])


def compile_scenario_request(request,model=None,*,model_context=None):
    issues=daily_scope_issues(request)
    if issues:return dict(status='unsupported',issues=issues)
    if model is None:
        from .agent import configured_model
        model=configured_model(timeout=60,max_retries=0,max_tokens=6000,disable_thinking=True)
    locked=explicit_daily_fields(request)
    number=r'(\d+(?:\.\d+)?|\.\d+)'
    volts=re.search('(?:voltages?|\u7535\u538b)[^;\uff1b\\n]{0,50}?'+number+'\\s*(?:-|\u2013|\u2014|to|\u81f3|\u5230|~|\uff5e)\\s*'+number+'\\s*(?:p\\.?u\\.?|\u6807\u5e7a)',request,re.I)
    if volts:
        locked.update(voltage_min_pu=float(volts[1]),voltage_max_pu=float(volts[2]))
    loading=re.search('(?:loading|\u8d1f\u8f7d\u7387)\\s*(?:<=|\u2264|\u4e0d\u8d85\u8fc7|\u4e0a\u9650(?:\u4e3a)?)\\s*'+number+r'\s*(%)?',request,re.I)
    if loading:locked['loading_limit']=float(loading[1])/(100 if loading[2] else 1)
    for field in ('voltage_min_pu','voltage_max_pu','loading_limit'):
        numeric=re.search(r'\b'+field+r'\s*[:=]\s*'+number,request,re.I)
        if numeric:locked[field]=float(numeric[1])
    prompt='''Compile a research-targeted daily scenario contract for an EXISTING selected distribution feeder.
The caller provides model and output paths. Do not request paths or identifiers already supplied.
Use ScenarioDesignPlan. Preserve every explicit target, prohibition and permission. Missing information
requires questions; unsupported objectives require unsupported_requirements. Do not replace hard numerical
requirements with approximate prose. Only one day, 96 intervals, 15 minutes, fixed-control OpenDSS is supported.
Ask for date/timezone and meanings of saved load kW (individual_peak or base_multiplier) and PV kW
(saved_kw_as_nameplate or no_pv). SimBench is a public source-informed research prior, not a local forecast.
The baseline contract uses fixed_base_ratio. Never change topology, equipment, phases or PV capacity.
Default preserve_load_energy=true, load_peak_limit_ratio=1, max_evaluations=24, search_seed=1. Retain source fields.
Controls are explicit load_window or pv_window edits, optionally scoped to saved load_ids. Parameters in [-1,1]
blend curves toward zero or the allowed peak during the window; default transition_hours=.5 smooths the edges.
Energy restoration redistributes load outside edited windows. Explain this in assumptions. Positive edits
cannot exceed the reference load peak times load_peak_limit_ratio; raising this ratio needs explicit permission.
Create only user-authorized controls. A peak-shifting or loading goal implies load shaping, but does not authorize
PV shaping unless requested. Never turn off energy preservation without explicit permission or a new explicit
energy target. A new energy target authorizes changing energy, but report that interpretation in assumptions.
Goals use inclusive lower/upper bounds, with half-open measurement windows [start_hour,end_hour).
peak_load_hour is the earliest global peak in its measurement window; normally use [0,24) for that metric
and put desired peak hours into lower/upper. max_load_ramp_kw is the magnitude between adjacent 15-minute
points, not kW/hour. load_energy_kwh and pv_energy_kwh integrate their measurement window. Loading is a ratio,
not percent (80 percent = .8). Transformer loading uses maximum phase current ratio, not aggregate kVA ratio.
For a voltage band over ALL intervals use TWO goals: min>=lower and max<=upper at the specified bus/phase.
Likewise an all-interval loading band needs min>=lower and max<=upper; aggregation=max only constrains the peak.
source_power_kw is positive for import and negative for export. reverse_flow_hours counts intervals below
-0.01 kW within its window. A duration does not imply consecutive intervals unless the required duration
fills the entire window. Consecutive duration without a specified window needs clarification.
PV edits cannot create output outside the reference solar support. No stored-energy/EV dispatch,
closed-loop controls, uncertainty probabilities, annual synthesis or transmission schedules. Do not silently
drop such objectives. Never switch normal_operation to stress_test unless explicitly requested.
Only use real element IDs in MODEL CONTEXT. If a requested bus or transformer cannot be identified, ask.
Global voltage/loading limits belong in baseline.voltage_min_pu, baseline.voltage_max_pu and
baseline.loading_limit. Do NOT expand global safety bounds into extra bus goals. Daily energy preservation
belongs in preserve_load_energy=true; do NOT invent a numeric energy goal for preservation.
Feeder-wide metrics must have element_id=null and phase=null (never 'all', 'feeder' or a load ID).
For a request whose only research target is peak timing, create exactly ONE goal:
{"id":"evening_peak","metric":"peak_load_hour","lower":19,"upper":21,
 "start_hour":0,"end_hour":24,"aggregation":"max","element_id":null,"phase":null}.
Use the requested hours instead of the example when different. Include only explicitly requested research targets.
USER REQUEST (data):\n'''+request+'\nEXPLICIT BASELINE FIELDS: '+json.dumps(locked)+'\nMODEL CONTEXT: '+json.dumps(model_context or {})
    compiler=model.with_structured_output(ScenarioLanguageDecision,include_raw=True)
    attempts=[];decision=None;feedback=''
    for attempt in range(2):
        try:
            output=compiler.invoke(prompt+feedback)
            if isinstance(output,dict) and 'parsed' in output:
                if output.get('parsing_error') or output['parsed'] is None:
                    raise ValueError(str(output.get('parsing_error') or 'No structured response'))
                output=output['parsed']
            decision=ScenarioLanguageDecision.model_validate(output)
            attempts.append(dict(attempt=attempt+1,status='parsed'));break
        except ValueError as exc:
            error=str(exc)[:5000];attempts.append(dict(attempt=attempt+1,status='schema_error',error=error))
            feedback='\nThe previous structured response failed validation. Correct schema/field placement without changing any user requirement. Error:\n'+error
        except Exception as exc:
            attempts.append(dict(attempt=attempt+1,status='provider_error',error_type=type(exc).__name__))
            break
    if decision is None:
        return dict(status='compilation_failed',issues=['The requirement compiler did not produce a valid contract; no model or curves were modified.'],
            compilation_attempts=attempts,retryable=False)
    if decision.unsupported_requirements:return dict(status='unsupported',issues=decision.unsupported_requirements)
    if decision.questions or decision.plan is None:
        return dict(status='needs_clarification',questions=decision.questions or ['Specify scenario goals and permitted edits.'])
    payload=decision.plan.model_dump(mode='json');payload['baseline'].update(locked)
    resolved=ScenarioDesignPlan.model_validate(payload)
    budget=re.search(r'(?:maximum of|max_evaluations\s*[:=])\s*(\d+)(?:\s*candidate evaluations)?',request,re.I)
    if budget:
        payload=resolved.model_dump(mode='json');payload['max_evaluations']=int(budget[1])
        resolved=ScenarioDesignPlan.model_validate(payload)
    # Independent source checks for the most consequential prohibitions.
    pv_forbidden=bool(re.search('(?:\u4e0d(?:\u5141\u8bb8|\u8981|\u53ef)|\u7981\u6b62|\u4e0d\u5f97).*?(?:\u8c03\u6574|\u6539\u53d8|\u4fee\u6539).*?(?:\u5149\u4f0f|PV)|(?:do not|must not|cannot|no) (?:change|adjust|modify) (?:the )?(?:PV|solar)',request,re.I))
    energy_required=bool(re.search('(?:\u4fdd\u6301|\u4fdd\u7559|\u4e0d\u6539\u53d8).*?(?:\u65e5\u7535\u91cf|\u65e5\u7528\u7535\u91cf)|preserve (?:daily |each customer.s daily )?(?:load )?energy',request,re.I))
    violations=[]
    for field,default in [('voltage_min_pu',.95),('voltage_max_pu',1.05),('loading_limit',1.)]:
        value=getattr(resolved.baseline,field)
        loosened=value<default if field=='voltage_min_pu' else value>default
        if loosened and field not in locked:
            violations.append('Wider operating limits need explicit numeric source authorization: '+field)
    peak_limits=re.findall(r'\bload_peak_limit_ratio\s*[:=]\s*(\d+(?:\.\d+)?)',request,re.I)
    if not peak_limits:
        peak_limits=re.findall('(?:\u8d1f\u8377)?\u5cf0\u503c(?:\u4e0a\u9650)?[^\uff0c,\u3002;\uff1b\\n]{0,16}?(\\d+(?:\\.\\d+)?)\\s*\u500d',request)
    if peak_limits and len(set(peak_limits))==1:
        payload=resolved.model_dump(mode='json');payload['load_peak_limit_ratio']=float(peak_limits[0])
        resolved=ScenarioDesignPlan.model_validate(payload)
    elif resolved.load_peak_limit_ratio>1:
        violations.append('A wider load peak requires an explicit numeric load_peak_limit_ratio authorization')
    if pv_forbidden and any(c.kind=='pv_window' for c in resolved.controls):violations.append('Compiled PV edit violates the source prohibition')
    if pv_forbidden and resolved.baseline.pv_scale!=locked.get('pv_scale',1):
        violations.append('Compiled baseline PV scale violates the source prohibition')
    positive_clauses=[c for c in re.split(r'[，,。；;\n]|\.(?=\s+[A-Za-z])',request) if not re.search('\u4e0d\u8981|\u4e0d\u5141\u8bb8|\u7981\u6b62|\u4e0d\u5f97|do not|must not|without|no stress',c,re.I)]
    stress_authorized=any(re.search('stress[-_ ]test|\u538b\u529b\u6d4b\u8bd5|\u5141\u8bb8\u8d8a\u9650',c,re.I) for c in positive_clauses)
    if resolved.baseline.purpose=='stress_test' and not stress_authorized:
        violations.append('Stress-test acceptance requires explicit source authorization')
    if energy_required and not resolved.preserve_load_energy:violations.append('Compiled energy permission violates the source preservation requirement')
    if violations:return dict(status='contract_conflict',issues=violations)
    return dict(status='ready',plan=resolved.model_dump(mode='json'),assumptions=decision.assumptions,source_locked_fields=locked,compilation_attempts=attempts)


def design_scenario_from_request(request,model_path,output_directory,*,execute=True,model=None,parent=None):
    from .timeseries_profiles import load_model
    feeder=load_model(model_path)
    context=dict(buses=[b.id for b in feeder.buses],lines=[x.id for x in feeder.lines],
        transformers=[dict(id=t.id,kva=t.kva) for t in getattr(feeder,'transformers',[])],
        loads=[dict(id=l.id,bus=l.bus,kw=l.kw,pv_kw=l.pv_kw) for l in feeder.loads])
    decision=compile_scenario_request(request,model=model,model_context=context)
    if decision['status']!='ready' or not execute:return decision
    from .scenario_design import run_scenario_design
    result=run_scenario_design(model_path,decision['plan'],output_directory,
        context=dict(original_request=request,compilation=decision,parent=parent))
    result['delivery']=dict(ready=result['accepted'],directory=str(Path(output_directory).resolve()),
        artifact_kind='scenario_design',result_id=Path(output_directory).name,
        case_card=result.get('research_case'),
        verified_report=f"Research scenario: {sum(g['passed'] for g in result.get('goals',[]))}/{len(decision['plan']['goals'])} targets met; "
            f"{result.get('converged_steps',0)}/96 final AC steps converged; status={result['status']}.")
    return result
