"""Exact research-goal acceptance and separate smooth search guidance."""
import math
import numpy as np


def _lookup(mapping,key):
    return {str(k).casefold():v for k,v in mapping.items()}.get(str(key).casefold())


def goal_series(profiles,measurements,goal):
    p=np.sum([c['p_load_kw'] for c in profiles['channels']],axis=0)
    pv=np.sum([c['p_pv_kw'] for c in profiles['channels']],axis=0)
    idx=np.arange(round(goal.start_hour*4),round(goal.end_hour*4))
    if goal.metric=='load_energy_kwh':return float(p[idx].sum()*.25)
    if goal.metric=='pv_energy_kwh':return float(pv[idx].sum()*.25)
    if goal.metric=='peak_load_kw':return float(p[idx].max())
    if goal.metric=='peak_load_hour':return float(idx[np.argmax(p[idx])]/4)
    if goal.metric=='max_load_ramp_kw':return float(np.max(np.abs(np.diff(p[idx])))) if len(idx)>1 else 0.
    if goal.metric=='load_pv_correlation':
        if min(np.std(p[idx]),np.std(pv[idx]))<1e-10:return None
        return float(np.corrcoef(p[idx],pv[idx])[0,1])
    vals=[]
    for i in idx:
        if i>=len(measurements):return None
        r=measurements[i]
        if goal.metric in ('source_power_kw','reverse_flow_hours'):v=r.get('source_kw')
        elif goal.metric=='bus_voltage_pu':
            phases=_lookup(r.get('bus_phase_voltage_pu',{}),goal.element_id)
            if not phases:return None
            if goal.phase:v=_lookup(phases,goal.phase)
            else:
                vals.extend(phases.values());continue
        elif goal.metric=='line_loading':
            currents=r.get('line_current_a',{});norms=r.get('line_normamps',{})
            names=[goal.element_id] if goal.element_id else list(currents)
            if not names:return None
            for name in names:
                a=_lookup(currents,name);b=_lookup(norms,name)
                if a is None or b is None or b<=0:return None
                vals.append(a/b)
            continue
        else:
            tx=r.get('transformer_metrics',{})
            names=[goal.element_id] if goal.element_id else list(tx)
            if not names:return None
            for name in names:
                item=_lookup(tx,name)
                if item is None:return None
                vals.append(item.get('max_phase_loading_ratio'))
            continue
        vals.append(v)
    if not vals or any(v is None or not math.isfinite(v) for v in vals):return None
    if goal.metric=='reverse_flow_hours':return float(np.count_nonzero(np.array(vals)<-.01)*.25)
    return float(getattr(np,goal.aggregation)(vals))


def goal_scale(goal):
    typical={'bus_voltage_pu':.01,'line_loading':.25,'transformer_loading':.25,
        'load_pv_correlation':.5,'reverse_flow_hours':1,'peak_load_hour':2}.get(goal.metric)
    return typical or max(1.,max(abs(x) for x in (goal.lower,goal.upper) if x is not None)*.2)


def assess_goals(profiles,measurements,contract):
    rows=[]
    for g in contract.goals:
        value=goal_series(profiles,measurements,g)
        lower=max(0.,g.lower-value) if value is not None and g.lower is not None else 0.
        upper=max(0.,value-g.upper) if value is not None and g.upper is not None else 0.
        gap=(lower+upper)/goal_scale(g) if value is not None else 1e6
        rows.append(dict(id=g.id,metric=g.metric,value=value,lower=g.lower,upper=g.upper,
            passed=value is not None and gap<=1e-7,normalized_gap=gap,
            diagnosis='No finite measurement for the selected target' if value is None else
                'Within target' if gap<=1e-7 else 'Below target' if lower else 'Above target'))
    return dict(goals_pass=all(r['passed'] for r in rows),goals=rows,
        total_goal_gap=sum(r['normalized_gap'] for r in rows))


def search_signals(profiles,measurements,contract,assessment):
    """Return continuous proxies and intervals; exact acceptance never uses these proxies."""
    p=np.sum([c['p_load_kw'] for c in profiles['channels']],axis=0)
    signals=[];lower=[];upper=[]
    for g,r in zip(contract.goals,assessment['goals']):
        scale=goal_scale(g);value=r['value'];lo=g.lower;hi=g.upper
        if g.metric=='peak_load_hour':
            idx=np.arange(round(g.start_hour*4),round(g.end_hour*4));hours=idx/4
            inside=(hours>=(lo if lo is not None else 0))&(hours<=(hi if hi is not None else 24))
            if inside.any() and (~inside).any():
                value=float(np.max(p[idx[~inside]])-np.max(p[idx[inside]])+.001)
                scale=max(1.,float(p.max())*.1);lo=None;hi=0
        if g.metric=='reverse_flow_hours' and len(measurements)==96:
            powers=np.sort([r.get('source_kw',float('nan')) for r in measurements[round(g.start_hour*4):round(g.end_hour*4)]])
            scale=max(1.,float(p.max())*.1)
            # Two independent order-statistic constraints preserve both duration bounds.
            if g.lower is not None and g.lower>0:
                k=int(math.ceil(g.lower*4));v=powers[k-1] if k<=len(powers) else float('nan')
                signals.append(float(v)/scale);lower.append(-np.inf);upper.append(-.011/scale)
            if g.upper is not None and g.upper<len(powers)*.25:
                k=int(math.floor(g.upper*4));signals.append(float(powers[k])/scale)
                lower.append(-.009/scale);upper.append(np.inf)
            continue
        signals.append((value if value is not None and np.isfinite(value) else 1e6)/scale)
        lower.append(lo/scale if lo is not None else -np.inf);upper.append(hi/scale if hi is not None else np.inf)
    return np.array(signals),np.array(lower),np.array(upper)
