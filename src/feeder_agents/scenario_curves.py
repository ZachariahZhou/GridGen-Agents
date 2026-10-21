"""Bounded, reproducible curve edits; no feeder or equipment mutation."""
from copy import deepcopy
import numpy as np
from .scenario_contract import ScenarioDesignPlan

CURRENT_CURVE_ALGORITHM='constrained_redistribution_v1'
LEGACY_CURVE_ALGORITHM='bounded_windows_v1'


def _mask(control):
    hours=np.arange(96)/4
    inside=(hours>=control.start_hour)&(hours<control.end_hour)
    weights=inside.astype(float)
    if control.transition_hours:
        distance=np.maximum(control.start_hour-hours,hours-(control.end_hour-.25))
        ramp=(~inside)&(distance<control.transition_hours)
        weights[ramp]=.5*(1+np.cos(np.pi*distance[ramp]/control.transition_hours))
    return weights


def _restore_energy(values,reference,freedom,cap):
    if cap==0:return values
    free=freedom>1e-12; locked=~free
    target=float(np.sum(reference)-np.sum(values[locked]))
    if target < -1e-8 or target>np.sum(free)*cap+1e-8:
        raise ValueError('Energy preservation is infeasible for this bounded window edit')
    if not np.any(free):
        if abs(target)>1e-8:raise ValueError('No unedited intervals remain to preserve daily energy')
        return values
    weights=np.maximum(reference[free],cap*1e-9)*freedom[free]
    lo=-max(1.,cap/float(np.min(weights)));hi=-lo
    for _ in range(80):
        mid=(lo+hi)/2
        if np.clip(values[free]+weights*mid,0,cap).sum()<target:lo=mid
        else:hi=mid
    values[free]=np.clip(values[free]+weights*((lo+hi)/2),0,cap)
    return values


def transform_profiles(baseline,contract,parameters,*,algorithm=CURRENT_CURVE_ALGORITHM,diagnostics=None):
    if algorithm not in (CURRENT_CURVE_ALGORITHM,LEGACY_CURVE_ALGORITHM):
        raise ValueError('Unknown curve construction algorithm')
    contract=ScenarioDesignPlan.model_validate(contract)
    if len(parameters)!=len(contract.controls):raise ValueError('One parameter is required per control')
    for x,c in zip(parameters,contract.controls):
        if not np.isfinite(x) or not c.lower-1e-12<=x<=c.upper+1e-12:raise ValueError('Parameter outside authorized bounds')
    known={c['load_id'] for c in baseline['channels']}
    for control in contract.controls:
        if set(control.load_ids)-known:raise ValueError('Unknown load selector: '+str(set(control.load_ids)-known))
    out=deepcopy(baseline)
    for a,b in zip(baseline['channels'],out['channels']):
        p=np.array(a['p_load_kw']);pv=np.array(a['p_pv_kw']);influence=np.zeros(96)
        cap=float(np.max(p))*contract.load_peak_limit_ratio
        changed=False
        for x,c in zip(parameters,contract.controls):
            if x==0 or (c.load_ids and a['load_id'] not in c.load_ids):continue
            mask=_mask(c)
            if c.kind=='load_window':
                p=p+mask*x*(cap-p) if x>0 else p*(1+mask*x)
                influence=np.maximum(influence,mask);changed=True
            else:
                # Only the reference profile's existing solar support can produce PV.
                mask=mask*(np.array(a['p_pv_kw'])>0)
                pv=pv+mask*x*(a['pv_capacity_kw']-pv) if x>0 else pv*(1+mask*x)
        if changed:
            if contract.preserve_load_energy:p=_restore_energy(p,np.array(a['p_load_kw']),1-influence,cap)
            b['p_load_kw']=p.tolist()
            b['q_load_kvar']=(p*(a['base_kvar']/a['base_kw'])).tolist() if a['base_kw'] else a['q_load_kvar']
        b['p_pv_kw']=pv.tolist()
    if algorithm==CURRENT_CURVE_ALGORITHM:
        from .scenario_projection import project_redistribution
        out,report=project_redistribution(baseline,out,contract,parameters,[_mask(c) for c in contract.controls])
        if diagnostics is not None:diagnostics.update(report)
    out['energy']={name:sum(sum(c[field]) for c in out['channels'])*.25 for name,field in
        [('load_kwh','p_load_kw'),('load_kvarh','q_load_kvar'),('pv_kwh','p_pv_kw')]}
    return out
