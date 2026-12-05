"""Supported undervoltage action rules with explicit independent ranking gates.

Voltage contrasts are descriptors, not a causal decomposition of losses.
Validated ranking advice never creates actions or bypasses AC acceptance.
"""
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
import networkx as nx

from .artifacts import atomic_json,digest,file_digest
from .electrical_memory import _compatibility

KEYS=('scope','voltage_contrast','alignment','action_family')


def effect_outcome(before,after):
    """Keep measured improvement, admissibility and completion distinct."""
    from .hierarchy_inverse import acceptable_step
    valid=before['valid'] and after['valid'] and set(before['deficits'])==set(after['deficits'])
    accepted=bool(valid and after['checks']['accepted'])
    reduction=max(-1.,min(1.,(before['score']-after['score'])/max(before['score'],1e-12))) if valid else None
    regression=max([0.]+[after['deficits'][k]-v for k,v in before['deficits'].items()]) if valid else None
    admissible=acceptable_step(before,after)
    reason=None if admissible else 'invalid_physics' if not valid else 'cross_constraint_regression' if regression>1e-10 else 'no_score_improvement'
    return dict(admissible=admissible,aggregate_improved=bool(valid and reduction>1e-9),
        relative_deficit_reduction=reduction,max_deficit_regression=regression,rejection_kind=reason,
        after_accepted=accepted,ranking_utility=(reduction+.25*accepted) if admissible else -1. if reason in ('invalid_physics','cross_constraint_regression') else 0.)


def effect_features(feeder,spec,measured,action,lv_share,path,graph):
    """Pre-action descriptors only; no candidate AC result enters retrieval."""
    from .hierarchy_actions import apply_action
    changed=apply_action(feeder,action,['upgrade_transformer','upgrade_mv_line','upgrade_lv_line'])
    buses={b.id:b for b in feeder.buses}
    def impedances(model):
        result={}
        for e in model.lines:
            c=model.equipment_catalog[e.conductor]
            # LV catalogs may provide phase matrices rather than sequences.
            # Mean self-minus-mutual impedance is a ranking descriptor only;
            # the complete phase matrices remain in the AC model.
            def sequence(key):
                if key+'1' in c:return c[key+'1']
                matrix=c[key+'matrix'];n=c['nphases']
                diagonal=sum(matrix[i*n+i] for i in range(n))/n
                mutual=sum(matrix[i*n+j] for i in range(n) for j in range(n) if i!=j)/(n*(n-1)) if n>1 else 0.
                return diagonal-mutual
            result[e.id]=math.hypot(sequence('r'),sequence('x'))*e.length_km/(buses[e.bus1].voltage_kv**2)
        for t in model.transformers:
            result[t.id]=math.hypot(t.loadloss_percent,t.xhl_percent)*10/t.kva
        return result
    old,new=impedances(feeder),impedances(changed)
    edges={e.id:(e.bus1,e.bus2) for e in [*feeder.lines,*feeder.transformers]}
    on_path={k for k,(u,v) in edges.items() if u in path and v in path}
    weak_strength=sum(old[k]-new[k] for k in on_path)/max(sum(old[k] for k in on_path),1e-12)
    changed_edges={k for k in edges if abs(old[k]-new[k])>1e-12}
    voltage=[c for c in measured['constraints'] if c['metric']=='lv_min_voltage_pu' and c['deficit']>0]
    covered=0.
    for c in voltage:
        route=nx.shortest_path(graph,feeder.source_bus,c['witness'])
        if any(edges[k][0] in route and edges[k][1] in route for k in changed_edges):covered+=c['deficit']
    total=sum(c['deficit'] for c in measured['constraints']);lv=sum(c['deficit'] for c in voltage)
    loading=sum(c['deficit'] for c in measured['constraints'] if 'loading' in c['metric'])
    return dict(lv_share=lv_share,severity=max(c['deficit'] for c in voltage),
        lv_deficit_share=lv/max(total,1e-12),loading_deficit_share=loading/max(total,1e-12),
        weak_path_strength=max(0.,min(1.,weak_strength)),affected_voltage_fraction=covered/max(lv,1e-12),
        power_factor=spec.power_factor,pv_ratio=spec.pv_ratio)


def local_effect_rank(policy,contexts):
    """Network-balanced nearest effects; leave unsupported slots untouched."""
    scales=dict(lv_share=.3,severity=.15,lv_deficit_share=.4,loading_deficit_share=.4,
        weak_path_strength=.3,affected_voltage_fraction=.4,power_factor=.08,pv_ratio=.4)
    rows=[]
    for index,(key,context) in enumerate(contexts.items()):
        nearest={}
        if context and context.get('effect_features'):
            for r in policy.get('effect_samples',[]):
                c=r['context']
                if any(context.get(k)!=c.get(k) for k in ('scope','alignment','action_family')):continue
                if not c.get('effect_features'):continue
                distances=[abs(context['effect_features'][k]-c['effect_features'][k])/scale for k,scale in scales.items()]
                # No transfer across an arbitrarily distant electrical state.
                if max(distances)>2.:continue
                distance=math.sqrt(sum(d*d for d in distances)/len(distances))
                item=(distance,r['evidence_id'],r)
                if r['network_id'] not in nearest or item[:2]<nearest[r['network_id']][:2]:nearest[r['network_id']]=item
        neighbors=sorted(nearest.values(),key=lambda x:x[:2])[:7]
        supported=len(neighbors)>=policy['min_networks']
        weights=[1/(.1+d*d) for d,_,_ in neighbors]
        mean=sum(w*r['utility'] for w,(_,_,r) in zip(weights,neighbors))/sum(weights) if supported else 0.
        spread=math.sqrt(sum(w*(r['utility']-mean)**2 for w,(_,_,r) in zip(weights,neighbors))/sum(weights)) if supported else None
        rows.append(dict(action_id=key,mean_utility=mean,support=len(neighbors) if supported else 0,
            original_order=index,rule=None,abstained=not supported,prediction_spread=spread,
            evidence_ids=[r['evidence_id'] for _,_,r in neighbors] if supported else []))
    slots=[i for i,r in enumerate(rows) if r['support']]
    if len(slots)<2:
        for r in rows:r['abstained']=True
        return rows
    ordered=sorted((rows[i] for i in slots),key=lambda r:(-r['mean_utility'],r['original_order']))
    for i,r in zip(slots,ordered):rows[i]=r
    return rows


def action_context(feeder,spec,measured,action):
    if not measured['valid'] or not action:return None
    rows=[c for c in measured['constraints'] if c['metric']=='lv_min_voltage_pu' and c['actual'] is not None and c['actual']<c['threshold']]
    if not rows:return None
    worst=min(rows,key=lambda c:c['actual']);bus=worst['witness'];phase=worst['phase']
    if phase not in (1,2,3):return None
    graph=nx.Graph([(e.bus1,e.bus2) for e in feeder.lines]+[(t.bus1,t.bus2) for t in feeder.transformers])
    if not nx.is_tree(graph) or bus not in graph:return None
    path=nx.shortest_path(graph,feeder.source_bus,bus)
    tx=next((t for t in feeder.transformers if t.bus2 in path),None)
    if tx is None:return None
    voltages={(c['witness'],c['phase']):c['actual'] for c in measured['constraints']
        if c['metric'] in ('lv_min_voltage_pu','mv_min_voltage_pu')}
    source=voltages.get((feeder.source_bus,phase));head=voltages.get((tx.bus2,phase));end=worst['actual']
    if any(v is None or not math.isfinite(v) for v in (source,head,end)) or source-end<=1e-8:return None
    lv_share=max(0.,min(1.,(head-end)/(source-end)))
    contrast='lv_dominated' if lv_share>=.65 else 'upstream_dominated' if lv_share<=.35 else 'mixed'
    components={e.id:(e.bus1,e.bus2) for e in feeder.lines}
    components.update({t.id:(t.bus1,t.bus2) for t in feeder.transformers})
    steps=action.get('actions',[action]);flags=[];locations=[]
    for step in steps:
        edge=components.get(step.get('component'))
        on_path=bool(edge and edge[0] in path and edge[1] in path and abs(path.index(edge[0])-path.index(edge[1]))==1)
        flags.append(on_path)
        if on_path:locations.append(max(path.index(edge[0]),path.index(edge[1]))/(len(path)-1))
    alignment='on_path' if all(flags) else 'off_path' if not any(flags) else 'mixed'
    scope=digest(dict(voltage_kv=[spec.voltage_kv,spec.lv_voltage_kv],frequency_hz=feeder.frequency_hz,
        installations=sorted({v.get('installation','unspecified') for v in feeder.equipment_catalog.values()}),
        limits={c['metric']:c['threshold'] for c in measured['constraints']}))
    context=dict(scope=scope,voltage_contrast=contrast,alignment=alignment,
        action_family='+'.join(sorted(s['kind'] for s in steps)),lv_voltage_contrast_share=lv_share,
        path_position=statistics.mean(locations) if locations else None,
        weak_bus=bus,weak_phase=phase,lv_voltage=end,threshold=worst['threshold'],
        power_factor=spec.power_factor,pv_ratio=spec.pv_ratio,kw_per_user=spec.total_kw/spec.users)
    try:context['effect_features']=effect_features(feeder,spec,measured,action,lv_share,path,graph)
    except (ValueError,KeyError,StopIteration):context['effect_features']=None
    return context


def stamp_observation(record,path):
    """Internal receipt writer. Production records are created by probe_action."""
    value=dict(record,compatibility=_compatibility());value['id']=digest(value)
    atomic_json(path,value);return value


def load_observation(path):
    record=json.loads(Path(path).read_text());body={k:v for k,v in record.items() if k!='id'}
    if digest(body)!=record['id'] or record['compatibility']!=_compatibility():raise ValueError('Observation checksum or compatibility mismatch')
    if record['verification']!='independent_ac_pair' or not record['files']:raise ValueError('Missing independent evidence')
    try:valid=all(file_digest(Path(p))==h for p,h in record['files'].items())
    except OSError:valid=False
    if not valid:raise ValueError('Observation evidence changed')
    if not math.isfinite(record['utility']) or not -1<=record['utility']<=1.25:raise ValueError('Invalid observed utility')
    return record


def probe_action(feeder,spec,action,root,allowed_actions,*,source_network_id):
    """Recompute both states and retain physically sourced effects, including failures."""
    from .hierarchy import export_hierarchy
    from .hierarchy_feedback import assessment,apply_feedback_action,feedback_contract
    from .hierarchy_workflow import solve_isolated
    from .hierarchy_actions import design_contract
    from .hierarchy_inverse import acceptable_step
    from .customer_connections import allocation_protected
    if not isinstance(source_network_id,str) or not source_network_id.strip():raise ValueError('An immutable source-network identity is required')
    root=Path(root);protection=allocation_protected(spec,None)
    changed=apply_feedback_action(feeder,action,spec,allowed_actions,False,False,protection)
    if not feedback_contract(feeder,changed,spec,False,False,protection):raise ValueError('Protected requirements changed')
    measurements=[]
    for name,model in [('before',feeder),('after',changed)]:
        try:
            sim=solve_isolated(export_hierarchy(model,root/name/'opendss'));a=assessment(model,spec,sim)
        except Exception as exc:
            sim=dict(evaluation_error=f'{type(exc).__name__}: {exc}')
            a=dict(valid=False,checks={'accepted':False},constraints=[],deficits={},score=1e9)
        atomic_json(root/name/'feeder.json',model.model_dump());atomic_json(root/name/'simulation.json',sim);atomic_json(root/name/'assessment.json',a)
        measurements.append(a)
    before,after=measurements;context=action_context(feeder,spec,before,action)
    if context is None:
        atomic_json(root/'ineligible.json',dict(reason='Baseline invalid or outside undervoltage feature scope'));return None
    gain=None
    if after['valid']:
        witness=next(c for c in after['constraints'] if c['metric']=='lv_min_voltage_pu' and c['witness']==context['weak_bus'] and c['phase']==context['weak_phase'])
        gain=max(-1.,min(1.,(witness['actual']-context['lv_voltage'])/(context['threshold']-context['lv_voltage'])))
    useful=acceptable_step(before,after);regression=not after['valid'] or any(after['deficits'].get(k,1e6)>v+1e-10 for k,v in before['deficits'].items())
    utility=1.+.25*gain if useful else -1. if regression else 0.
    atomic_json(root/'contract.json',dict(spec=spec.model_dump(),action=action,allowed_actions=list(allowed_actions),protected=True))
    files={str(p.resolve()):file_digest(p) for p in root.rglob('*.json') if p.name!='observation.json'}
    structure={k:v for k,v in design_contract(feeder).items() if k not in ('loads','total_kw','phase_pv_totals')}
    record=dict(network_id=source_network_id,source_structure_id=digest(structure),state_id=digest(feeder.model_dump()),context=context,action=action,useful=useful,regression=regression,effect=effect_outcome(before,after),
        utility=utility,voltage_gain_fraction=gain,physical_failure=not after['valid'],after_accepted=after['checks']['accepted'],files=files,verification='independent_ac_pair')
    return stamp_observation(record,root/'observation.json')


def fit_rules(paths,min_networks=3):
    if min_networks<2:raise ValueError('Rules require at least two independent networks')
    observations={r['id']:r for r in (load_observation(p) for p in paths)}
    identities={}
    for r in observations.values():
        previous=identities.setdefault(r['source_structure_id'],r['network_id'])
        if previous!=r['network_id']:raise ValueError('Same source structure assigned inconsistent network identities')
    groups=defaultdict(lambda:defaultdict(list))
    for r in observations.values():groups[tuple(r['context'][k] for k in KEYS)][r['network_id']].append(r)
    rules=[]
    for key,networks in sorted(groups.items()):
        if len(networks)<min_networks:continue
        means=[statistics.mean(r['utility'] for r in rows) for rows in networks.values()]
        rules.append(dict(conditions=dict(zip(KEYS,key)),networks=len(networks),mean_utility=statistics.mean(means),
            useful_rate=statistics.mean(statistics.mean(r['useful'] for r in rows) for rows in networks.values()),
            regression_rate=statistics.mean(statistics.mean(r['regression'] for r in rows) for rows in networks.values()),
            evidence_ids=sorted(r['id'] for rows in networks.values() for r in rows)))
    policy=dict(schema='undervoltage_rules_v1',compatibility=_compatibility(),rules=rules,min_networks=min_networks,
        training_networks=sorted({r['network_id'] for r in observations.values()}),
        training_structures=sorted({r['source_structure_id'] for r in observations.values()}),
        observation_paths={str(Path(p).resolve()):file_digest(Path(p)) for p in paths},
        envelope={k:[min(r['context'][k] for r in observations.values()),max(r['context'][k] for r in observations.values())]
            for k in ('power_factor','pv_ratio','kw_per_user') if observations and all(k in r['context'] for r in observations.values())})
    policy['policy_hash']=digest(policy);return policy


def fit_effect_rules(paths,min_networks=3):
    policy=fit_rules(paths,min_networks);policy.pop('policy_hash')
    policy.update(schema='undervoltage_effects_v2',estimator='local_effect',effect_samples=[])
    for r in {r['id']:r for r in (load_observation(p) for p in paths)}.values():
        if r['context'].get('effect_features') and r.get('effect'):
            policy['effect_samples'].append(dict(network_id=r['network_id'],context=r['context'],
                utility=r['effect']['ranking_utility'],evidence_id=r['id']))
    policy['policy_hash']=digest(policy);return policy


def rank_contexts(policy,contexts):
    if policy.get('estimator')=='local_effect':return local_effect_rank(policy,contexts)
    ranked=[]
    for index,(key,context) in enumerate(contexts.items()):
        matched=None
        if context and all(k in context and low-1e-9<=context[k]<=high+1e-9 for k,(low,high) in policy.get('envelope',{}).items()):
            matched=next((r for r in policy['rules'] if all(context.get(k)==v for k,v in r['conditions'].items())),None)
        ranked.append(dict(action_id=key,mean_utility=matched['mean_utility'] if matched else .5,
            support=matched['networks'] if matched else 0,rule=matched,original_order=index))
    return sorted(ranked,key=lambda r:(-r['mean_utility'],r['original_order']))


def check_policy(policy):
    if policy['compatibility']!=_compatibility() or digest({k:v for k,v in policy.items() if k!='policy_hash'})!=policy['policy_hash']:
        raise ValueError('Policy checksum or compatibility mismatch')
    for p,h in policy['observation_paths'].items():
        if file_digest(Path(p))!=h:raise ValueError('Policy training evidence changed')
        load_observation(p)


def validate_policy(policy,validation_paths,incumbent=None):
    check_policy(policy);records=[load_observation(p) for p in validation_paths]
    if set(policy['training_networks']) & {r['network_id'] for r in records}:raise ValueError('Training/validation overlap')
    if set(policy['training_structures']) & {r['source_structure_id'] for r in records}:raise ValueError('Training/validation structural overlap')
    if incumbent is not None:
        check_policy(incumbent)
        if set(incumbent['training_networks']) & {r['network_id'] for r in records}:raise ValueError('Incumbent training/validation overlap')
        if set(incumbent['training_structures']) & {r['source_structure_id'] for r in records}:raise ValueError('Incumbent training/validation structural overlap')
    groups=defaultdict(list)
    for r in records:groups[r['network_id']].append(r)
    comparisons=[];competitive=[];structures=set()
    for network,items in groups.items():
        if len({r['state_id'] for r in items})!=1:raise ValueError('Validation candidates belong to different physical states')
        structure=items[0]['source_structure_id']
        if structure in structures:raise ValueError('Repeated validation source structure')
        structures.add(structure)
        distinct={digest({k:v for k,v in r['action'].items() if k!='evidence'}) for r in items}
        if len(distinct)>=2:competitive.append(network)
        contexts={str(i):r['context'] for i,r in enumerate(items)}
        ranked=rank_contexts(policy,contexts)
        selected=items[int(ranked[0]['action_id'])]
        baseline=items[int(rank_contexts(incumbent,contexts)[0]['action_id'])] if incumbent is not None else items[0]
        utility=lambda r:r['effect']['ranking_utility'] if policy.get('estimator')=='local_effect' else r['utility']
        comparisons.append(dict(network=network,ordered_candidate_ids=[r['id'] for r in items],distinct_candidates=len(distinct),baseline=utility(baseline),candidate=utility(selected),
            baseline_useful=baseline['useful'],candidate_useful=selected['useful']))
    regressions=[r['network'] for r in comparisons if (r['baseline_useful'] and not r['candidate_useful']) or r['candidate']<r['baseline']-1e-9]
    gains=[r['network'] for r in comparisons if r['candidate']>r['baseline']+1e-9]
    receipt=dict(policy_hash=policy['policy_hash'],baseline_policy_hash=incumbent['policy_hash'] if incumbent else None,promoted=len(competitive)>=4 and bool(policy.get('effect_samples',policy['rules'])) and not regressions and bool(gains),competitive_networks=competitive,
        regressions=regressions,gains=gains,comparisons=comparisons,
        validation_paths={str(Path(p).resolve()):file_digest(Path(p)) for p in validation_paths},
        scope='Independent-network initial-candidate AC ranking only; not full Agent performance',
        rule='At least four independent validation networks each with two distinct candidates; no paired utility/usefulness regression; at least one utility gain')
    receipt['receipt_hash']=digest(receipt);return receipt


class ElectricalRuleAdvice:
    """Opt-in adapter. Only independently validated policies reach the prompt."""
    def __init__(self,policy,receipt,incumbent=None):self.policy=policy;self.receipt=receipt;self.incumbent=incumbent
    def verify(self):
        check_policy(self.policy)
        expected=validate_policy(self.policy,list(self.receipt['validation_paths']),self.incumbent)
        if expected!=self.receipt or not expected['promoted']:raise ValueError('Policy lacks a valid independent promotion receipt')
        return self
    def retrieve(self,spec):return []
    def ingest(self,*args):return 0  # Collection/validation coordinator owns updates.
    def retrieve_electrical(self,feeder,spec,measured,options,limit=4):
        self.verify()
        contexts={key:action_context(feeder,spec,measured,a) for key,a in options.items()}
        ranked=rank_contexts(self.policy,contexts)
        if not any(r['support'] and not r.get('abstained',False) for r in ranked):return []
        return [dict(kind='validated_undervoltage_rules',policy_hash=self.policy['policy_hash'],
            ranked_actions=[dict(action_id=r['action_id'],predicted_utility=r['mean_utility'] if r['support'] else None,
                independent_networks=r['support'],abstained=r.get('abstained',not r['support']),
                prediction_spread=r.get('prediction_spread')) for r in ranked],
            interpretation='Candidate ranking evidence only. Unsupported actions have no predicted effect; their original positions are retained by the local estimator. All original permissions and full AC acceptance remain mandatory.')]


class PolicyRegistry:
    """Immutable revisions; deployment requires complete-trajectory validation.

    ranking_only=True explicitly selects the historical development experiment.
    It must not be described as full-repair performance validation.
    """
    def __init__(self,root,*,ranking_only=False):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.ranking_only=ranking_only
    def advisor(self):
        path=self.root/'active.json'
        if not path.exists():return None
        active=json.loads(path.read_text());version=self.root/active['version']
        policy=json.loads((version/'policy.json').read_text());receipt=json.loads((version/'receipt.json').read_text())
        if policy['policy_hash']!=active['policy_hash']:raise ValueError('Active policy hash mismatch')
        prior=json.loads((version/'revision.json').read_text())['incumbent_version']
        incumbent=json.loads((self.root/prior/'policy.json').read_text()) if prior else None
        advice=ElectricalRuleAdvice(policy,receipt,incumbent).verify()
        if not self.ranking_only:
            from .electrical_trajectory import validate_trajectory_policy
            path=version/'trajectory_receipt.json'
            if not path.exists():raise ValueError('Active policy lacks full-trajectory validation')
            saved=json.loads(path.read_text())
            expected=validate_trajectory_policy(policy,saved['episode_pairs'],incumbent)
            if expected!=saved or not saved['promoted']:raise ValueError('Invalid full-trajectory promotion receipt')
        return advice
    def revise(self,training_paths,validation_paths,min_networks=3,estimator='category_mean'):
        active=json.loads((self.root/'active.json').read_text()) if (self.root/'active.json').exists() else None
        advisor=self.advisor();incumbent=advisor.policy if advisor else None
        if estimator not in ('category_mean','local_effect'):raise ValueError('Unknown electrical rule estimator')
        candidate=(fit_effect_rules if estimator=='local_effect' else fit_rules)(training_paths,min_networks)
        receipt=validate_policy(candidate,validation_paths,incumbent)
        name=f'revision_{len(list(self.root.glob("revision_*"))):04d}';folder=self.root/name;folder.mkdir()
        atomic_json(folder/'policy.json',candidate);atomic_json(folder/'receipt.json',receipt)
        atomic_json(folder/'revision.json',dict(incumbent_version=active['version'] if active else None))
        activated=receipt['promoted'] and self.ranking_only
        if activated:atomic_json(self.root/'active.json',dict(version=name,policy_hash=candidate['policy_hash']))
        return dict(version=name,policy=candidate,receipt=receipt,activated=activated)

    def activate_trajectories(self,version,episode_pairs):
        """Promote a staged candidate only after matched complete repair runs."""
        import re
        from .electrical_trajectory import validate_trajectory_policy
        if self.ranking_only:raise ValueError('Use the full-trajectory registry for deployment')
        if not re.fullmatch(r'revision_[0-9]{4,}',version):raise ValueError('Invalid policy revision')
        folder=self.root/version
        policy=json.loads((folder/'policy.json').read_text())
        ranking=json.loads((folder/'receipt.json').read_text())
        revision=json.loads((folder/'revision.json').read_text())
        active=json.loads((self.root/'active.json').read_text()) if (self.root/'active.json').exists() else None
        if revision['incumbent_version']!=(active['version'] if active else None):
            raise ValueError('Incumbent changed; revalidate the candidate against the current policy')
        advisor=self.advisor();incumbent=advisor.policy if advisor else None
        ElectricalRuleAdvice(policy,ranking,incumbent).verify()
        receipt=validate_trajectory_policy(policy,episode_pairs,incumbent)
        target=folder/'trajectory_receipt.json'
        if target.exists() and json.loads(target.read_text())!=receipt:
            raise ValueError('Trajectory receipt is immutable; stage a new revision')
        atomic_json(target,receipt)
        if receipt['promoted']:
            atomic_json(self.root/'active.json',dict(version=version,policy_hash=policy['policy_hash']))
        return receipt
