#!/usr/bin/env python3
"""Physical coverage matrix for twelve research purposes, with isolated workers."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def cases():
    result = {}
    purposes = ['power_flow', 'voltage_control', 'pv_integration', 'hosting_capacity',
        'phase_balancing', 'loss_loading', 'network_reconfiguration', 'transmission_transfer',
        'topology_analysis', 'load_distribution', 'voltage_hierarchy', 'line_construction']
    for k, family in enumerate(purposes):
        for i in range(3):
            name = f'{family}_{i+1}'
            n = [23, 37, 61][i]
            kw = [180, 420, 900][i]
            scene = ['rural', 'urban', 'rural'][i]
            domain = 'distribution'
            base = f'Generate one {n}-bus 10 kV {scene} feeder with total load {kw} kW. '
            extra = ''
            if family == 'power_flow':
                extra = 'Prepare a reference for power-flow algorithm research; I will run my own solver. Select sensible model conditions.'
                if i == 2:
                    n, domain = 137, 'transmission'
                    base = 'Generate one 137-bus 220 kV transmission network with total demand 650 MW. '
            elif family == 'voltage_control':
                extra = 'Prepare it for voltage control research. Choose appropriate load placement and line parameters. I will supply the controller; do not invent a sensitivity target.'
            elif family == 'pv_integration':
                extra = 'Compare PV integration effects on voltage and reverse flow. Choose three useful PV capacity levels including an export case. Freeze demand and the physical network.'
            elif family == 'hosting_capacity':
                extra = 'Prepare a PV hosting capacity screening comparison with three different PV levels. Choose the levels and report voltage and line loading. Freeze the physical network and demand; no maximum-capacity certificate is requested.'
            elif family == 'phase_balancing':
                extra = 'Prepare it for phase balancing research with unbalanced phase-resolved loads and two single-phase laterals. I will supply the phase-reassignment algorithm.'
            elif family == 'loss_loading':
                extra = 'Compare network losses and line loading at three load multipliers of your choice, including 1.0. Keep the physical network and PV capacity fixed. These are static operating cases.'
            elif family == 'network_reconfiguration':
                extra = 'Prepare it for feeder reconfiguration research with a radial energized base and suitable normally-open tie lines. I will supply the switching optimizer.'
            elif family == 'transmission_transfer':
                n, domain = [57, 137, 223][i], 'transmission'
                base = f'Generate one {n}-bus 220 kV transmission network with total demand {[250,650,1100][i]} MW. '
                extra = 'Prepare a meshed network for transmission power transfer research. Choose appropriate source/load placement and corridors. Deliver a base model; no numerical response target is requested.'
            elif family == 'topology_analysis':
                extra = f'Prepare it for topology benchmarking. Use a {["comb", "multi-branch", "meshed"][i]} topology and retain all requested counts.'
                if i == 2:
                    n, domain = 157, 'transmission'
                    base = 'Generate one 157-bus 220 kV transmission network with total demand 750 MW. '
            elif family == 'load_distribution':
                shape = ['upstream-heavy', 'uniform', 'downstream-heavy'][i]
                extra = f'Prepare it for load spatial distribution research. Use {shape} demand allocation on a structured radial network. Keep the stated total demand exactly; choose a compatible layout.'
            elif family in ('voltage_hierarchy', 'line_construction'):
                n, kw, domain = [31, 53, 79][i], [96, 144, 240][i], 'hierarchical'
                base = f'Generate one {n}-bus {scene} MV-transformer-LV-customer feeder, including all voltage layers in that bus count, with total customer load {kw} kW and {i+2} distribution transformers. '
                if family == 'voltage_hierarchy':
                    extra = f'Prepare it for MV-LV coordination research with {[6,10,20][i]} kV MV and 0.4 kV LV. Choose reasonable customer phase allocation. I will supply the controller.'
                else:
                    installation = ['aerial bundled conductors', 'directly buried cables', 'ducted underground cables'][i]
                    extra = f'Prepare it for line installation research with 10 kV MV and 0.4 kV LV. Use {installation} on all LV lines, with documented conductor parameters and ratings. Deliver one physical case, not an equipment optimization.'
            seed = 6203 + 31*k + 7*i
            request = base + extra + f' Use random seed {seed}. Explain inferred model choices.'
            if family == 'phase_balancing' and i == 1:
                request = f'\u751f\u6210\u4e00\u6761{n}\u4e2a\u8282\u70b9、10kV、\u603b\u8d1f\u8377{kw}kW\u7684\u57ce\u5e02\u9988\u7ebf，\u7528\u4e8e\u4e09\u76f8\u4e0d\u5e73\u8861\u6cbb\u7406\u7814\u7a76。\u91c7\u7528\u4e0d\u5e73\u8861\u9010\u76f8\u8d1f\u8377，\u5305\u542b\u4e24\u6761\u5355\u76f8\u652f\u7ebf；\u8c03\u76f8\u7b97\u6cd5\u7531\u6211\u63d0\u4f9b。\u968f\u673a\u79cd\u5b50\u4e3a{seed}。\u89e3\u91ca\u63a8\u65ad\u7684\u8bbe\u8ba1\u9009\u62e9。'
            if family == 'load_distribution' and i == 1:
                request = f'\u751f\u6210\u4e00\u6761{n}\u4e2a\u8282\u70b9、10kV、\u603b\u8d1f\u8377{kw}kW\u7684\u57ce\u5e02\u9988\u7ebf，\u7528\u4e8e\u8d1f\u8377\u7a7a\u95f4\u5206\u5e03\u7814\u7a76。\u91c7\u7528\u5747\u5300\u8d1f\u8377\u5206\u914d\u548c\u7ed3\u6784\u5316\u8f90\u5c04\u62d3\u6251，\u603b\u8d1f\u8377\u4fdd\u6301\u51c6\u786e。\u968f\u673a\u79cd\u5b50\u4e3a{seed}。\u89e3\u91ca\u8bbe\u8ba1\u9009\u62e9。'
            result[name] = dict(id=name, family=family, variant=i+1, n_buses=n, domain=domain,
                seed=seed, request=request, purposes=[family])
    result['combined_distribution'] = dict(id='combined_distribution', family='combined', variant=1, n_buses=41, domain='distribution', seed=7103,
        purposes=['voltage_control','pv_integration','phase_balancing','network_reconfiguration'],
        request='Generate one 41-bus 10 kV rural feeder with total load 360 kW for voltage control, PV integration, phase balancing and feeder reconfiguration research. Use unbalanced phase-resolved loads, two single-phase laterals and suitable normally-open ties. Compare three useful PV levels on the same fixed network and demand. I will supply the controllers and switching optimizer. Use random seed 7103.')
    result['combined_hierarchy'] = dict(id='combined_hierarchy', family='combined', variant=2, n_buses=67, domain='hierarchical', seed=7117,
        purposes=['voltage_hierarchy','line_construction','voltage_control'],
        request='Generate one 67-bus urban MV-transformer-LV-customer feeder with 10 kV MV, 0.4 kV LV, three distribution transformers and total customer load 180 kW. Prepare it for MV-LV coordination, line installation research and voltage control. Use directly buried LV cables. Choose customer phases and explain equipment choices. I will provide the controller. Use random seed 7117.')
    result['combined_transmission'] = dict(id='combined_transmission', family='combined', variant=3, n_buses=197, domain='transmission', seed=7129,
        purposes=['topology_analysis','power_flow','transmission_transfer'],
        request='Generate one 197-bus 220 kV meshed transmission network with total demand 900 MW for topology benchmarking, power-flow research and transmission power transfer studies. Choose reasonable generator placement and corridors. Only a valid base model is requested, without a specified electrical-response target. Use random seed 7129.')
    return result


CASES = cases()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str)+'\n')


def worker(root, name):
    from feeder_agents.agent import configured_model
    from feeder_agents.design import design_from_request
    from feeder_agents.agent_results import design_output, read_grid_result
    from feeder_agents.research_intent import audit_research_delivery
    case = CASES[name]
    folder = root/name
    save(folder/'input.json',case)
    model = configured_model(timeout=60, max_retries=0, max_tokens=7000, disable_thinking=True)
    started = time.monotonic()
    row = dict(case, model=model.model_name)
    try:
        output = design_from_request(case['request'],folder,'design',model=model)
        handoff = design_output(folder,output)
        save(folder/'handoff.json',handoff)
        brief = json.loads((folder/'designs/design/brief.json').read_text())
        research = output.get('research_design',{})
        audit = output.get('research_design_acceptance',{})
        kind = brief.get('plan_type')
        if output.get('outcome'):
            families = {'feeder':'experiment','hierarchical':'hierarchical','transmission':'transmission','paired_study':'study'}
            verified = read_grid_result(folder,'design',families[kind])
            audit = audit_research_delivery(brief,verified)
            save(folder/'artifact_recheck.json',audit)
        selected = {p['family'] for p in research.get('purpose_analysis',[])}
        checks = dict(verified_delivery=handoff.get('delivery',{}).get('ready',False),
            reloaded_acceptance=audit.get('accepted',False),
            intended_purposes=set(case['purposes'])<=selected,
            traceable_decisions=bool(research.get('decision_trace')),
            no_invented_response=research.get('response_target') is None)
        row.update(status=output['status'],checks=checks,passed=all(checks.values()),
            plan_type=kind, acceptance=audit, research_design=research, issues=output.get('issues',[]),
            interpretation_attempts=len(brief.get('interpretation_traces',[])),
            model_directory=output.get('outcome',{}).get('directory'))
    except Exception as exc:
        row.update(status='error',passed=False,error_type=type(exc).__name__)
    row['seconds']=time.monotonic()-started
    save(folder/'evaluation.json',row)
    print(json.dumps({k:row.get(k) for k in ('id','status','passed','seconds','error_type')}),flush=True)
    return row


def launch(root,name):
    try:
        subprocess.run([sys.executable,__file__,'--output',str(root),'--worker',name],check=True,timeout=300)
        return json.loads((root/name/'evaluation.json').read_text())
    except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
        row=dict(CASES[name],status='runner_error',passed=False,error_type=type(exc).__name__)
        save(root/name/'evaluation.json',row)
        return row


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--worker',choices=CASES)
    p.add_argument('--cases',nargs='+',choices=CASES)
    p.add_argument('--jobs',type=int,default=3,choices=[1,2,3])
    args=p.parse_args(); root=args.output.resolve()
    if args.worker:
        worker(root,args.worker);return
    chosen=args.cases or list(CASES)
    root.mkdir(parents=True,exist_ok=True)
    if any((root/name).exists() for name in chosen):
        raise ValueError('Use a new output directory; previous records must remain intact')
    save(root/'protocol.json',dict(cases=[CASES[n] for n in chosen],jobs=args.jobs,
        repeats_per_configuration=1,worker_timeout_seconds=300,
        purpose='Coverage across configurations, not a held-out statistical success-rate estimate',
        independent_networks='Variants share their physical base; count paired variants separately from base networks'))
    save(root/'source_manifest.json',{str(f):hashlib.sha256(f.read_bytes()).hexdigest()
        for f in [*sorted(Path('src/feeder_agents').glob('*.py')),Path(__file__)]})
    rows=[]
    # Threads only supervise isolated subprocesses; OpenDSS never runs on these threads.
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures={pool.submit(launch,root,n):n for n in chosen}
        for future in as_completed(futures):
            rows.append(future.result());save(root/'summary.json',sorted(rows,key=lambda r:r['id']))


if __name__=='__main__':main()
