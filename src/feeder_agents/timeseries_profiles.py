"""Phase-aware daily profiles; no language model generates individual values."""
import hashlib
import json
import math
from pathlib import Path
import random
import re

from .timeseries_schema import DailyScenarioPlan


def load_model(path):
    from .schemas import Feeder
    from .hierarchy import HierarchicalFeeder
    payload=json.loads(Path(path).read_text())
    return (HierarchicalFeeder if 'transformers' in payload else Feeder).model_validate(payload)


def _channels(feeder):
    hierarchy=hasattr(feeder,'transformers')
    for load in feeder.loads:
        if hierarchy:
            if len(load.phases)!=1:
                raise ValueError('Hierarchy time series requires single-phase customer connections')
            parts=[(load.id,load.phases,load.kw,load.kvar,load.pv_kw)]
        elif feeder.phase_mode=='unbalanced':
            if not load.phase_powers:
                raise ValueError('Unbalanced loads require explicit phase powers')
            parts=[(f'{load.id}_p{p.phase}',[p.phase],p.kw,p.kvar,p.pv_kw) for p in load.phase_powers]
        else:
            parts=[(load.id,[1,2,3],load.kw,load.kvar,load.pv_kw)]
        for name,phases,p,q,pv in parts:
            yield dict(element_id=name,bus_id=load.bus,phases=phases,
                load_id=load.id,category=load.category,base_kw=p,base_kvar=q,pv_capacity_kw=pv)


def _smooth(rng):
    anchors=[rng.uniform(-1,1) for _ in range(13)]
    anchors[-1]=anchors[0]
    return [anchors[i//8]*(1-i%8/8)+anchors[i//8+1]*(i%8/8) for i in range(96)]


def _prior(category,h):
    bump=lambda center,width: math.exp(-.5*((h-center)/width)**2)
    if category=='commercial':return .3+.65*bump(13,3.5)
    if category=='agricultural':return .3+.45*bump(7,2)+.4*bump(16,2.5)
    return .28+.3*bump(7.5,1.5)+.7*bump(19.5,2.3)


def build_profiles(feeder, plan: DailyScenarioPlan, *, source_library=None):
    plan=DailyScenarioPlan.model_validate(plan)
    channels=list(_channels(feeder))
    ids=[c['element_id'].casefold() for c in channels]
    if not channels or len(set(ids))!=len(ids):
        raise ValueError('Daily scenarios require unique, nonempty load element IDs')
    all_ids=[b.id for b in feeder.buses]+[e.id for e in feeder.lines+feeder.tie_lines]+ids
    if hasattr(feeder,'transformers'):all_ids.extend(t.id for t in feeder.transformers)
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+',s) for s in all_ids):
        raise ValueError('Unsafe DSS identifier in saved feeder')
    if plan.pv_reference=='no_pv' and any(c['pv_capacity_kw']>0 for c in channels):
        raise ValueError('no_pv cannot silently remove existing PV; use pv_scale=0 for an explicit PV-off scenario')
    library=None
    if plan.profile_source=='simbench':
        asset=Path(source_library) if source_library else Path(__file__).parent/'data'/'daily_simbench_profiles.json'
        library=json.loads(asset.read_text())
        provenance=dict(library['provenance'],asset_sha256=hashlib.sha256(asset.read_bytes()).hexdigest(),
            source_day=plan.source_day,clock_transfer='Source civil-clock shape transplanted to the requested local day; no geographic/weather calibration')
    else:
        provenance=dict(source='Analytic research priors v1',calibrated=False,
            description='Gaussian activity envelopes, linear-interpolated correlated diversity, and a solar sine envelope; no empirical calibration')
    shared=_smooth(random.Random(plan.seed))
    cloud=[max(.1,min(1,.65+.3*math.sin(i*.12)+.1*math.sin(i*.37))) for i in range(96)]
    notes=['Fixed-control quasi-static AC time series; not a dynamic simulation.',
        'Saved load kW/kvar and PV kW meanings are explicitly assigned by this scenario contract.',
        'Individual demand peaks need not coincide; feeder peak is measured, not assumed.',
        'PV is modeled as unity-power-factor constant-P generation at existing connections.',
        'Curve diversification and cloudy attenuation are research assumptions, not weather forecasts.']
    for c in channels:
        seed=int(hashlib.sha256(f'{plan.seed}:{c["load_id"]}'.encode()).hexdigest()[:16],16)
        rng=random.Random(seed);local=_smooth(rng)
        if library:
            day=library['days'][plan.source_day]
            names=library['categories'][c['category']]
            name=names[seed%len(names)];p=day['loads'][name]['p'];q=day['loads'][name]['q']
            pv=day['pv'][library['pv_profiles'][plan.seed%len(library['pv_profiles'])]]
            c['profile_id']=name;c['pv_profile_id']=library['pv_profiles'][plan.seed%len(library['pv_profiles'])]
        else:
            p=[_prior(c['category'],i/4) for i in range(96)];q=None
            pv=[max(0,math.sin(math.pi*(i/4-plan.sunrise_hour)/(plan.sunset_hour-plan.sunrise_hour)))**1.5
                if plan.sunrise_hour<i/4<plan.sunset_hour else 0 for i in range(96)]
            c['profile_id']='prior_'+c['category'];c['pv_profile_id']='prior_solar'
        p=[v*(1+plan.diversity*(.6*shared[i]+.4*local[i])) for i,v in enumerate(p)]
        # Source columns are per-unit profiles; peak mode explicitly normalizes
        # the selected daily shape. Base-multiplier mode retains its magnitude.
        denom=max(p) if plan.load_reference=='individual_peak' else 1
        if denom<=0:raise ValueError('A selected load profile has no positive demand')
        c['p_load_kw']=[v/denom*c['base_kw']*plan.load_scale for v in p]
        if plan.reactive_mode=='source_shape':
            qmax=max(abs(v) for v in q)
            if qmax==0 and c['base_kvar']>0:raise ValueError('Zero reactive source cannot represent nonzero reference kvar')
            qdenom=(qmax or 1) if plan.load_reference=='individual_peak' else 1
            c['q_load_kvar']=[v/qdenom*c['base_kvar']*plan.load_scale for v in q]
        else:
            c['q_load_kvar']=[v/denom*c['base_kvar']*plan.load_scale for v in p]
        c['p_pv_kw']=[min(1,max(0,v))*c['pv_capacity_kw']*plan.pv_scale*
            (cloud[i] if plan.condition=='cloudy' else 1) for i,v in enumerate(pv)]
    energy={key:sum(sum(c[field]) for c in channels)*.25 for key,field in
        [('load_kwh','p_load_kw'),('load_kvarh','q_load_kvar'),('pv_kwh','p_pv_kw')]}
    return dict(schema_version=1,timestamps=plan.timestamps(),interval_hours=.25,
        channels=channels,energy=energy,provenance=provenance,assumptions=notes)
