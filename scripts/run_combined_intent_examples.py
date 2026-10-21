#!/usr/bin/env python3
"""Bounded live probes of combined purposes, provenance and model suitability."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


CASES = {
    'combined_en': dict(request='Generate one 31-bus 10 kV rural unbalanced three-phase feeder with total load 180 kW. '
        'Compare PV penetration effects for voltage control and phase balancing, while retaining feeder reconfiguration options. '
        'Choose three useful PV levels and suitable normally-open ties. Freeze the physical network, phase connections and demand across cases. '
        'I will provide the controllers and switching optimizer. Include single-phase laterals.',
        purposes=['pv_integration', 'voltage_control', 'phase_balancing', 'network_reconfiguration'], accepted=True),
    'combined_zh': dict(request='\u751f\u6210\u4e00\u676129\u4e2a\u8282\u70b9\u300110kV\u3001\u603b\u8d1f\u8377180kW\u7684\u57ce\u5e02\u9988\u7ebf\uff0c\u7528\u4e8e\u5149\u4f0f\u63a5\u5165\u5f71\u54cd\u3001\u7535\u538b\u63a7\u5236\u548c\u914d\u7535\u7f51\u91cd\u6784\u7814\u7a76\u3002'
        '\u8bf7\u81ea\u4e3b\u9009\u62e9\u4e09\u4e2a\u5149\u4f0f\u6bd4\u4f8b\u8fdb\u884c\u5bf9\u6bd4\uff0c\u5e76\u914d\u7f6e\u5408\u9002\u7684\u5e38\u5f00\u8054\u7edc\u7ebf\uff1b\u5404\u6848\u4f8b\u7684\u7f51\u7edc\u3001\u8bbe\u5907\u548c\u8d1f\u8377\u4fdd\u6301\u4e0d\u53d8\u3002\u63a7\u5236\u548c\u91cd\u6784\u7b97\u6cd5\u7531\u6211\u63a5\u5165\u3002',
        purposes=['pv_integration', 'voltage_control', 'network_reconfiguration'], accepted=True),
    'reverse_bounds': dict(request='Generate one 23-bus 10 kV feeder with total load 150 kW. '
        'Compare reverse flow at PV ratios 0%, 30%, 60% only. Preserve demand and the physical network.',
        purposes=['pv_integration'], accepted=False, diagnostic='reverse_flow'),
    'conflict': dict(request='Generate a 23-bus 10 kV feeder with total load 150 kW for switch-based feeder reconfiguration. '
        'Do not add any tie lines. Do not relax either requirement.',
        purposes=['network_reconfiguration'], accepted=False, diagnostic='planning_conflict'),
}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def worker(root, name):
    from feeder_agents.agent import configured_model
    from feeder_agents.agent_results import design_output
    from feeder_agents.design import design_from_request
    case = CASES[name]
    folder = root / name
    save(folder / 'input.json', case)
    model = configured_model(timeout=45, max_retries=0, max_tokens=6500, disable_thinking=True)
    started = time.monotonic()
    try:
        result = design_from_request(case['request'], folder, 'design', model=model)
        handoff = design_output(folder, result)
        save(folder / 'handoff.json', handoff)
        research = result.get('research_design', {})
        audit = result.get('research_design_acceptance', {})
        families = {p['family'] for p in research.get('purpose_analysis', [])}
        ready = handoff.get('delivery', {}).get('ready', False)
        if case['accepted']:
            checks = dict(verified_handoff=ready, purposes_covered=set(case['purposes']) <= families,
                suitability=audit.get('suitability', {}).get('satisfied', False),
                decisions_traceable=bool(research.get('decision_trace')))
        elif case['diagnostic'] == 'reverse_flow':
            unmet = {c['id'] for c in audit.get('suitability', {}).get('checks', []) if not c['passed']}
            checks = dict(no_false_handoff=not ready, electrical_model_valid=audit.get('electrical_accepted', False),
                phenomenon_diagnosed='reverse_flow' in unmet,
                explicit_levels_preserved=research.get('factor_levels', {}).get('pv_ratio') == [0., .3, .6])
        else:
            checks = dict(no_false_handoff=not ready,
                conflict_stopped=result['status'] in ('unsupported', 'needs_clarification', 'planning_failed'),
                no_model_delivered=not result.get('outcome'))
        outcome = dict(id=name, model=model.model_name, status=result['status'], checks=checks,
            checks_passed=all(checks.values()), accepted_request=case['accepted'],
            research_design=research, acceptance=audit, issues=result.get('issues', []),
            verified_delivery=ready)
    except Exception as exc:
        outcome = dict(id=name, status='error', checks_passed=False, error_type=type(exc).__name__)
    outcome['seconds'] = time.monotonic() - started
    save(folder / 'evaluation.json', outcome)
    print(json.dumps({k: outcome[k] for k in ('id', 'status', 'checks_passed', 'seconds')}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--worker', choices=CASES)
    parser.add_argument('--cases', nargs='+', choices=CASES)
    args = parser.parse_args()
    root = args.output.resolve()
    if args.worker:
        worker(root, args.worker)
        return
    save(root / 'source_manifest.json', {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path('src/feeder_agents').glob('*.py'))})
    rows = []
    for name in args.cases or CASES:
        if (root / name / 'evaluation.json').exists():
            raise ValueError('Use a fresh output directory; retain previous development records')
        try:
            subprocess.run([sys.executable, __file__, '--output', str(root), '--worker', name], check=True, timeout=180)
            row = json.loads((root / name / 'evaluation.json').read_text())
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            row = dict(id=name, status='runner_error', checks_passed=False, error_type=type(exc).__name__)
            save(root / name / 'evaluation.json', row)
        rows.append(row)
        save(root / 'summary.json', rows)


if __name__ == '__main__':
    main()
