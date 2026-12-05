"""Measured electrical sequences and read-only contexts for online improvement."""
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from .artifacts import atomic_json, digest, file_digest
from .electrical_memory import _compatibility, electrical_context
from .electrical_rule_policy import action_context
from .electrical_trajectory import load_episode
from .hierarchy import HierarchicalFeeder, historical_hierarchy_spec
from .hierarchy_feedback import assessment, verify_saved_feedback
from .hierarchy_actions import apply_action


def read(path):return json.loads(Path(path).read_text())


def seal(value,key):
    value={k:v for k,v in value.items() if k!=key}
    return {**value,key:digest(value)}


def signature(feeder,spec,measured,options):
    ctx=electrical_context(feeder,spec,measured)
    vals=lambda key:[c['actual'] for c in measured['constraints'] if c['metric']==key and c['actual'] is not None]
    modes=set(ctx['violation_modes'])
    contexts=[action_context(feeder,spec,measured,a) for a in options]
    local=next((c for c in contexts if c),None)
    lv_share=local['lv_voltage_contrast_share'] if local else None
    tx=max(vals('max_transformer_loading_ratio'),default=math.inf)
    family='unsupported'
    if ctx['valid']:
        if 'max_transformer_loading_ratio' in modes and modes<={'max_transformer_loading_ratio','lv_min_voltage_pu'}:family='tx_capacity'
        elif modes=={'lv_min_voltage_pu'} and tx<=1 and lv_share is not None and lv_share>=.65:family='lv_path'
    scope=digest({k:ctx[k] for k in ('domain','voltage_kv','frequency_hz','installations','limits','equipment_profile')})
    return dict(scope=scope,family=family,voltage=min(vals('lv_min_voltage_pu'),default=0.),tx_loading=tx,
        power_factor=spec.power_factor,pv_ratio=spec.pv_ratio,kw_per_user=spec.total_kw/spec.users,lv_share=lv_share)


def relative_role(feeder,spec,measured,action):
    if action['kind']=='joint_local':
        return dict(kind='joint_local',alignment='joint',position=None,
                    children=[relative_role(feeder,spec,measured,a) for a in action['actions']])
    if action['kind']=='upgrade_transformer':
        c=next((c for c in measured['constraints'] if c['metric']=='max_transformer_loading_ratio' and c['witness']==action['component']),None)
        if c and c['deficit']>0:
            return dict(kind=action['kind'],alignment='overloaded',position=None)
    ctx=action_context(feeder,spec,measured,action)
    return dict(kind=action['kind'],alignment=ctx['alignment'] if ctx else 'unclassified',position=ctx['path_position'] if ctx else None)


def match_distance(a,b):
    if a['family']=='unsupported' or any(a[k]!=b[k] for k in ('scope','family')):return None
    if abs(a['voltage']-b['voltage'])>.12 or abs(a['power_factor']-b['power_factor'])>.05 or abs(a['pv_ratio']-b['pv_ratio'])>.2:return None
    if not .5<=a['kw_per_user']/max(b['kw_per_user'],1e-12)<=2:return None
    if not .4<=a['tx_loading']/max(b['tx_loading'],1e-12)<=2.5:return None
    return sum(((a[k]-b[k])/scale)**2 for k,scale in [('voltage',.05),('tx_loading',1.),('power_factor',.05),('pv_ratio',.2)])


def pattern_key(record):
    roles=[(x['role']['kind'],x['role']['alignment']) for x in record['steps'] if x['accepted']]
    return digest(dict(scope=record['initial']['scope'],family=record['initial']['family'],roles=roles))


def pattern_catalog(records,min_sources=3):
    groups=defaultdict(dict)
    for r in records:
        if not r['complete'] or not r['valid'] or not r['contract_preserved'] or r['initial']['family']=='unsupported':continue
        if not r['steps'] or any(not x['accepted'] or x['role']['kind']=='joint_local' for x in r['steps']):continue
        groups[pattern_key(r)][r['source']]=r
    result=[]
    for key,sources in sorted(groups.items()):
        values=list(sources.values())
        if len(values)<min_sources:continue
        family=values[0]['initial']['family'];scope=values[0]['initial']['scope']
        sequence=[x['role']['kind'] for x in values[0]['steps']]
        result.append(dict(id=key,scope=scope,family=family,sequence=sequence,support=len(values),
            source_ids=sorted(sources),episode_ids=sorted(r['episode_id'] for r in values),
            state_ranges={k:[min(r['initial'][k] for r in values),max(r['initial'][k] for r in values)] for k in ('voltage','tx_loading','power_factor','pv_ratio','kw_per_user')},
            mean_ac=statistics.mean(r['cost']['repair_ac_calls'] for r in values),
            incomplete_family_episodes=len({r['source'] for r in records if not r['complete'] and r['initial']['family']==family and r['initial']['scope']==scope}),
            repeated_role=bool(len(set(sequence))==1 and len(sequence)>1)))
    return result


def utility_summary(records):
    observations=defaultdict(dict)
    for r in records:
        for x in r['exposures']:
            if x['followed']:observations[x['pattern_id']][r['source']]=r
    return {key:dict(sources=len(values),complete_rate=statistics.mean(r['complete'] for r in values.values()),
        mean_budgeted_ac=statistics.mean(r['cost']['repair_ac_calls'] if r['complete'] else max(6,r['cost']['repair_ac_calls']) for r in values.values()),
        interpretation='Association with actually followed advice; not causal credit') for key,values in observations.items()}


def extract_record(path):
    path=Path(path).resolve();episode=load_episode(path);root=path.parent
    spec=historical_hierarchy_spec(read(root/'contract.json')['spec']);report=read(root/'result.json')
    get_model=lambda name:HierarchicalFeeder.model_validate(read(root/name/'feeder.json'))
    final=get_model(report['selected_candidate']);verify_saved_feedback(root,final,spec)
    steps=[];exposures=[]
    for entry in report['trace']:
        if 'action' not in entry:continue
        f=get_model(entry['parent']);sim=read(root/entry['parent']/'simulation.json');a=assessment(f,spec,sim)
        ctx=signature(f,spec,a,[entry['action']])
        after=None
        if entry.get('candidate'):
            next_model=get_model(entry['candidate']);next_a=assessment(next_model,spec,read(root/entry['candidate']/'simulation.json'))
            after=dict(accepted=next_a['checks']['accepted'],score=next_a['score'],
                       lv_min=min(c['actual'] for c in next_a['constraints'] if c['metric']=='lv_min_voltage_pu' and c['actual'] is not None))
        steps.append(dict(before=ctx,role=relative_role(f,spec,a,entry['action']),accepted=entry['selected'],after=after))
        hint_path=root/f"electrical_memory_round_{entry['round']:02d}.json"
        if hint_path.exists():
            for h in read(hint_path)['experiences']:
                if h.get('kind')=='online_electrical_advice':
                    exposures.append(dict(pattern_id=h['pattern_id'],followed=entry.get('decision',{}).get('action_id') in h['recommended_action_ids']))
    first=get_model('candidate_0000');a=assessment(first,spec,read(root/'candidate_0000/simulation.json'))
    from .hierarchy_actions import propose_actions
    from .hierarchy_inverse import HierarchySearch
    opts=propose_actions(first,a,HierarchySearch(allowed_actions=read(root/'contract.json')['allowed_actions'],candidates_per_round=6))
    final_files=[root/'final_recheck/simulation.json',root/'final_recheck/assessment.json']
    final_hashes={str(p):file_digest(p) for p in final_files if p.exists()}
    verified=False;final_valid=False;final_complete=False;final_error=None
    try:
        if not all(p.exists() for p in final_files):raise ValueError('Independent final recheck missing')
        final_a=assessment(final,spec,read(final_files[0]))
        if final_a!=read(final_files[1]):raise ValueError('Final recheck differs from reconstructed measurements')
        verified=True;final_valid=final_a['valid'];final_complete=final_a['checks']['accepted']
    except Exception as exc:final_error=f'{type(exc).__name__}: {exc}'
    value=dict(source=episode['source_structure_id'],episode_id=episode['episode_hash'],episode_path=str(path),
        initial=signature(first,spec,a,opts),complete=bool(episode['terminal']['accepted'] and final_complete and verified),
        valid=bool(episode['terminal']['valid'] and final_valid),final_verified=verified,final_error=final_error,
        final_evidence=final_hashes,final_complete=final_complete,
        contract_preserved=episode['terminal']['contract_preserved'],steps=steps,cost=episode['cost'],exposures=exposures,
        role=episode['episode_role'],protocol_hash=episode['protocol_hash'],assigned_policy_hash=episode['assigned_policy_hash'])
    return seal(value,'record_hash')


def make_policy(records,mode='examples',patterns=None,parent=None):
    return seal(dict(schema='electrical_sequence_policy_v1',compatibility=_compatibility(),mode=mode,
        parent=parent,records=records,patterns=patterns or [],utilities=utility_summary(records),
        training_structures=sorted({r['source'] for r in records})), 'policy_hash')


def load_policy(path):
    p=read(path)
    if seal(p,'policy_hash')!=p or p['compatibility']!=_compatibility():raise ValueError('Policy checksum or compatibility changed')
    for r in p['records']:
        if extract_record(r['episode_path'])!=r:raise ValueError('Policy record differs from authenticated episode')
    available={x['id']:x for x in pattern_catalog(p['records'])}
    if any(available.get(x['id'])!=x for x in p['patterns']):raise ValueError('Policy contains unsupported pattern')
    if p['mode'] not in ('examples','compact') or make_policy(p['records'],p['mode'],p['patterns'],p['parent'])!=p:
        raise ValueError('Policy derived metadata changed')
    return p


class ElectricalPolicyContext:
    """One immutable episode snapshot. Learning occurs only in the controller."""
    def __init__(self,policy=None):
        self.policy=policy;self.accepted_roles=[];self.previous_fingerprint=None;self.expected_states={}
    def retrieve(self,spec):return []
    def ingest(self,*args):return 0

    def retrieve_electrical(self,f,s,a,options):
        fingerprint=digest(f.model_dump())
        if self.previous_fingerprint is not None and fingerprint!=self.previous_fingerprint:
            roles=self.expected_states.get(fingerprint,[])
            unique={digest(role):role for role in roles}
            if len(unique)==1:self.accepted_roles.append(next(iter(unique.values())))
            else:self.accepted_roles=[]  # External or ambiguous edit: no invented progress.
        self.previous_fingerprint=fingerprint;self.expected_states={}
        for action in options.values():
            try:
                changed=apply_action(f,action,['upgrade_transformer','upgrade_mv_line','upgrade_lv_line'])
                role=relative_role(f,s,a,action)
                self.expected_states.setdefault(digest(changed.model_dump()),[]).append(role)
            except (ValueError,KeyError,StopIteration):continue
        contexts={key:action_context(f,s,a,action) for key,action in options.items()}
        ranked=[]
        for key,c in contexts.items():
            effect=(c or {}).get('effect_features')
            if effect:ranked.append(dict(action_id=key,voltage_impedance_proxy=effect['weak_path_strength']*effect['affected_voltage_fraction']))
        ranked.sort(key=lambda x:-x['voltage_impedance_proxy'])
        query=signature(f,s,a,list(options.values()))
        hints=[dict(kind='shared_electrical_diagnostics',current_state=query,ranked_actions=ranked,
                    interpretation='Same current-model physics for all arms; voltage contrast is a diagnostic proxy.')]
        if self.policy is None:return hints
        permitted={x['id']:x for x in self.policy['patterns']};matches=[]
        for r in self.policy['records']:
            if not r['complete'] or not r['contract_preserved']:continue
            key=pattern_key(r)
            if self.policy['mode']=='compact' and key not in permitted:continue
            for i,step in enumerate(r['steps']):
                if not step['accepted'] or step['role']['kind']=='joint_local':continue
                if i!=len(self.accepted_roles):continue
                if any((actual['kind'],actual['alignment'])!=(past['role']['kind'],past['role']['alignment'])
                       for actual,past in zip(self.accepted_roles,r['steps'][:i])):continue
                distance=match_distance(query,step['before'])
                if distance is not None:matches.append((distance,r['cost']['repair_ac_calls'],r['episode_id'],i,r))
        if not matches:return hints
        matches.sort(key=lambda x:x[:4])
        # Utility only reranks a tightly relevant neighborhood; absence of use is not failure.
        near=[x for x in matches if x[0]<=matches[0][0]+.25]
        def utility_rank(x):
            u=self.policy['utilities'].get(pattern_key(x[4]),{})
            return (-u.get('complete_rate',1.),u.get('mean_budgeted_ac',x[1]),x[:4])
        _,_,_,index,record=min(near,key=utility_rank)
        role=record['steps'][index]['role'];mapped=[]
        for key,action in options.items():
            actual=relative_role(f,s,a,action)
            if actual['kind']!=role['kind'] or actual['alignment']!=role['alignment']:continue
            delta=abs((actual['position'] or 0)-(role['position'] or 0));mapped.append((delta,key))
        if not mapped:return hints
        pattern=pattern_key(record)
        common=dict(kind='online_electrical_advice',policy_hash=self.policy['policy_hash'],pattern_id=pattern,
            recommended_action_ids=[min(mapped)[1]],
            interpretation='Conditional measured advice. Check AC after every edit; stop only when all original checks pass. No new permissions.')
        if self.policy['mode']=='examples':
            common['verified_case']=dict(initial=record['initial'],steps=record['steps'],complete=True,
                cost=record['cost'],source=record['source'])
        else:
            p=permitted[pattern]
            common['lesson']=dict(family=p['family'],observed_sequence=p['sequence'],independent_sources=p['support'],
                repeated_role_observed=p['repeated_role'],incomplete_family_episodes=p['incomplete_family_episodes'],
                continuation='Repeat the applicable role only if the previous AC result improved the deficit and a legal candidate remains; the observed sequence length is not a stopping rule.')
        hints.append(common);return hints
