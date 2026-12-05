"""Validation-gated electrical experience and policy revision; weights stay fixed."""
import fcntl
import math
from contextlib import contextmanager
from pathlib import Path
from pydantic import Field
from .schemas import StrictModel
from .artifacts import atomic_json,digest,file_digest
from .structured_planning import StructuredPlanner
from .electrical_trajectory import load_episode
from .electrical_online_memory import (read,seal,extract_record,pattern_catalog,make_policy,
    load_policy,ElectricalPolicyContext,_compatibility,utility_summary)


class LessonSelection(StrictModel):
    pattern_ids:list[str]=Field(min_length=1,max_length=6)
    explanation:str=Field(min_length=1,max_length=1800)


def curate_selection(selection,catalog):
    available={x['id']:x for x in catalog}
    if len(set(selection.pattern_ids))!=len(selection.pattern_ids) or any(key not in available for key in selection.pattern_ids):
        raise ValueError('Reflection selected an unsupported or repeated pattern')
    chosen=[available[key] for key in selection.pattern_ids]
    if {x['family'] for x in chosen}!={x['family'] for x in catalog}:raise ValueError('Reflection omitted a supported electrical family')
    return chosen


def compare_updates(pairs,old_hash,new_hash,training,families):
    seen=set();hard=[];missing=[];rows=[]
    for b,c in pairs:
        source=b['source_structure_id']
        if source in seen or source in training:raise ValueError('Repeated or training-overlapping validation source')
        seen.add(source)
        if any(x['episode_role']!='validation' for x in (b,c)):raise ValueError('Only validation episodes can promote')
        if any(b[k]!=c[k] for k in ('source_structure_id','initial_model_hash','protocol_hash')):raise ValueError('Unpaired validation protocol')
        for e,h in ((b,old_hash),(c,new_hash)):
            if e['assigned_policy_hash']!=h or set(e['observed_policy_hashes'])-{h}:raise ValueError('Unexpected validation policy')
            if any(v is not None and (not math.isfinite(v) or v<0) for v in e['cost'].values()):raise ValueError('Invalid cost')
        bt,ct=b['terminal'],c['terminal']
        if not ct['valid'] or not ct['contract_preserved'] or (bt['accepted'] and not ct['accepted']):hard.append(source)
        if not ct['accepted'] and any(ct['remaining_deficits'].get(k,0)>bt['remaining_deficits'].get(k,0)+1e-10 for k in set(bt['remaining_deficits'])|set(ct['remaining_deficits'])):hard.append(source)
        if b['cost']['total_tokens'] is None or c['cost']['total_tokens'] is None:missing.append(source)
        rows.append(dict(source=source,family=families[source],before=b['cost'],after=c['cost'],
                         before_complete=bt['accepted'],after_complete=ct['accepted']))
    ba=sum(r['before']['repair_ac_calls'] for r in rows);ca=sum(r['after']['repair_ac_calls'] for r in rows)
    bt=sum(r['before']['total_tokens'] or 0 for r in rows);ct=sum(r['after']['total_tokens'] or 0 for r in rows)
    family_regressions=[]
    for family in {r['family'] for r in rows}:
        group=[r for r in rows if r['family']==family]
        if sum(r['after']['repair_ac_calls'] for r in group)>1.25*sum(r['before']['repair_ac_calls'] for r in group):family_regressions.append(family)
    # A cheaper incomplete episode is never an efficiency improvement.
    all_complete=all(r['before_complete'] and r['after_complete'] for r in rows)
    gain=all_complete and ((ca<=.9*ba and ct<=1.15*bt) or (ca<=ba and ct<=.9*bt))
    return dict(promoted=len(seen)>=4 and not hard and not missing and not family_regressions and gain,
        hard_regressions=sorted(set(hard)),missing_usage=missing,family_regressions=family_regressions,
        before_ac=ba,after_ac=ca,before_tokens=bt,after_tokens=ct,comparisons=rows,
        rule='Four independent pairs; no lost completion or hard validity; AC -10% with token overhead <=15%, or token -10% without increased AC; family AC overhead <=25%. Development gate, not statistical proof.')


class ElectricalRSIController:
    def __init__(self,root,*,protected_sources=None):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        with self.lock():
            if not (self.root/'state.json').exists():
                self.write(dict(compatibility=_compatibility(),protected=sorted(set(protected_sources or [])),records=[],
                    active=None,generations=[],events=[]))
            state=self.state()
            if protected_sources is not None and state['protected']!=sorted(set(protected_sources)):raise ValueError('Protected sources are immutable')

    @contextmanager
    def lock(self):
        with (self.root/'controller.lock').open('a') as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)

    def state(self):
        value=read(self.root/'state.json')
        if seal(value,'state_hash')!=value or value['compatibility']!=_compatibility():raise ValueError('RSI state checksum or compatibility changed')
        for g in value['generations']:
            if g.get('receipt_hash'):
                receipt=read(Path(g['folder'])/'receipt.json')
                if seal(receipt,'receipt_hash')!=receipt or receipt['receipt_hash']!=g['receipt_hash']:raise ValueError('Promotion receipt changed')
                for name,expected in receipt['evidence'].items():
                    if file_digest(Path(name))!=expected:raise ValueError('Promotion evidence changed')
        return value

    def write(self,state):atomic_json(self.root/'state.json',seal(state,'state_hash'))

    def observe(self,path):
        record=extract_record(path)
        if record['role'] not in ('development','production'):raise ValueError('Evaluation episodes cannot train memory')
        with self.lock():
            state=self.state()
            if record['source'] in state['protected']:raise ValueError('Protected source cannot train memory')
            if any(r['episode_id']==record['episode_id'] for r in state['records']):return False
            state['records'].append(record)
            state['events'].append(dict(kind='observed',episode=record['episode_id'],source=record['source'],complete=record['complete']))
            self.write(state)
        return True

    def initialize(self):
        with self.lock():
            state=self.state()
            if state['active'] is not None:raise ValueError('Already initialized')
            if not state['records']:raise ValueError('No acquired experience')
            policy=make_policy(state['records']);path=self.root/'initial_policy.json';atomic_json(path,policy)
            state['active']=str(path);state['events'].append(dict(kind='initialized',policy=policy['policy_hash']))
            self.write(state);return path

    def context(self,policy_path=None):
        path=policy_path or self.state()['active']
        return ElectricalPolicyContext(load_policy(path) if path else None)

    def propose(self,model,*,generation_key=None):
        with self.lock():
            state=self.state()
            if generation_key is not None:
                previous=next((g for g in state['generations'] if g.get('key')==generation_key),None)
                if previous:return Path(previous['folder'])
            if any(g['status'] in ('reflecting','candidate') for g in state['generations']):raise ValueError('Pending generation')
            for r in state['records']:
                if extract_record(r['episode_path'])!=r:raise ValueError('Learning evidence changed')
            parent=load_policy(state['active']);catalog=pattern_catalog(state['records'])
            folder=self.root/'generations'/f'g{len(state["generations"]):03d}';folder.mkdir(parents=True)
            generation=dict(folder=str(folder),parent=parent['policy_hash'],status='reflecting',key=generation_key)
            state['generations'].append(generation);self.write(state)
            atomic_json(folder/'records.json',state['records']);atomic_json(folder/'catalog.json',catalog)
        try:
            if not catalog:raise ValueError('Insufficient independent completed sequences')
            planner=StructuredPlanner(model,LessonSelection,folder)
            proposal=planner.invoke([('system','Select measured electrical repair patterns for conditional reuse. Select only listed IDs; cover supported electrical families, prefer economical complete sequences, and note uncertainty. Never invent conditions or change engineering constraints. Your explanation is audit metadata; the curator compiles all executable advice from measurements.'),
                ('human',__import__('json').dumps(dict(catalog=catalog,utilities=utility_summary(state['records']),objective='Complete repair with fewer physical trials and compact context. Retain different supported electrical mechanisms.')))])
            patterns=curate_selection(proposal,catalog);planner.valid()
            candidate=make_policy(state['records'],mode='compact',patterns=patterns,parent=parent['policy_hash'])
            atomic_json(folder/'proposal.json',proposal.model_dump());atomic_json(folder/'policy.json',candidate)
            status='candidate';error=None
        except Exception as exc:status='reflection_failed';error=f'{type(exc).__name__}: {exc}'
        with self.lock():
            current=self.state();item=current['generations'][-1]
            if item['folder']!=str(folder):raise ValueError('Generation changed concurrently')
            item.update(status=status,error=error)
            current['events'].append(dict(kind=status,generation=str(folder)));self.write(current)
        return folder

    def recover_interrupted(self,folder):
        """Close an abandoned reflection, preserving raw calls; never retry it."""
        with self.lock():
            state=self.state();item=next(g for g in state['generations'] if g['folder']==str(Path(folder).resolve()))
            if item['status']=='reflecting':
                item.update(status='reflection_interrupted',error='Interrupted reflection retained; no automatic extra call')
                state['events'].append(dict(kind='reflection_interrupted',generation=item['folder']));self.write(state)

    def decide(self,folder,pairs):
        folder=Path(folder).resolve()
        with self.lock():
            state=self.state();item=next(g for g in state['generations'] if g['folder']==str(folder))
            if item['status'] in ('promoted','rejected'):
                receipt=read(folder/'receipt.json')
                if seal(receipt,'receipt_hash')!=receipt or receipt['receipt_hash']!=item['receipt_hash']:raise ValueError('Receipt changed')
                return receipt
            if item['status']!='candidate':raise ValueError('No pending candidate')
            old=load_policy(state['active']);new=load_policy(folder/'policy.json')
            if old['policy_hash']!=item['parent'] or new['parent']!=old['policy_hash']:raise ValueError('Stale candidate')
            raw=[];families={};evidence={};final_errors=[]
            for left,right in pairs:
                a,b=load_episode(left),load_episode(right)
                for p,e in ((left,a),(right,b)):
                    r=extract_record(p);families[e['source_structure_id']]=r['initial']['family']
                    evidence[str(Path(p).resolve())]=file_digest(Path(p))
                    evidence.update(e['evidence_paths'])
                    evidence.update(r['final_evidence'])
                    if not r['final_verified'] or not r['valid'] or r['final_complete']!=e['terminal']['accepted']:
                        final_errors.append(str(Path(p)))
                if a['source_structure_id'] not in state['protected']:raise ValueError('Validation source was not reserved')
                raw.append((a,b))
            receipt=compare_updates(raw,old['policy_hash'],new['policy_hash'],set(new['training_structures'])|set(old['training_structures']),families)
            required={r['initial']['family'] for r in old['records']+new['records']} - {'unsupported'}
            missing_families=[f for f in required if sum(v==f for v in families.values())<2]
            receipt.update(parent=old['policy_hash'],candidate=new['policy_hash'],evidence=evidence,
                final_recheck_errors=final_errors,insufficient_family_validation=missing_families)
            receipt['promoted']=receipt['promoted'] and not final_errors and not missing_families
            receipt=seal(receipt,'receipt_hash');atomic_json(folder/'receipt.json',receipt)
            item['status']='promoted' if receipt['promoted'] else 'rejected'
            item['receipt_hash']=receipt['receipt_hash']
            if receipt['promoted']:state['active']=str(folder/'policy.json')
            state['events'].append(dict(kind=item['status'],generation=str(folder)));self.write(state)
            return receipt

    def rollback(self,path):
        path=str(Path(path).resolve())
        with self.lock():
            state=self.state();allowed={str(self.root/'initial_policy.json')}
            allowed.update(str(Path(g['folder'])/'policy.json') for g in state['generations'] if g['status']=='promoted')
            if path not in allowed:raise ValueError('Rollback target was never active')
            policy=load_policy(path);state['active']=path
            state['events'].append(dict(kind='rollback',policy=policy['policy_hash']));self.write(state)
