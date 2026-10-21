"""Use already-authorized energy redistribution to satisfy temporal upper bounds.

The LP changes only outside fully edited windows of customers affected by an
active load control. It preserves each customer's energy, phase proportions,
load cap, and every PV value. Native AC validation remains mandatory.
"""
import numpy as np


def project_redistribution(reference,preferred,contract,parameters,masks):
    goals=[g for g in contract.goals if g.metric in ('max_load_ramp_kw','peak_load_kw') and g.upper is not None]
    report=dict(status='not_applicable',goal_ids=[g.id for g in goals])
    if not goals or not contract.preserve_load_energy:return preferred,report
    demand=np.sum([c['p_load_kw'] for c in preferred['channels']],axis=0)

    def satisfies(values,tolerance=1e-7):
        for g in goals:
            part=values[round(g.start_hour*4):round(g.end_hour*4)]
            measured=(float(np.max(np.abs(np.diff(part)))) if len(part)>1 else 0.) if g.metric=='max_load_ramp_kw' else float(part.max())
            if measured>g.upper+tolerance:return False
        return True

    if satisfies(demand):return preferred,dict(report,status='already_satisfied')
    groups={}
    for i,c in enumerate(reference['channels']):groups.setdefault(c['load_id'],[]).append(i)
    names=list(groups);count=len(names);steps=96;n=count*steps
    target=[];cap=[];fixed=[];shares=[]
    for name in names:
        indices=groups[name]
        original=np.array([reference['channels'][i]['p_load_kw'] for i in indices])
        current=np.array([preferred['channels'][i]['p_load_kw'] for i in indices])
        total=original.sum(axis=0);energy=float(total.sum())
        weights=original.sum(axis=1)/energy if energy else np.zeros(len(indices))
        if not np.allclose(original,weights[:,None]*total,atol=1e-8,rtol=1e-8):
            return preferred,dict(report,status='inconsistent_reference_phase_profiles')
        active=[mask for c,x,mask in zip(contract.controls,parameters,masks)
            if c.kind=='load_window' and abs(x)>1e-12 and (not c.load_ids or name in c.load_ids)]
        # Redistribution is permitted outside the fully edited core, including
        # its transition. Inactive or unselected customers are fixed all day.
        fixed.append(np.maximum.reduce(active)>=1-1e-12 if active else np.ones(steps,dtype=bool))
        target.append(current.sum(axis=0));cap.append(float(total.max())*contract.load_peak_limit_ratio);shares.append(weights)
    target=np.array(target);cap=np.array(cap);fixed=np.array(fixed)
    if fixed.all():return preferred,dict(report,status='no_free_redistribution_intervals')
    low=np.zeros_like(target);high=np.repeat(cap[:,None],steps,axis=1)
    low[fixed]=target[fixed];high[fixed]=target[fixed]

    from scipy import sparse
    from scipy.optimize import linprog
    identity=sparse.eye(n,format='csr')
    aggregate=sparse.hstack([sparse.eye(steps,format='csr')]*count,format='csr')
    matrices=[sparse.hstack([identity,-identity]),sparse.hstack([-identity,-identity])]
    rhs=[target.ravel(),-target.ravel()]
    for g in goals:
        start=round(g.start_hour*4);end=round(g.end_hour*4)
        if g.metric=='peak_load_kw':
            a=aggregate[start:end];matrices.append(sparse.hstack([a,sparse.csr_matrix(a.shape)]))
            rhs.append(np.full(end-start,g.upper))
        elif end-start>1:
            a=aggregate[start+1:end]-aggregate[start:end-1]
            matrices.extend([sparse.hstack([a,sparse.csr_matrix(a.shape)]),sparse.hstack([-a,sparse.csr_matrix(a.shape)])])
            rhs.extend([np.full(end-start-1,g.upper),np.full(end-start-1,g.upper)])
    equal=sparse.hstack([sparse.kron(sparse.eye(count),np.ones((1,steps))),sparse.csr_matrix((count,n))],format='csr')
    bounds=np.r_[np.c_[low.ravel(),high.ravel()],np.c_[np.zeros(n),np.full(n,np.inf)]]
    result=linprog(np.r_[np.zeros(n),np.repeat(1/np.maximum(cap,1e-12),steps)],
        A_ub=sparse.vstack(matrices,format='csr'),b_ub=np.concatenate(rhs),
        A_eq=equal,b_eq=target.sum(axis=1),bounds=bounds,method='highs',options={'time_limit':10})
    if not result.success:
        return preferred,dict(report,status='projection_infeasible' if result.status==2 else 'projection_solver_stopped',
            solver_status=int(result.status),scope='This fixed-window redistribution subproblem only; not the full research task.')
    projected=np.clip(result.x[:n].reshape(count,steps),low,high)
    energy_error=float(np.max(np.abs(projected.sum(axis=1)-target.sum(axis=1))))*.25
    if energy_error>1e-6 or not satisfies(projected.sum(axis=0)):
        return preferred,dict(report,status='projection_numerical_check_failed')
    from copy import deepcopy
    out=deepcopy(preferred)
    for j,name in enumerate(names):
        if fixed[j].all():continue
        for i,weight in zip(groups[name],shares[j]):
            a=reference['channels'][i];b=out['channels'][i]
            p=projected[j]*weight
            # Preserve exact fixed samples rather than re-rounding them.
            p[fixed[j]]=np.array(preferred['channels'][i]['p_load_kw'])[fixed[j]]
            b['p_load_kw']=p.tolist()
            b['q_load_kvar']=(p*a['base_kvar']/a['base_kw']).tolist() if a['base_kw'] else b['q_load_kvar']
    return out,dict(report,status='projected',solver='scipy.optimize.linprog/highs',
        max_customer_energy_error_kwh=energy_error,weighted_absolute_adjustment=float(result.fun),
        reference_ramp_kw=float(np.max(np.abs(np.diff(demand)))),
        projected_ramp_kw=float(np.max(np.abs(np.diff(projected.sum(axis=0))))),
        adjustable_customer_count=int(np.count_nonzero((~fixed).any(axis=1))),
        authorized_peak_ratio=contract.load_peak_limit_ratio)


def validate_redistribution(reference,preferred,actual,contract,parameters,masks,diagnostics):
    """Validate saved construction permissions without rerunning a timed LP.

    The artifact establishes a legal realized redistribution, not a claim of
    optimizer optimality. Final electrical/goal acceptance is checked separately.
    """
    def require(condition,detail):
        if not condition:raise ValueError('Scenario redistribution violates '+detail)

    if diagnostics.get('status')!='projected':
        require(actual==preferred,'saved unprojected construction')
        return
    require(contract.preserve_load_energy,'energy-preserving permission')
    goals=[g for g in contract.goals if g.metric in ('max_load_ramp_kw','peak_load_kw') and g.upper is not None]
    require(bool(goals),'requested shape constraints')
    require(len(actual.get('channels',[]))==len(reference['channels']),'channel count')
    from copy import deepcopy
    expected=deepcopy(preferred);groups={}
    for i,(a,b,c) in enumerate(zip(reference['channels'],preferred['channels'],actual['channels'])):
        p=np.asarray(c.get('p_load_kw',[]));q=np.asarray(c.get('q_load_kvar',[]))
        require(p.shape==q.shape==(96,) and np.isfinite(p).all() and np.isfinite(q).all(),'finite 96-point curves')
        active=[mask for control,x,mask in zip(contract.controls,parameters,masks)
            if control.kind=='load_window' and abs(x)>1e-12 and (not control.load_ids or a['load_id'] in control.load_ids)]
        locked=np.maximum.reduce(active)>=1-1e-12 if active else np.ones(96,dtype=bool)
        if locked.all():require(c==b,'unselected or fully fixed customer')
        require(np.array_equal(p[locked],np.asarray(b['p_load_kw'])[locked]),'fixed-window demand')
        cap=max(a['p_load_kw'])*contract.load_peak_limit_ratio
        require(np.min(p)>=-1e-8 and np.max(p)<=cap+1e-8,'customer peak permission')
        require(abs(sum(p)-sum(a['p_load_kw']))*.25<=1e-6,'customer daily energy')
        expected_q=p*(a['base_kvar']/a['base_kw']) if a['base_kw'] else np.asarray(b['q_load_kvar'])
        require(np.allclose(q,expected_q,rtol=1e-10,atol=1e-9),'fixed P/Q ratio')
        expected['channels'][i]['p_load_kw']=c['p_load_kw']
        expected['channels'][i]['q_load_kvar']=c['q_load_kvar']
        groups.setdefault(a['load_id'],[]).append(i)
    for indices in groups.values():
        original=np.asarray([reference['channels'][i]['p_load_kw'] for i in indices])
        energy=original.sum()
        shares=original.sum(axis=1)/energy if energy else np.zeros(len(indices))
        current=np.asarray([actual['channels'][i]['p_load_kw'] for i in indices])
        require(np.allclose(current,shares[:,None]*current.sum(axis=0),rtol=1e-10,atol=1e-8),'customer phase allocation')
    expected['energy']={name:sum(sum(c[field]) for c in actual['channels'])*.25 for name,field in
        [('load_kwh','p_load_kw'),('load_kvarh','q_load_kvar'),('pv_kwh','p_pv_kw')]}
    require(expected==actual,'protected metadata, PV, or energy accounting')
    demand=np.sum([c['p_load_kw'] for c in actual['channels']],axis=0)
    for g in goals:
        part=demand[round(g.start_hour*4):round(g.end_hour*4)]
        measured=(np.max(np.abs(np.diff(part))) if len(part)>1 else 0.) if g.metric=='max_load_ramp_kw' else part.max()
        require(measured<=g.upper+1e-7,'requested shape bound '+g.id)
