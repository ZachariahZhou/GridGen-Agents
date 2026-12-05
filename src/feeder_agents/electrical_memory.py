"""Conditional electrical effects from replayed MV/LV repair trajectories.

Evidence is advisory: effects are local observations, not universal causal laws.
Every transferred action still requires current permissions and a fresh AC solve.
"""
import importlib.metadata
import json
import math
import sqlite3
import statistics
from collections import defaultdict
from pathlib import Path

from .artifacts import atomic_json,digest,file_digest
from .verified_memory import VerifiedMemory

METRICS=('mv_min_voltage_pu','mv_max_voltage_pu','lv_min_voltage_pu',
         'lv_max_voltage_pu','max_line_loading_ratio','max_transformer_loading_ratio','max_vuf_percent')


def _compatibility():
    from .planning_memory import compatibility_signature
    return digest(dict(source=compatibility_signature(),solvers={n:importlib.metadata.version(n)
        for n in ('opendssdirect.py','dss-python','numpy')}))


def metric_summary(assessment):
    grouped=defaultdict(list)
    for c in assessment['constraints']:
        if c['metric'] in METRICS:grouped[c['metric']].append(c)
    result={}
    for metric,rows in grouped.items():
        values=[c['actual'] for c in rows]
        if any(v is None or not math.isfinite(float(v)) for v in values):raise ValueError('Missing or nonfinite electrical measurement')
        if len({c['operator'] for c in rows})!=1:raise ValueError('Ambiguous electrical metric direction')
        result[metric]=dict(value=(min(values) if rows[0]['operator']=='ge' else max(values)),
            deficit=max(c['deficit'] for c in rows),operator=rows[0]['operator'])
    return result


def electrical_context(feeder,spec,assessment):
    metrics=metric_summary(assessment)
    installations=sorted({feeder.equipment_catalog[e.conductor].get('installation','unspecified')
        for e in feeder.lines if next(b for b in feeder.buses if b.id==e.bus1).voltage_kv<1})
    rx=[]
    for e in feeder.lines:
        if next(b for b in feeder.buses if b.id==e.bus1).voltage_kv>=1:continue
        code=feeder.equipment_catalog[e.conductor]
        r=code.get('rmatrix',[code.get('r1',0)])[0]
        x=code.get('xmatrix',[code.get('x1',0)])[0]
        if r>0 and x>0:rx.append(float(r)/float(x))
    limits={c['metric']:c['threshold'] for c in assessment['constraints'] if c['metric'] in METRICS}
    return dict(domain='hierarchical_distribution',voltage_kv=[spec.voltage_kv,spec.lv_voltage_kv],
        frequency_hz=feeder.frequency_hz,installations=installations,limits=limits,
        equipment_profile=spec.lv_equipment_profile,lv_line_r_over_x_median=statistics.median(rx) if rx else None,
        violation_modes=sorted(k for k,v in metrics.items() if v['deficit']>1e-9),
        severity={k:v['deficit'] for k,v in metrics.items() if v['deficit']>1e-9},
        pv_ratio=spec.pv_ratio,power_factor=spec.power_factor,kw_per_user=spec.total_kw/spec.users,
        users=spec.users,transformers=spec.transformer_count,valid=assessment['valid'])


def similar_context(a,b):
    """Conservative applicability gate, then a bounded electrical-distance weight."""
    if not a['valid'] or not b['valid'] or not a['violation_modes']:return 0.
    if any(a[k]!=b[k] for k in ('domain','voltage_kv','frequency_hz','installations','limits','violation_modes','equipment_profile')):return 0.
    if abs(a['pv_ratio']-b['pv_ratio'])>.25 or abs(a['power_factor']-b['power_factor'])>.05:return 0.
    ra,rb=a['lv_line_r_over_x_median'],b['lv_line_r_over_x_median']
    if (ra is None)!=(rb is None) or (ra is not None and not .5<=ra/rb<=2):return 0.
    ratio=a['kw_per_user']/b['kw_per_user']
    if not .5<=ratio<=2:return 0.
    distances=[abs(math.log(ratio)),abs(a['pv_ratio']-b['pv_ratio']),abs(a['power_factor']-b['power_factor'])]
    for metric in a['violation_modes']:
        ratio=(a['severity'][metric]+.01)/(b['severity'][metric]+.01)
        if not .25<=ratio<=4:return 0.
        distances.append(abs(math.log(ratio)))
    return 1/(1+sum(distances))


def metric_effects(before,after):
    a,b=metric_summary(before),metric_summary(after)
    if set(a)!=set(b):raise ValueError('Electrical metric coverage changed')
    return {k:dict(before=a[k]['value'],after=b[k]['value'],value_change=b[k]['value']-a[k]['value'],
                   deficit_reduction=a[k]['deficit']-b[k]['deficit']) for k in a}


def _same_assessment(saved,replayed):
    if saved['valid']!=replayed['valid'] or saved['checks']['accepted']!=replayed['checks']['accepted']:return False
    a,b=metric_summary(saved),metric_summary(replayed)
    return set(a)==set(b) and all(math.isclose(a[k][q],b[k][q],rel_tol=1e-5,abs_tol=1e-6)
        for k in a for q in ('value','deficit'))


class ElectricalRepairMemory(VerifiedMemory):
    """Observed action effects, independently AC-replayed before cross-case reuse."""
    def __init__(self,path,*,read_only=False):
        super().__init__(path);self.read_only=read_only
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS electrical_episodes '
                       '(id TEXT PRIMARY KEY, compatibility TEXT, payload TEXT, checksum TEXT, invalid_reason TEXT)')

    def retrieve(self,spec,limit=6):
        # Electrical advice needs current measurements and current legal actions.
        return []

    def ingest(self,root,spec,selected):
        if self.read_only:return 0
        from .hierarchy import HierarchicalFeeder,export_hierarchy
        from .hierarchy_feedback import assessment
        from .hierarchy_workflow import solve_isolated
        from .hierarchy_inverse import acceptable_step
        root=Path(root).resolve()
        super().ingest(root,spec,selected)  # action replay, preserved contract and stored-score consistency
        report=json.loads((root/'result.json').read_text())
        events=[r for r in report['trace'] if 'candidate' in r and 'error' not in r]
        if not events:return 0
        verification=root/'electrical_verification';cache={};names={'candidate_0000'}
        for row in events:names.update((row['parent'],row['candidate']))
        for name in sorted(names):
            f=HierarchicalFeeder.model_validate(json.loads((root/name/'feeder.json').read_text()))
            stored=assessment(f,spec,json.loads((root/name/'simulation.json').read_text()))
            sim=solve_isolated(export_hierarchy(f,verification/name/'opendss'))
            replayed=assessment(f,spec,sim)
            if not _same_assessment(stored,replayed):raise ValueError('Independent AC replay differs from saved electrical measurements')
            atomic_json(verification/name/'simulation.json',sim)
            atomic_json(verification/name/'assessment.json',replayed)
            cache[name]=(f,replayed)
        base_hash=digest(cache['candidate_0000'][0].model_dump());compat=_compatibility();records=[]
        for row in events:
            before,a=cache[row['parent']];after,b=cache[row['candidate']]
            if not a['valid'] or not b['valid']:continue
            approved=acceptable_step(a,b)
            if bool(approved)!=row['selected']:raise ValueError('Replayed acceptance differs from saved repair decision')
            files={str(root/n/file):file_digest(root/n/file) for n in {row['parent'],row['candidate']}
                   for file in ('feeder.json','simulation.json')}
            for n in {row['parent'],row['candidate']}:
                for file in ('simulation.json','assessment.json'):files[str(verification/n/file)]=file_digest(verification/n/file)
            for file in ('contract.json','result.json'):files[str(root/file)]=file_digest(root/file)
            payload=dict(base_network=base_hash,context=electrical_context(before,spec,a),action=row['action'],
                before_model=digest(before.model_dump()),after_model=digest(after.model_dump()),effects=metric_effects(a,b),
                improved=bool(approved),after_accepted=b['checks']['accepted'],final_accepted=report['accepted'],
                files=files,verification='Authorized action replay plus independent isolated AC recomputation')
            key=digest(dict(before=payload['before_model'],after=payload['after_model'],action=payload['action'],context=payload['context']))
            records.append((key,compat,json.dumps(payload,allow_nan=False),digest(payload)))
        with sqlite3.connect(self.path) as db:
            for record in records:db.execute('INSERT OR IGNORE INTO electrical_episodes VALUES (?,?,?,?,NULL)',record)
        atomic_json(verification/'audit.json',dict(independent_solver_calls=len(cache),verified_events=len(records),compatibility=compat))
        return len(records)

    def invalidate(self,episode_id,reason):
        super().invalidate(episode_id,reason)
        with sqlite3.connect(self.path) as db:db.execute('UPDATE electrical_episodes SET invalid_reason=? WHERE id=?',(reason,episode_id))

    def retrieve_electrical(self,feeder,spec,assessment,options,limit=4):
        context=electrical_context(feeder,spec,assessment)
        allowed={a['kind'] for a in options.values()};groups=defaultdict(lambda:defaultdict(list))
        with sqlite3.connect(self.path) as db:
            rows=db.execute('SELECT id,payload,checksum FROM electrical_episodes WHERE compatibility=? AND invalid_reason IS NULL',(_compatibility(),)).fetchall()
        for key,raw,checksum in rows:
            payload=json.loads(raw)
            if digest(payload)!=checksum:continue
            try:valid=all(file_digest(Path(p))==h for p,h in payload['files'].items())
            except OSError:valid=False
            if not valid or payload['action']['kind'] not in allowed:continue
            # Do not call another action from this same original network an independent example.
            if payload['base_network']==digest(feeder.model_dump()):continue
            weight=similar_context(payload['context'],context)
            if weight:groups[payload['action']['kind']][payload['base_network']].append((key,payload,weight))
        result=[]
        for kind,networks in groups.items():
            samples=[];acceptances=[];ids=[];trials=0;effects=defaultdict(list);side_effects=set();rejected=0
            for events in networks.values():
                trials+=len(events);weight=max(v[2] for v in events)
                samples.append((sum(v[1]['improved'] for v in events)/len(events),weight))
                acceptances.append((sum(v[1]['after_accepted'] for v in events)/len(events),weight))
                ids.extend(v[0] for v in events)
                rejected+=sum(not v[1]['improved'] for v in events)
                side_effects.update(k for _,p,_ in events for k,e in p['effects'].items() if e['deficit_reduction'] < -1e-8)
                for metric in events[0][1]['effects']:
                    effects[metric].append((sum(v[1]['effects'][metric]['deficit_reduction'] for v in events)/len(events),
                        sum(v[1]['effects'][metric]['value_change'] for v in events)/len(events),weight))
            total=sum(w for _,w in samples)
            vector={k:dict(mean_deficit_reduction=sum(x*w for x,_,w in v)/sum(w for _,_,w in v),
                           mean_value_change=sum(y*w for _,y,w in v)/sum(w for _,_,w in v)) for k,v in effects.items()}
            result.append(dict(kind=kind,independent_networks=len(networks),observed_trials=trials,
                observed_improvement_rate=sum(x*w for x,w in samples)/total,
                observed_after_acceptance_rate=sum(x*w for x,w in acceptances)/total,electrical_effects=vector,
                possible_side_effects=sorted(side_effects),observed_rejected_trials=rejected,
                evidence_ids=sorted(ids)[:6],support='limited' if len(networks)<2 else 'multiple_independent_networks',
                applicability=context,advisory_only=True,
                interpretation='Conditional observed effects, not guaranteed benefit or permission. Candidate location and current AC acceptance still govern.'))
        return sorted(result,key=lambda x:(-x['independent_networks'],-x['observed_improvement_rate'],x['kind']))[:limit]
