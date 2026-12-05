"""Measured repair episodes; local action effects and terminal outcomes stay distinct.

These artifacts are evidence for policy evaluation, not executable LLM lessons.
Loading verifies saved evidence; it does not perform a new AC solve.
"""
import json
import math
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from .artifacts import atomic_json, digest, file_digest
from .electrical_memory import _compatibility


def state_summary(measured):
    by_metric = defaultdict(float)
    violations = []
    for row in measured['constraints']:
        if row['deficit'] > 0:
            by_metric[row['metric']] += row['deficit']
            violations.append(row)
    return dict(valid=measured['valid'], accepted=measured['checks']['accepted'],
                score=measured['score'], deficits_by_metric=dict(by_metric), violations=violations)


def inference_protocol(model):
    """Hash inference options; never persist API keys, headers, or client objects."""
    keys = ('temperature', 'max_tokens', 'max_completion_tokens', 'max_retries',
            'request_timeout', 'seed', 'top_p', 'frequency_penalty', 'presence_penalty',
            'reasoning_effort', 'reasoning', 'model_kwargs', 'extra_body')
    options = {k: getattr(model, k, None) for k in keys}
    normalized = json.loads(json.dumps(options, sort_keys=True, default=str))
    url = urlsplit(str(getattr(model, 'openai_api_base', None) or ''))
    return dict(model=getattr(model, 'model_name', None),
                provider_class=f'{type(model).__module__}.{type(model).__qualname__}' if model is not None else None,
                endpoint_hash=digest(dict(scheme=url.scheme, hostname=url.hostname, port=url.port, path=url.path)),
                options_hash=digest(normalized))


def _episode_record(root):
    """Reconstruct all gate-critical metadata from mandatory raw run artifacts."""
    from .electrical_rule_policy import effect_outcome
    from .hierarchy_actions import design_contract
    from .hierarchy import HierarchicalFeeder
    root = Path(root).resolve()
    evidence = {}

    def read(path):
        path = Path(path).resolve()
        evidence[str(path)] = file_digest(path)
        return json.loads(path.read_text())

    contract = read(root / 'contract.json')
    if contract.get('execution_compatibility') != _compatibility():
        raise ValueError('Run execution compatibility changed or is missing')
    report = read(root / 'result.json')
    if report['model_calls'] and read(root / 'inference_protocol.json') != report['inference_protocol']:
        raise ValueError('Execution inference settings differ from report')
    trace = read(root / 'trace.json')
    if trace != report['trace']:
        raise ValueError('Trace and report disagree')
    initial_model = read(root / 'candidate_0000/feeder.json')
    read(root / 'candidate_0000/simulation.json')
    initial = read(root / 'candidate_0000/assessment.json')
    selected = report['selected_candidate']
    read(root / selected / 'feeder.json')
    read(root / selected / 'simulation.json')
    final = read(root / selected / 'assessment.json')
    steps = []
    for entry in trace:
        if 'action' not in entry:
            continue
        before = read(root / entry['parent'] / 'assessment.json')
        row = dict(round=entry['round'], action=entry['action'], selected=entry['selected'],
                   before=state_summary(before), error=entry.get('error'))
        if 'candidate' in entry:
            name = entry['candidate']
            read(root / name / 'feeder.json')
            read(root / name / 'simulation.json')
            after = read(root / name / 'assessment.json')
            row.update(after=state_summary(after), effect=effect_outcome(before, after))
        steps.append(row)
    total_tokens = 0
    missing_usage = 0
    expected_calls = {p.resolve() for p in (root / 'model_calls').rglob('*.json')}
    if expected_calls != {Path(p).resolve() for p in report['model_calls']} or len(expected_calls) != len(report['model_calls']):
        raise ValueError('Incomplete raw model-call evidence')
    for name in report['model_calls']:
        call = read(name)
        raw = call.get('raw') or {}
        usage = raw.get('usage_metadata') or raw.get('response_metadata', {}).get('token_usage') or {}
        tokens = usage.get('total_tokens')
        if tokens is None:
            missing_usage += 1
        else:
            total_tokens += tokens
    policies = set()
    for path in sorted(root.glob('electrical_memory_round_*.json')):
        for hint in read(path).get('experiences', []):
            if hint.get('policy_hash'):
                policies.add(hint['policy_hash'])
    summary = state_summary(final)
    if report['repair_ac_calls'] != sum(bool(e.get('ac_attempted')) for e in trace):
        raise ValueError('Repair AC accounting differs from trace')
    protocol = dict(contract=contract, model=report['model'],
                    inference_protocol=report['inference_protocol'],
                    decision_recovery_budget_per_round=report.get('decision_recovery_budget_per_round', 0))
    structure = design_contract(HierarchicalFeeder.model_validate(initial_model))
    record = dict(schema='electrical_repair_episode_v1', compatibility=contract['execution_compatibility'],
                  episode_role=contract['episode_role'],
                  initial_model_hash=digest(initial_model),
                  source_structure_id=digest({k: v for k, v in structure.items() if k not in ('loads', 'total_kw', 'phase_pv_totals')}),
                  protocol=protocol, protocol_hash=digest(protocol), observed_policy_hashes=sorted(policies),
                  assigned_policy_hash=report.get('experience_policy_hash'),
                  initial=state_summary(initial), steps=steps,
                  accepted_actions=[e['action'] for e in trace if e.get('selected')],
                  terminal=dict(accepted=summary['accepted'], valid=summary['valid'], score=summary['score'],
                                remaining_deficits=summary['deficits_by_metric'], violations=summary['violations'],
                                stop_reason=report['stop_reason'], contract_preserved=report['contract_preserved'],
                                failure_is_infeasibility_proof=False),
                  cost=dict(repair_ac_calls=report['repair_ac_calls'],
                            model_calls=len(report['model_calls']), known_tokens=total_tokens,
                            total_tokens=total_tokens if not missing_usage else None, missing_usage_calls=missing_usage),
                  evidence_paths=evidence,
                  interpretation='Terminal failure does not negate useful intermediate effects. Saved measurements are not a fresh independent AC recheck.')
    record['episode_hash'] = digest(record)
    return record


def write_episode(root, model=None):
    """Persist raw-evidence reconstruction; model cannot restamp execution settings."""
    record = _episode_record(root)
    atomic_json(Path(root) / 'episode.json', record)
    return record


def load_episode(path):
    record = json.loads(Path(path).read_text())
    if digest({k: v for k, v in record.items() if k != 'episode_hash'}) != record['episode_hash']:
        raise ValueError('Episode checksum changed')
    if record['compatibility'] != _compatibility():
        raise ValueError('Episode source compatibility changed')
    for name, expected in record['evidence_paths'].items():
        if file_digest(Path(name)) != expected:
            raise ValueError('Episode evidence changed')
    if _episode_record(Path(path).parent) != record:
        raise ValueError('Episode metadata differs from raw evidence reconstruction')
    return record


def compare_trajectories(policy, pairs, incumbent=None):
    """Conservative development gate, not a claim of statistical significance.

Pure comparator; production activation calls validate_trajectory_policy to
authenticate files and recompute accepted-state labels first.
"""
    seen = set()
    training = set(policy['training_structures']) | set((incumbent or {}).get('training_structures', []))
    regressions, gains, missing_usage, comparisons = [], [], [], []
    for baseline, candidate in pairs:
        if any(r.get('episode_role') != 'validation' for r in (baseline, candidate)):
            raise ValueError('Only explicitly designated validation episodes may promote a policy')
        source = baseline['source_structure_id']
        if source in seen or source in training:
            raise ValueError('Repeated or training-overlapping trajectory source')
        seen.add(source)
        if any(baseline[k] != candidate[k] for k in ('source_structure_id', 'initial_model_hash', 'protocol_hash')):
            raise ValueError('Unpaired initial model or protocol')
        for record, expected in ((baseline, (incumbent or {}).get('policy_hash')), (candidate, policy['policy_hash'])):
            if record['assigned_policy_hash'] != expected or set(record['observed_policy_hashes']) - {expected}:
                raise ValueError('Trajectory policy identity mismatch')
        b, c = baseline['terminal'], candidate['terminal']
        bc, cc = baseline['cost'], candidate['cost']
        for cost in (bc, cc):
            if any(v is not None and (not math.isfinite(v) or v < 0) for v in cost.values()):
                raise ValueError('Invalid trajectory cost')
        for final in (b, c):
            if any(not math.isfinite(v) or v < 0 for v in final['remaining_deficits'].values()):
                raise ValueError('Invalid terminal deficit')
        missing = bc['total_tokens'] is None or cc['total_tokens'] is None
        if missing:
            missing_usage.append(source)
        regression = not c['contract_preserved'] or not c['valid'] or (b['accepted'] and not c['accepted'])
        gain = c['accepted'] and not b['accepted']
        if b['accepted'] == c['accepted']:
            regression |= any(c['remaining_deficits'].get(k, 0) > b['remaining_deficits'].get(k, 0) + 1e-10
                              for k in set(b['remaining_deficits']) | set(c['remaining_deficits']))
            # Equal final feasibility must not hide a more expensive strategy.
            keys = ['repair_ac_calls', 'model_calls'] + ([] if missing else ['total_tokens'])
            regression |= any(cc[k] > bc[k] for k in keys)
            gain |= c['accepted'] and not missing and any(cc[k] < bc[k] for k in keys)
        if regression:
            regressions.append(source)
        if gain and not regression:
            gains.append(source)
        comparisons.append(dict(source=source, baseline=baseline['episode_hash'], candidate=candidate['episode_hash'],
                                baseline_accepted=b['accepted'], candidate_accepted=c['accepted'],
                                baseline_cost=bc, candidate_cost=cc))
    return dict(policy_hash=policy['policy_hash'], baseline_policy_hash=(incumbent or {}).get('policy_hash'),
                promoted=len(seen) >= 4 and not regressions and not missing_usage and bool(gains),
                regressions=regressions, gains=gains, missing_usage=missing_usage, comparisons=comparisons,
                scope='Complete bounded repair trajectories on independent development-validation networks',
                rule='At least four independent paired networks; no lost completion or contract, no increased deficits/cost at equal completion; at least one completion or verified cost gain; complete token accounting')


def validate_trajectory_policy(policy, episode_pairs, incumbent=None):
    """Validate stored episodes and replay engineering checks; no new AC calls."""
    from .electrical_rule_policy import check_policy
    from .hierarchy import HierarchicalFeeder, historical_hierarchy_spec
    from .hierarchy_feedback import verify_saved_feedback, assessment
    check_policy(policy)
    if incumbent is not None:
        check_policy(incumbent)
    pairs, files = [], {}
    for baseline_path, candidate_path in episode_pairs:
        pair = []
        for path in (baseline_path, candidate_path):
            path = Path(path).resolve()
            episode = load_episode(path)
            root = path.parent
            contract = json.loads((root / 'contract.json').read_text())
            report = json.loads((root / 'result.json').read_text())
            spec = historical_hierarchy_spec(contract['spec'])
            folder = root / report['selected_candidate']
            feeder = HierarchicalFeeder.model_validate_json((folder / 'feeder.json').read_text())
            verify_saved_feedback(root, feeder, spec)
            final = assessment(feeder, spec, json.loads((folder / 'simulation.json').read_text()))
            summary = state_summary(final)
            if (episode['terminal']['accepted'] != summary['accepted'] or
                episode['terminal']['remaining_deficits'] != summary['deficits_by_metric'] or
                not episode['terminal']['contract_preserved']):
                raise ValueError('Episode terminal label differs from replay')
            files[str(path)] = file_digest(path)
            pair.append(episode)
        pairs.append(pair)
    receipt = compare_trajectories(policy, pairs, incumbent)
    receipt.update(episode_pairs=[[str(Path(a).resolve()), str(Path(b).resolve())] for a, b in episode_pairs],
                   episode_files=files, verification='Saved AC measurements, contract replay and terminal reevaluation; not a fresh solver run')
    receipt['receipt_hash'] = digest(receipt)
    return receipt
