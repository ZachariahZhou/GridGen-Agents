#!/usr/bin/env python3
"""Reload a coverage matrix and write compact numerical evidence and paper figures."""
import argparse
import csv
import json
from pathlib import Path
import math
import networkx as nx
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from feeder_agents.agent_results import read_grid_result
from feeder_agents.research_intent import audit_research_delivery
from feeder_agents.research_catalog import CATALOG

LABELS = ['Power flow','Voltage control','PV integration','PV screening','Phase balancing',
          'Losses / loading','Reconfiguration','Power transfer','Topology','Load distribution','MV-LV coordination','Line installation']
FAMILIES = list(CATALOG)


def read(p): return json.loads(Path(p).read_text())
def save(p,v): p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str)+'\n')
def table(p,rows):
    if not rows:return
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


def model_data(path):
    raw=read(path);g=nx.Graph()
    tx=path.name=='case.json'
    if tx:
        g.add_nodes_from(int(b[0]) for b in raw['bus'])
        g.add_edges_from((int(e[0]),int(e[1])) for e in raw['branch'] if e[10])
        demand={int(b[0]):1000*b[2] for b in raw['bus']}
        source=next(int(b[0]) for b in raw['bus'] if b[1]==3)
        voltage={int(b[0]):b[9] for b in raw['bus']}
        total=sum(demand.values());pv=None;ties=[];transformers=[];equipment=[]
        tier={n:'Transmission' for n in g}
    else:
        g.add_nodes_from(b['id'] for b in raw['buses'])
        transformers=raw.get('transformers',[])
        g.add_edges_from((e['bus1'],e['bus2']) for e in raw['lines']+transformers)
        source=raw['source_bus'];demand={n:0. for n in g}
        for load in raw['loads']:demand[load['bus']]+=load['kw']
        voltage={b['id']:b.get('voltage_kv',raw['voltage_kv']) for b in raw['buses']}
        total=sum(demand.values());pv=sum(l['pv_kw'] for l in raw['loads']);ties=raw.get('tie_lines',[])
        tier={n:('LV' if voltage[n]<1 else 'MV') for n in g}
        catalog=raw.get('equipment_catalog',{});equipment=[]
        for e in raw['lines']:
            c=catalog.get(e['conductor'],{})
            equipment.append(dict(line_id=e['id'],construction=e['construction'],length_km=e['length_km'],
                voltage_kv=voltage[e['bus1']],installation=c.get('installation'),conductor=e['conductor'],
                normamps=c.get('normamps'),r_ohm_km=(c.get('rmatrix') or [None])[0],
                x_ohm_km=(c.get('xmatrix') or [None])[0]))
    depths=nx.single_source_shortest_path_length(g,source)
    degrees=[d for _,d in g.degree()]
    features=dict(nodes=len(g),edges=g.number_of_edges(),connected=nx.is_connected(g),
        cycle_rank=g.number_of_edges()-len(g)+nx.number_connected_components(g),
        mean_degree=float(np.mean(degrees)),max_degree=max(degrees),leaf_fraction=degrees.count(1)/len(g),
        max_source_depth=max(depths.values()),weighted_load_depth=sum(demand[n]*depths.get(n,0) for n in g)/total,
        total_kw=total,pv_kw=pv,tie_count=len(ties),transformer_count=len(transformers),
        mv_nodes=sum(v>=1 for v in voltage.values()),lv_nodes=sum(v<1 for v in voltage.values()),
        voltage_levels=';'.join(map(str,sorted(set(voltage.values())))))
    features['normalized_load_depth']=features['weighted_load_depth']/max(1,features['max_source_depth'])
    return features,g,tier,ties,equipment,source


def figure(fig,path):
    fig.savefig(path.with_suffix('.png'),dpi=220,bbox_inches='tight')
    fig.savefig(path.with_suffix('.pdf'),bbox_inches='tight')
    plt.close(fig)


def plots(root,rows,metrics,graphs,equipment):
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,
        'axes.spines.right':False,'pdf.fonttype':42,'axes.titleweight':'bold'})
    output=root/'figures';output.mkdir(exist_ok=True)
    lookup={r['id']:r for r in rows};byid={}
    for m in metrics:byid.setdefault(m['id'],[]).append(m)
    fig,ax=plt.subplots(figsize=(8,5))
    matrix=np.full((len(FAMILIES),3),np.nan)
    for j,fam in enumerate(FAMILIES):
        for i in range(3):
            r=lookup.get(f'{fam}_{i+1}')
            if r:matrix[j,i]=int(r['passed'])
    ax.imshow(matrix,cmap=ListedColormap(['#d8896b','#4b9a88']),vmin=0,vmax=1,aspect='auto')
    for j,fam in enumerate(FAMILIES):
        for i in range(3):
            r=lookup.get(f'{fam}_{i+1}')
            if r:ax.text(i,j,f"{r['actual_cases']} cases / {r['n_buses']} buses",ha='center',va='center',color='#162b35',fontsize=8)
    ax.set_xticks(range(3),['Configuration 1','Configuration 2','Configuration 3'])
    ax.set_yticks(range(len(FAMILIES)),LABELS);ax.set_title('Natural-language generation: twelve purpose families')
    ax.set_xlabel('Green: verified delivery; orange: unmet task; each cell is one request')
    figure(fig,output/'purpose_coverage')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    colors={'distribution':'#317a9b','hierarchical':'#c58a36','transmission':'#7154a2'}
    for domain,color in colors.items():
        ms=[m for m in metrics if m['domain']==domain]
        x=[m['nodes'] for m in ms]
        axes[0].scatter(x,[m.get('min_voltage_pu') for m in ms],s=23,c=color,label=domain,alpha=.8)
        axes[0].scatter(x,[m.get('max_voltage_pu') for m in ms],s=23,facecolors='none',edgecolors=color,alpha=.8)
        good=[m for m in ms if m.get('max_loading_ratio') is not None]
        axes[1].scatter([m['nodes'] for m in good],[m['max_loading_ratio'] for m in good],c=color,s=25,label=domain,alpha=.8)
    axes[0].set_ylabel('Bus-voltage extrema (p.u.)');axes[1].set_ylabel('Maximum branch loading / rating')
    for ax in axes:ax.set_xlabel('Number of buses');ax.grid(alpha=.18);ax.legend(frameon=False,fontsize=8)
    axes[0].set_title('Filled: minimum; hollow: maximum');axes[1].set_title('Current/rating (D); MVA/rating (T)')
    figure(fig,output/'electrical_envelope')
    fig,axes=plt.subplots(2,2,figsize=(10,7))
    for name,group in byid.items():
        fam=lookup[name]['family']
        if fam not in ('pv_integration','hosting_capacity','loss_loading'):continue
        group=sorted(group,key=lambda m:m.get('pv_capacity_ratio',0) if fam!='loss_loading' else m.get('load_scale',0))
        col=0 if fam!='loss_loading' else 1
        x=[m.get('pv_capacity_ratio') if col==0 else m.get('load_scale') for m in group]
        if None in x:continue
        label=('PV' if fam=='pv_integration' else 'Screening' if fam=='hosting_capacity' else 'Load')+f" / {group[0]['nodes']} buses"
        for k,key in enumerate(['min_voltage_pu','source_kw'] if col==0 else ['min_voltage_pu','loss_kw']):
            y=[m.get(key) for m in group]
            if None not in y:axes[k,col].plot(x,y,'o-',ms=3,lw=1,label=label)
    for j in range(2):
        axes[0,j].set_ylabel('Minimum voltage (p.u.)')
        for ax in axes[:,j]:ax.set_xlabel('PV capacity / original demand' if j==0 else 'Load multiplier');ax.grid(alpha=.2)
    axes[1,0].set_ylabel('Source active power (kW)');axes[1,0].axhline(0,color='black',lw=.6)
    axes[1,1].set_ylabel('Losses (kW)')
    axes[0,0].set_title('PV comparisons on frozen networks');axes[0,1].set_title('Load-level comparisons on frozen networks')
    axes[0,0].legend(frameon=False,fontsize=7,loc='lower right',ncol=2)
    axes[0,1].legend(frameon=False,fontsize=7,loc='lower left')
    figure(fig,output/'controlled_comparisons')
    fig,axes=plt.subplots(3,4,figsize=(14,10))
    representatives=[3,2,3,1,3,2,3,3,3,1,3,2]
    for fam,label,chosen,ax in zip(FAMILIES,LABELS,representatives,axes.flat):
        choices=[f'{fam}_{chosen}']+[f'{fam}_{i}' for i in (1,2,3)]
        name=next((n for n in choices if n in graphs),None)
        if name is None:ax.set_axis_off();continue
        g,tier,ties,source=graphs[name]
        pos=nx.kamada_kawai_layout(g)
        nc=['#c64240' if n==source else '#d9a842' if tier[n]=='LV' else '#4c86a2' if tier[n]=='MV' else '#8068a6' for n in g]
        nx.draw_networkx(g,pos,ax=ax,node_size=11 if len(g)>100 else 20,node_color=nc,width=.6,edge_color='#8d9da6',with_labels=False)
        nx.draw_networkx_edges(g,pos,ax=ax,edgelist=[(t['bus1'],t['bus2']) for t in ties],edge_color='#d28834',style='dashed',width=.9)
        ax.set_title(f'{label}\n{len(g)} buses, {g.number_of_edges()} closed branches',fontsize=9);ax.set_axis_off()
    fig.suptitle('Representative exported models — graph layouts, not geographic coordinates',fontsize=13)
    handles=[Line2D([],[],marker='o',linestyle='',color=c,label=l) for c,l in
        [('#c64240','Reference/source'),('#4c86a2','MV bus'),('#d9a842','LV bus'),('#8068a6','Transmission bus')]]
    handles.append(Line2D([],[],color='#d28834',linestyle='--',label='Normally-open tie'))
    fig.legend(handles=handles,loc='lower center',ncol=5,frameon=False)
    figure(fig,output/'representative_networks')
    fig,axes=plt.subplots(1,3,figsize=(12,3.7))
    ms=[next(iter(byid[n]),{}) for n in [f'load_distribution_{i}' for i in (1,2,3)] if n in byid]
    axes[0].bar([m['id'].split('_')[-1] for m in ms],[m['normalized_load_depth'] for m in ms],color='#4c86a2')
    axes[0].set_xticks(range(len(ms)),['Upstream','Uniform','Downstream'][:len(ms)]);axes[0].set_ylabel('Load-weighted depth / maximum depth')
    axes[0].set_title('Spatial demand (distinct networks)')
    ms=[byid[n][0] for n in [f'voltage_hierarchy_{i}' for i in (1,2,3)] if n in byid]
    x=np.arange(len(ms));axes[1].bar(x,[m['mv_nodes'] for m in ms],label='MV',color='#4c86a2')
    axes[1].bar(x,[m['lv_nodes'] for m in ms],bottom=[m['mv_nodes'] for m in ms],label='LV',color='#d9a842')
    axes[1].set_xticks(x,[str(m['nodes']) for m in ms]);axes[1].set_xlabel('Total buses');axes[1].set_ylabel('Buses per layer');axes[1].legend(frameon=False);axes[1].set_title('Explicit MV-LV structure')
    for installation,color in [('aerial_bundle','#4c86a2'),('buried_direct','#d9a842'),('buried_duct','#8068a6')]:
        es=[e for e in equipment if e.get('installation')==installation and e['family']=='line_construction']
        axes[2].scatter([e['r_ohm_km'] for e in es],[e['normamps'] for e in es],s=15,c=color,alpha=.6,label=installation.replace('_',' '))
    axes[2].set_xlabel('Catalog phase resistance (ohm/km)');axes[2].set_ylabel('Current rating (A)');axes[2].set_title('Selected LV products');axes[2].legend(frameon=False,fontsize=7)
    fig.tight_layout();figure(fig,output/'construction_evidence')


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);args=p.parse_args();root=args.root.resolve()
    selected=read(root/'selection.json')
    rows=[];metrics=[];graphs={};equipment=[];audits=[]
    for name,stage in selected.items():
        folder=root/stage/name;r=read(folder/'evaluation.json');briefpath=folder/'designs/design/brief.json'
        count=0;audit={};directory=None
        if briefpath.exists():
            brief=read(briefpath);resultpath=folder/'designs/design/result.json'
            output=read(resultpath) if resultpath.exists() else {}
            if output.get('outcome'):
                kind=brief['plan_type'];group={'feeder':'experiment','paired_study':'study','transmission':'transmission','hierarchical':'hierarchical'}[kind]
                verified=read_grid_result(folder,'design',group);audit=audit_research_delivery(brief,verified)
                audits.append(dict(id=name,**audit));directory=Path(output['outcome']['directory'])
                models=sorted(directory.glob('sample_*/case.json' if kind=='transmission' else 'experiments/variant_*/sample_*/feeder.json' if kind=='paired_study' else 'sample_*/feeder.json'))
                measurements=audit.get('measurements',[])
                for j,path in enumerate(models):
                    features,g,tier,ties,es,source=model_data(path)
                    measure=measurements[j] if j<len(measurements) else {}
                    # Supplement the planner-selected measurements with the
                    # same recorded physical outputs for cross-case figures.
                    from feeder_agents.research_metrics import research_measurements
                    raw=(read(path.parent/'validation.json').get('metrics',{}) if kind=='transmission'
                        else read(path.parent/'simulation.json'))
                    physical=research_measurements(raw,transmission=kind=='transmission')
                    extra={k:physical[k] for k in ('min_voltage_pu','max_voltage_pu','loss_kw','max_loading_ratio','max_vuf_percent','source_kw') if k in physical}
                    m=dict(id=name,family=r['family'],domain=r['domain'],case_index=j,
                        model_path=str(path.relative_to(root)),**{**measure,**extra},**features)
                    metrics.append(m);count+=1
                    equipment.extend(dict(id=name,family=r['family'],case_index=j,**e) for e in es)
                    if name not in graphs:graphs[name]=(g,tier,ties,source)
        checks=dict(r.get('checks',{}));checks['final_reload']=audit.get('accepted',False)
        model_rows=[m for m in metrics if m['id']==name]
        checks['actual_bus_count']=bool(model_rows) and all(m['nodes']==r['n_buses'] for m in model_rows)
        row={k:r.get(k) for k in ('id','family','variant','domain','n_buses','seed','model','status','seconds','interpretation_attempts','error_type')}
        row.update(passed=bool(checks) and all(checks.values()),actual_cases=count,
            evidence=str((folder/'evaluation.json').relative_to(root)))
        rows.append(row)
    table(root/'requests.csv',rows);table(root/'measurements.csv',metrics);table(root/'equipment.csv',equipment)
    save(root/'artifact_audit.json',audits)
    totals=dict(requests=len(rows),passed=sum(r['passed'] for r in rows),exported_cases=len(metrics),
        accepted_cases=sum(r['actual_cases'] for r in rows if r['passed']),
        core_requests=sum(r['family']!='combined' for r in rows),combined_requests=sum(r['family']=='combined' for r in rows))
    save(root/'summary.json',dict(totals=totals,records=rows))
    plots(root,rows,metrics,graphs,equipment)
    lines=['# Twelve-purpose grid-model generation experiments','','## Question and protocol','',
        'Can natural-language research purposes be translated into justified model conditions and verified exported models? '
        'Twelve purpose families each have three configurations, plus three combined-purpose requests. '
        'Each configuration is a distinct construction seed. PV/load variants share their base network. '
        'The model comes from the local `.env`; the recorded live model is qwen3.7-plus. '
        'Requests, proposal traces, manifests, native models and solver results are retained. '
        'This is a development coverage matrix, not a held-out generalization estimate or a comparison against another generator.','',
        'Eight existing purposes are retained. Four construction-focused purposes add topology, spatial load allocation, '
        'MV-LV coordination inputs and installation-specific LV equipment. They reuse engineering generators and '
        'must not be described as twelve novel algorithms.','', '## Results','',
        f"Verified requests: **{totals['passed']}/{totals['requests']}**. Exported evaluated models: **{totals['exported_cases']}**, "
        f"of which **{totals['accepted_cases']}** belong to accepted requests. Paired construction baselines are excluded from these model counts.",'',
        '| Purpose | Requests accepted | Exported cases | Requested bus counts |', '|---|---:|---:|---|']
    for fam,label in zip(FAMILIES+['combined'],LABELS+['Combined purposes']):
        rs=[r for r in rows if r['family']==fam]
        lines.append(f"| {label} | {sum(r['passed'] for r in rs)}/{len(rs)} | {sum(r['actual_cases'] for r in rs)} | {', '.join(str(r['n_buses']) for r in rs)} |")
    lines+=['','## Interpretation','',
        'The evidence concerns model generation, original requirement preservation and specific model prerequisites. '
        'It does not execute downstream controllers, switching optimizers or security solvers. '
        'Hosting-capacity screening is a finite PV-level scan. Actual reverse flow is established by negative source active power. '
        'Topology and spatial-policy examples with different networks are coverage examples, not matched causal comparisons. '
        'Electrical-response search remains a separate optional capability and is not rebenchmarked by this purpose-only matrix.','',
        'MV-LV examples are checked for connected voltage layers and correctly rated explicit transformer endpoints. '
        'Installation examples retain conductor impedances, ratings, installation method and catalog provenance. '
        'Distribution branch loading uses current/rating; transmission uses apparent-power/rating.','',
        '## Data and figures','',
        '- `requests.csv`: one row per request, selected evidence path, latency and outcome.',
        '- `measurements.csv`: one row per exported variant, electrical and graph measurements.',
        '- `equipment.csv`: line parameters, installation and current ratings.',
        '- `artifact_audit.json`: exported-model rechecks.',
        '- `selection.json`: exact evidence selected for each request; original attempts remain available.',
        '- `figures/`: five English-labeled PDF/PNG figure groups; the network atlas uses graph layouts.','',
        'A sandbox transport failure occurred before any remote model response in the initial three probes; '
        'those records are retained separately and are not electrical-model failures. '
        'Any additional development failures and repairs are described in `REPAIR_NOTES.md` when present.','',
        'Rebuild tables and figures without LLM calls:', '', '```bash',
        f'.venv/bin/python scripts/summarize_core_intent_matrix.py --root {root.relative_to(Path.cwd())}', '```','']
    (root/'REPORT.md').write_text('\n'.join(lines))
    print(json.dumps(totals,indent=2))


if __name__=='__main__':main()
