#!/usr/bin/env python3
"""One physical development probe per core purpose; historical records stay frozen."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

BASE='Generate one 23-bus 10 kV feeder with total load 150 kW '
TRANS='Generate one 57-bus 220 kV transmission network with total demand 250 MW '
CASES=[
    ('power_flow',BASE+'for benchmarking my external power-flow solver. Provide a valid reference model.',True),
    ('voltage_control',BASE+'for voltage regulation research. I will provide the controller. Explain your model choices.',True),
    ('pv_integration',BASE+'to compare PV penetration effects on voltage and reverse flow. Choose useful PV levels and freeze the network and demand.',True),
    ('hosting_capacity',BASE+'for hosting capacity screening. Compare a few chosen PV levels and report voltage/loading, without claiming a maximum capacity.',True),
    ('phase_balancing',BASE+'for phase-balancing algorithm research. Include phase-resolved loads and single-phase laterals; I will run the algorithm.',True),
    ('loss_loading',BASE+'to compare network losses and line loading at a few chosen load levels on the same fixed network.',True),
    ('network_reconfiguration',BASE+'for switch-based feeder reconfiguration research. Choose suitable normally-open ties; I will supply the switching optimizer.',True),
    ('transmission_transfer',TRANS+'for transmission power transfer research. Provide only the base network and explain suitable corridor choices.',True),
    ('topology_analysis',BASE+'for topology benchmarking. Choose a structured branched radial topology and explain its suitability.',True),
    ('load_distribution',BASE+'for load spatial distribution research. Use downstream-heavy demand on a compatible structured radial layout.',True),
    ('voltage_hierarchy','Generate one 31-bus rural MV-transformer-LV-customer feeder for MV-LV coordination research, with 10 kV MV, 0.4 kV LV, two transformers and total load 96 kW.',True),
    ('line_construction','Generate one 31-bus urban MV-transformer-LV-customer feeder for line installation research, with 10 kV MV, 0.4 kV LV, two transformers, total load 96 kW and directly buried LV cables.',True),
]


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False,default=str))


def worker(root,name):
    from feeder_agents.agent import configured_model
    from feeder_agents.design import design_from_request
    from feeder_agents.agent_results import design_output
    name,request,execute=next(c for c in CASES if c[0]==name)
    folder=root/name
    save(folder/'input.json',dict(request=request,execute=execute))
    model=configured_model(timeout=45,max_retries=0,max_tokens=6500,disable_thinking=True)
    started=time.monotonic()
    try:
        output=design_from_request(request,folder,'design',model=model,execute=execute)
        handoff=design_output(folder,output)
        save(folder/'handoff.json',handoff)
        brief=json.loads((folder/'designs/design/brief.json').read_text())
        research=output.get('research_design',{})
        analyses=research.get('purpose_analysis',[])
        spec=brief.get('plan',{}).get('spec',brief.get('plan',{}).get('base_spec',{}))
        checks=dict(purpose_recorded=any(p['family']==name for p in analyses),
            response_not_invented=research.get('response_target') is None,
            proposal_ready=brief.get('status')=='ready')
        if name=='phase_balancing':checks['phase_resolved']=spec.get('phase_design',{}).get('mode')=='unbalanced'
        if name=='network_reconfiguration':checks['ties_present']=spec.get('scenario',{}).get('tie_count',0)>0
        if name in ('pv_integration','hosting_capacity','loss_loading'):checks['paired_comparison']=brief.get('plan_type')=='paired_study'
        if execute:checks['verified_delivery']=handoff.get('delivery',{}).get('ready',False)
        result=dict(id=name,request=request,execute=execute,model=model.model_name,status=output['status'],
            checks=checks,passed=all(checks.values()),research_design=research,
            acceptance=output.get('research_design_acceptance'),issues=output.get('issues',[]))
    except Exception as exc:
        result=dict(id=name,execute=execute,status='error',passed=False,error_type=type(exc).__name__)
    result['seconds']=time.monotonic()-started
    save(folder/'evaluation.json',result)
    print(json.dumps({k:result[k] for k in ('id','status','passed','seconds')}),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--worker',choices=[c[0] for c in CASES])
    parser.add_argument('--cases',nargs='+',choices=[c[0] for c in CASES])
    args=parser.parse_args();root=args.output.resolve()
    if args.worker:
        worker(root,args.worker);return
    save(root/'source_manifest.json',{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path('src/feeder_agents').glob('*.py'))})
    results=[]
    for name,_,execute in CASES:
        if args.cases and name not in args.cases:continue
        if (root/name/'evaluation.json').exists():raise ValueError('Use a fresh output directory')
        try:
            subprocess.run([sys.executable,__file__,'--output',str(root),'--worker',name],timeout=180,check=True)
            row=json.loads((root/name/'evaluation.json').read_text())
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
            row=dict(id=name,execute=execute,status='runner_error',passed=False,error_type=type(exc).__name__)
            save(root/name/'evaluation.json',row)
        results.append(row);save(root/'summary.json',results)
    lines=['# Core-purpose live development probes','','One physical model-generation request per selected core family. External research algorithms are not executed. This is not a held-out generalization estimate.','',
        '| Purpose | Executed | Status | Checks pass | Seconds |','|---|---|---|---|---|']
    lines += [f"| {r['id']} | {r['execute']} | {r['status']} | {r['passed']} | {r.get('seconds',0):.1f} |" for r in results]
    (root/'REPORT.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':main()
