"""Common research measurements derived from recorded solver quantities."""
import math


def research_measurements(raw, *, transmission=False):
    result=dict(raw)
    if transmission:
        if raw.get('losses_mw') is not None:
            result['loss_kw']=1000*raw['losses_mw']
        result['max_loading_ratio']=raw.get('max_branch_loading')
        return result
    currents=raw.get('line_current_a',{})
    ratings=raw.get('line_normamps',{})
    complete=bool(currents) and all(k in ratings and isinstance(ratings[k],(int,float)) and
        math.isfinite(ratings[k]) and ratings[k]>0 and isinstance(v,(int,float)) and math.isfinite(v)
        for k,v in currents.items())
    result['max_loading_ratio']=max(currents[k]/ratings[k] for k in currents) if complete else None
    return result


def study_observations(rows):
    """Report observed phenomena without turning them into invented user targets."""
    powers=[r['source_kw'] for r in rows if isinstance(r.get('source_kw'),(int,float)) and math.isfinite(r['source_kw'])]
    return dict(source_power_samples=len(powers),
        reverse_flow_detected=any(p < -1e-6 for p in powers) if powers else None,
        import_export_contrast=(any(p>1e-6 for p in powers) and any(p < -1e-6 for p in powers)) if powers else None,
        scope='Observed static cases only; no hosting-capacity or temporal export guarantee')
