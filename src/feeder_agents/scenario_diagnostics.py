"""Evidence-backed failure explanations; observations are not infeasibility proofs."""


def diagnosis_text(diagnosis):
    """Render measured deficits for the outer Agent without another model call."""
    if not diagnosis or diagnosis.get('classification')=='all_targets_met':return ''
    lines=[]
    for goal in diagnosis.get('goals',[]):
        value=goal.get('final')
        measured=f'{value:.8g}' if value is not None else 'unavailable'
        lower=goal.get('required_lower');upper=goal.get('required_upper')
        bounds=f'[{lower}, {upper}]' if lower is not None and upper is not None else (f'>= {lower}' if lower is not None else f'<= {upper}')
        lines.append(f"{goal['id']} ({goal['metric']}): measured {measured}; required {bounds}.")
    if diagnosis.get('suggested_next_step'):lines.append(diagnosis['suggested_next_step'])
    if not diagnosis.get('infeasibility_proven',False):
        lines.append('This search did not prove the research task infeasible.')
    return '\n'.join(lines)


def diagnose_scenario(contract,summary,trace):
    if summary['accepted']:
        return dict(classification='all_targets_met',infeasibility_proven=False,permission_change_required=False,goals=[])
    active=[c.id for c,x in zip(contract.controls,summary['selected_parameters'])
        if min(abs(x-c.lower),abs(x-c.upper))<1e-5]
    rows=[]
    for goal,final in zip(contract.goals,summary['goals']):
        if final['passed']:continue
        observed=[g['value'] for r in trace for g in r.get('goals',[]) if g['id']==goal.id and g['value'] is not None]
        below=final['value'] is not None and goal.lower is not None and final['value']<goal.lower
        rows.append(dict(id=goal.id,metric=goal.metric,final=final['value'],
            required_lower=goal.lower,required_upper=goal.upper,
            best_observed=(max(observed) if below else min(observed)) if observed else None,
            observed_min=min(observed) if observed else None,observed_max=max(observed) if observed else None))
    upper_load_controls=[c.id for c,x in zip(contract.controls,summary['selected_parameters'])
        if c.kind=='load_window' and x>1e-5 and abs(x-c.upper)<1e-5]
    bound=bool(upper_load_controls and any(r['metric']=='transformer_loading' and r['required_lower'] is not None
        and r['final'] is not None and r['final']<r['required_lower'] for r in rows))
    projection=[r.get('curve_diagnostics',{}).get('status') for r in trace]
    return dict(classification='observed_control_bound' if bound else 'targets_unmet_within_search',
        infeasibility_proven=False,permission_change_required=False,
        suggested_action_requires_permission=bound,active_controls=active,upper_load_controls=upper_load_controls,goals=rows,
        permission_change_is_a_suggestion=True,
        suggested_next_step=('A load control reached its upper bound; this does not establish peak-cap exhaustion. '
            'One option, if the requester permits a higher load peak, is to rerun the same targets with an '
            'explicit load_peak_limit_ratio amendment; do not resize the transformer. Keep the original unmet result.' if bound else
            'Inspect target-specific deficits and redistribution diagnostics before adding controls or requesting wider permission.'),
        redistribution_attempts=sum(s=='projected' for s in projection),
        rejected_redistribution_subproblems=sum(s=='projection_infeasible' for s in projection),
        scope='Observed candidates and selected control bounds only; no global feasibility certificate.')
