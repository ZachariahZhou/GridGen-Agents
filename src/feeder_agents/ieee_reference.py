"""Reference-conditioned, phase-aware radial resynthesis of trusted OpenDSS cases.

Unlike the single-voltage Feeder schema, this path retains the source's native
transformers, regulators, capacitors and wye/delta voltage-dependent loads.
Controller outcomes are never used during generation. Native solves run in a
separate process when invoked through generate_reference_cases / LangChain.
"""
from pathlib import Path
from collections import defaultdict,Counter
import copy,json,hashlib,math,re,sys,subprocess
import networkx as nx
import numpy as np

KM={1:1.609344,2:.3048,3:1.,4:.001,5:.0003048,6:.0000254,7:.00001,8:.000001}
def dump(path,obj):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,indent=2,allow_nan=False))
def node(bus):return bus.split('.')[0].lower()
def suffix(bus,phases):return '.'+'.'.join(bus.split('.')[1:] or [str(p) for p in range(1,phases+1)])
def graph(p):
    g=nx.Graph();g.add_nodes_from(b['id'].lower() for b in p['buses'])
    for e in p['lines']:g.add_edge(node(e['bus1']),node(e['bus2']),kind='switch' if e['is_switch'] else 'line',length=e['length_km'] or 0)
    for t in p['transformers']:g.add_edge(node(t['buses'][0]),node(t['buses'][1]),kind='transformer',length=0.)
    return g

def load_reference(path):
    path=Path(path).resolve();p=json.loads(path.read_text());g=graph(p)
    if not nx.is_tree(g):raise ValueError('Reference must form a radial bus-level graph after parallel regulator phases are grouped')
    for root in [path.parent,*path.parents,Path.cwd()]:
        master=root/p['master']
        if master.is_file():break
    else:raise FileNotFoundError(p['master'])
    for name,h in p['source_files'].items():
        if hashlib.sha256((master.parent/name).read_bytes()).hexdigest()!=h:raise ValueError('Reference source hash mismatch: '+name)
    p['_master_path']=str(master.resolve());p['_profile_path']=str(path)
    root=next(b['id'] for b in p['buses'] if b['id'].lower()=='sourcebus').lower();p['_root']=root
    parents=dict(nx.bfs_predecessors(g,root));depth=nx.single_source_shortest_path_length(g,root);zones={root:root}
    for b in nx.bfs_tree(g,root):
        if b==root:continue
        parent=parents[b];zones[b]=b if g[parent][b]['kind']=='transformer' else zones[parent]
    p['_zones']=zones;p['_depth']=depth
    return p

def features(p):
    g=graph(p);root=p['_root'];d=nx.single_source_shortest_path_length(g,root);length=nx.single_source_dijkstra_path_length(g,root,weight='length')
    return dict(mean_depth=float(np.mean(list(d.values()))),max_depth=max(d.values()),leaves=sum(x==1 for _,x in g.degree()),max_degree=max(dict(g.degree()).values()),mean_path_km=float(np.mean(list(length.values()))),max_path_km=max(length.values()),degree_hist=dict(Counter(str(x) for _,x in g.degree())))

def propose(reference,seed):
    """Draw a new spanning tree inside transformer/regulator zones.

    Incoming branch phase/conductor recipes remain attached to their child node.
    Parents are sampled anew among already connected compatible nodes. The prior
    depth is a conditioning variable, not a copied parent-edge instruction.
    """
    p=copy.deepcopy(reference);rng=np.random.default_rng(seed);zones=p['_zones'];depth=p['_depth'];g=graph(reference)
    phases={b['id'].lower():set(b['phase_nodes']) for b in p['buses']}
    fixed=nx.Graph();fixed.add_nodes_from(g)
    for a,b,attrs in g.edges(data=True):
        if attrs['kind']!='line':fixed.add_edge(a,b)
    incoming={}
    parents=dict(nx.bfs_predecessors(g,p['_root']))
    for line in p['lines']:
        if line['is_switch']:continue
        a,b=node(line['bus1']),node(line['bus2'])
        if parents.get(b)!=a:raise ValueError('Reverse-oriented source lines need explicit terminal-map support')
        incoming[b]=line
    new_graph=fixed.copy();newdepth={p['_root']:0}
    # Zones follow reference transformer ancestry; roots must be available first.
    for zone in sorted(set(zones.values()),key=lambda z:(depth[z],z)):
        members=[b for b in g if zones[b]==zone];connected={zone}
        # Fixed switches inside a zone are expanded whenever an endpoint enters.
        def expand():
            changed=True
            while changed:
                changed=False
                for a,b in fixed.edges():
                    if zones[a]!=zone or zones[b]!=zone:continue
                    if a in connected and b not in connected:connected.add(b);newdepth[b]=newdepth.get(a,depth[a])+1;changed=True
                    if b in connected and a not in connected:connected.add(a);newdepth[a]=newdepth.get(b,depth[b])+1;changed=True
        newdepth.setdefault(zone,depth[zone]);expand()
        todo=[b for b in members if b not in connected and b in incoming]
        # Randomized within each reference depth band; trunk phases precede fewer-phase laterals.
        todo.sort(key=lambda b:(depth[b]+rng.uniform(-.35,.35),-len(phases[b])))
        for child in todo:
            if child in connected:continue
            line=incoming[child];required=set(int(s) for s in suffix(line['bus1'],line['phases']).split('.')[1:])
            candidates=sorted(b for b in connected if required<=phases[b] and new_graph.degree(b)<max(3,max(dict(g.degree()).values())))
            if not candidates:candidates=sorted(b for b in connected if required<=phases[b])
            if not candidates:raise ValueError('No phase-compatible parent')
            weights=np.array([math.exp(-.9*(newdepth.get(b,depth[b])+1-depth[child])**2) for b in candidates]);weights/=weights.sum()
            parent=str(rng.choice(sorted(candidates),p=np.array([weights[candidates.index(b)] for b in sorted(candidates)])))
            line['bus1']=parent+suffix(line['bus1'],line['phases']);new_graph.add_edge(parent,child);newdepth[child]=newdepth.get(parent,depth[parent])+1;connected.add(child);expand()
        if set(members)!=connected:raise ValueError('Zone reconstruction left disconnected nodes')
    # Reallocate lengths within each zone and phase class, preserving its total.
    groups=defaultdict(list)
    for line in p['lines']:
        if not line['is_switch']:groups[(zones[node(line['bus2'])],line['phases'])].append(line)
    for lines in groups.values():
        total=sum(l['length_km'] for l in lines);weights=np.array([l['length_km'] for l in lines])*rng.lognormal(0,.10,len(lines));weights*=total/weights.sum()
        for l,x in zip(lines,weights):l['length_km']=float(x);l['length']=float(x/KM[l['unit_code']])
    p['generation']=dict(seed=seed,method='phase-compatible zoned radial reconstruction',reference=p['summary']['name'])
    return p

def contract_checks(a,b):
    g=graph(b);phases={x['id'].lower():set(x['phase_nodes']) for x in b['buses']}
    compatible=all(set(int(x) for x in suffix(e['bus1'],e['phases']).split('.')[1:])<=phases[node(e['bus1'])] and a['_zones'][node(e['bus1'])]==a['_zones'][node(e['bus2'])] for e in b['lines'] if not e['is_switch'])
    exact=all(a[k]==b[k] for k in ('loads','transformers','capacitors','regcontrols','buses'))
    exact=exact and all((x['id'],x['bus2'],x['phases'],x['linecode'],x['normamps'],x['is_switch'])==(y['id'],y['bus2'],y['phases'],y['linecode'],y['normamps'],y['is_switch']) for x,y in zip(a['lines'],b['lines']))
    total=lambda p:sum(e['length_km'] for e in p['lines'] if not e['is_switch'])
    fa,fb=features(a),features(b)
    rel=lambda k:fb[k]/fa[k] if fa[k] else 1.
    envelope=all(.8<=rel(k)<=1.2 for k in ('mean_depth','mean_path_km','max_path_km')) and abs(fb['leaves']-fa['leaves'])<=2 and fb['max_degree']<=fa['max_degree']+1
    return dict(radial=nx.is_tree(g),phase_compatible=compatible,exact_resources=exact,total_length_preserved=abs(total(a)-total(b))<1e-7,structural_envelope=envelope,reference_features=fa,features=fb)

def export_candidate(p,folder):
    import shutil
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);master=Path(p['_master_path'])
    for path in master.parent.iterdir():
        if path.is_file() and path.name!=master.name:shutil.copy2(path,folder/path.name)
    text=master.read_text();text=re.sub(r'/\*.*?\*/','',text,flags=re.S)
    text='\n'.join(line for line in text.splitlines() if not re.match(r'^\s*(solve|calcv|calcvoltagebases|buscoords|show|plot)\b',line,re.I))
    edits=['! Reference-conditioned new radial connectivity and length allocation.']
    for l in p['lines']:
        if not l['is_switch']:edits.append(f"Edit Line.{l['id']} bus1={l['bus1']} bus2={l['bus2']} length={l['length']:.12g}")
    (folder/'Master.dss').write_text(text+'\n'+'\n'.join(edits)+'\nSet maxiterations=100 maxcontroliter=100 tolerance=1e-9\nCalcVoltageBases\nSolve\n')
    dump(folder/'model.json',p);return folder/'Master.dss'

def baseline_metrics(master,p):
    from opendssdirect import dss as d
    d.Basic.AllowChangeDir(False);d.Text.Command(f'Compile "{Path(master).resolve()}"');d.Solution.Solve()
    names={node(l['bus']) for l in p['loads']};v=[];allv={}
    for bus in d.Circuit.AllBusNames():
        d.Circuit.SetActiveBus(bus);ph={str(n):x for n,x in zip(d.Bus.Nodes(),d.Bus.puVmagAngle()[::2]) if n in (1,2,3)};allv[bus]=ph
        if bus.lower() in names:v.extend(ph.values())
    taps={}
    for t in d.Transformers:
        tt=[]
        for w in range(1,t.NumWindings()+1):t.Wdg(w);tt.append(t.Tap())
        taps[t.Name()]=tt
    lines={}
    for l in d.Lines:lines[l.Name()]=max(d.CktElement.CurrentsMagAng()[::2])/l.NormAmps()
    return dict(converged=bool(d.Solution.Converged()),control_iterations=d.Solution.ControlIterations(),control_queue_done=bool(d.Solution.ControlActionsDone()),min_v=min(v),max_v=max(v),loss_kw=d.Circuit.Losses()[0]/1000,max_line_loading=max(lines.values()),bus_phase_voltage=allv,taps=taps,line_loading=lines)

def _generate(profile,output,seed,count,max_attempts):
    p=load_reference(profile);out=Path(output);out.mkdir(parents=True,exist_ok=True)
    refmaster=export_candidate(p,out/'reference');reference=baseline_metrics(refmaster,p);dump(out/'reference'/'baseline.json',reference)
    history=[];selected=[];seen=[graph(p)]
    for attempt in range(max_attempts):
        candidate=propose(p,seed+attempt);checks=contract_checks(p,candidate);g=graph(candidate)
        novel=not any(nx.is_isomorphic(g,prior) for prior in seen)
        row=dict(attempt=attempt,seed=seed+attempt,checks=checks,novel_unlabelled_topology=novel,accepted=False)
        if all(checks[k] for k in ('radial','phase_compatible','exact_resources','total_length_preserved','structural_envelope')) and novel:
            folder=out/f'candidate_{attempt:04d}';master=export_candidate(candidate,folder);metrics=baseline_metrics(master,candidate)
            electrical=bool(metrics['converged'] and metrics['control_queue_done'] and all(math.isfinite(metrics[k]) for k in ('min_v','max_v','loss_kw')) and abs(metrics['min_v']-reference['min_v'])<=.02 and abs(metrics['max_v']-reference['max_v'])<=.02 and .5<=metrics['loss_kw']/reference['loss_kw']<=1.5)
            dump(folder/'baseline.json',metrics);row.update(electrical_baseline_match=electrical,baseline=metrics,directory=folder.name)
            if electrical:
                row['accepted']=True;selected.append(row);seen.append(g)
        history.append(row)
        if len(selected)>=count:break
    result=dict(reference=p['summary']['name'],seed=seed,requested_count=count,accepted_count=len(selected),attempt_count=len(history),max_attempts=max_attempts,selected=selected,attempts=history,reference_baseline=reference,scope='Reference-conditioned structural resynthesis; device/load recipes and regulated interfaces inherited; no downstream control outcomes used.')
    dump(out/'generation.json',result);return result

def generate_reference_cases(profile,output,seed=1042,count=5,max_attempts=300):
    if not 1<=count<=10 or not count<=max_attempts<=1000:raise ValueError('Invalid bounded generation request')
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
    args=[sys.executable,'-m','feeder_agents.ieee_reference',str(Path(profile).resolve()),str(output),str(int(seed)),str(count),str(max_attempts)]
    result=subprocess.run(args,capture_output=True,text=True,timeout=900)
    (output/'worker.log').write_text(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError('Reference generation worker failed: '+result.stderr[-2000:])
    return json.loads((output/'generation.json').read_text())

def reference_generation_tool(profile_directory,output_directory):
    from langchain_core.tools import tool
    profiles=Path(profile_directory).resolve();output=Path(output_directory).resolve()
    @tool
    def generate_ieee_conditioned_feeders(reference: str, count: int=5, seed: int=1042) -> dict:
        """Generate new phase-aware radial feeders similar to IEEE13 or IEEE34_Mod1.
        Preserves native voltage levels, 60Hz, transformer/regulator/capacitor and
        wye/delta load recipes. Rebuilds zone topologies and lengths; checks novelty
        and reference baseline only. Does not claim arbitrary response matching.
        """
        if reference not in ('IEEE13','IEEE34_Mod1'):raise ValueError('Supported references: IEEE13, IEEE34_Mod1')
        folder=output/f'{reference}_{seed}_{count}'
        if (folder/'generation.json').exists():raise FileExistsError('Generation output already exists; use a new output directory')
        r=generate_reference_cases(profiles/f'{reference}_reference.json',folder,seed,count)
        return {k:r[k] for k in ('reference','accepted_count','requested_count','attempt_count','scope')} | {'directory':str(folder),'ready':r['accepted_count']==count,'master_files':[str(folder/s['directory']/'Master.dss') for s in r['selected']]}
    return generate_ieee_conditioned_feeders

if __name__=='__main__':_generate(sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5]))
