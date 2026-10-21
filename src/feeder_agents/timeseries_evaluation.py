"""Numerical delivery, operating limits and energy evaluated separately."""
import math


def evaluate_daily(profiles,measurements,plan):
    rows=[]
    for i,timestamp in enumerate(profiles['timestamps']):
        r=measurements[i] if i<len(measurements) else {}
        converged=bool(r.get('converged'))
        matched=converged and r.get('index')==i and r.get('timestamp')==timestamp
        if matched:
            for c in profiles['channels']:
                for field,array,name in [('load_element_kw','p_load_kw',c['element_id']),
                        ('load_element_kvar','q_load_kvar',c['element_id']),
                        ('generation_element_kw','p_pv_kw','pv_'+c['element_id'])]:
                    if field=='generation_element_kw' and c['pv_capacity_kw']==0:continue
                    actual=r.get(field,{}).get(name.casefold())
                    expected=c[array][i]
                    if actual is None or not math.isfinite(actual) or not math.isclose(actual,expected,rel_tol=2e-5,abs_tol=2e-3):
                        matched=False
        vmin=r.get('min_voltage_pu');vmax=r.get('max_voltage_pu')
        line_loading=max((current/r['line_normamps'][name] for name,current in r.get('line_current_a',{}).items()
            if r.get('line_normamps',{}).get(name,0)>0),default=0) if converged else None
        tx_loading=max((v['max_phase_loading_ratio'] for v in r.get('transformer_metrics',{}).values()),default=0) if converged else None
        operating=bool(converged and vmin is not None and vmax is not None and
            plan.voltage_min_pu<=vmin<=vmax<=plan.voltage_max_pu and
            max(line_loading,tx_loading)<=plan.loading_limit)
        balance=abs(r.get('source_kw',0)+r.get('generation_kw',0)-r.get('load_kw',0)-r.get('loss_kw',0)) if converged else None
        balanced=balance is not None and balance<=max(.01,2e-5*abs(r.get('load_kw',0)))
        rows.append(dict(index=i,timestamp=timestamp,converged=converged,profile_matched=bool(matched),
            operating_pass=operating,power_balance_pass=balanced,min_voltage_pu=vmin,max_voltage_pu=vmax,
            max_line_loading=line_loading,max_transformer_loading=tx_loading,
            source_kw=r.get('source_kw'),load_kw=r.get('load_kw'),load_kvar=r.get('load_kvar'),
            pv_kw=r.get('generation_kw'),loss_kw=r.get('loss_kw'),power_balance_error_kw=balance,
            error=r.get('error')))
    complete=len(measurements)==96
    delivered=complete and all(r['converged'] and r['profile_matched'] and r['power_balance_pass'] for r in rows)
    operational=delivered and all(r['operating_pass'] for r in rows)
    accepted=delivered and (operational or plan.purpose=='stress_test')
    return dict(status='completed' if accepted else 'completed_unaccepted',accepted=accepted,
        delivery_pass=delivered,operational_pass=operational,purpose=plan.purpose,
        requested_steps=96,completed_steps=len(measurements),converged_steps=sum(r['converged'] for r in rows),
        profile_matched_steps=sum(r['profile_matched'] for r in rows),operating_pass_steps=sum(r['operating_pass'] for r in rows),
        failed_intervals=[r['index'] for r in rows if not r['converged'] or not r['profile_matched'] or not r['power_balance_pass']],
        violated_intervals=[r['index'] for r in rows if r['converged'] and not r['operating_pass']],
        measured_energy={key:sum(r[field] for r in rows)*.25 if delivered else None for key,field in
            [('source_kwh','source_kw'),('load_kwh','load_kw'),('pv_kwh','pv_kw'),('loss_kwh','loss_kw')]},rows=rows)
