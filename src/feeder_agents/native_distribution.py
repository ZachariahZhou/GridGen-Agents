"""Aggregate-specification native DSS synthesis; no benchmark topology input.

Explicit research priors: sequence impedances at 50 Hz, catalog-like ratings,
constant grounded source, static PQ/Z/I loads, conventional regulator banks.
Not a utility equipment calibration or a replica of a named IEEE network.
"""
from pathlib import Path
from typing import Literal
import json,math,re,subprocess,sys
import numpy as np
import networkx as nx
from pydantic import BaseModel,ConfigDict,Field,model_validator

class NativeDistributionSpec(BaseModel):
    model_config=ConfigDict(extra='forbid')
    n_buses:int=Field(ge=8,le=300,description='All compiled buses, including source, regulator auxiliaries and optional secondary bus.')
    voltage_kv:Literal[4.16,6,10,12.47,20,24.9,35]
    frequency_hz:Literal[50,60]
    total_kw:float=Field(gt=0,le=50000)
    total_kvar:float=Field(ge=0,le=50000)
    length_km_min:float=Field(gt=0,le=300)
    length_km_max:float=Field(gt=0,le=300)
    occupied_load_buses:int|None=Field(default=None,ge=2,le=299)
    morphology:Literal['branched','long_trunk']='branched'
    single_phase_laterals:int=Field(default=0,ge=0,le=100)
    two_phase_laterals:int=Field(default=0,ge=0,le=100)
    regulator_banks:int=Field(default=0,ge=0,le=4)
    capacitor_kvar:float=Field(default=0,ge=0,le=20000)
    capacitor_banks:int=Field(default=0,ge=0,le=5)
    secondary_kv:Literal[0.4,0.48,4.16]|None=None
    secondary_load_fraction:float=Field(default=.08,gt=0,le=.3)
    delta_load_fraction:float=Field(default=.2,ge=0,le=1,description='Requested approximate fraction of eligible multi-phase load buses, not exact load-object count.')
    phase_weights:list[float]=Field(default_factory=lambda:[.4,.32,.28],min_length=3,max_length=3)
    load_model_weights:list[float]=Field(default_factory=lambda:[.6,.2,.2],min_length=3,max_length=3,description='PQ, constant impedance, constant current sampling weights.')
    voltage_min_pu:float=Field(default=.9,ge=.85,le=1.05)
    voltage_max_pu:float=Field(default=1.1,ge=.95,le=1.15)
    seed:int=Field(default=42,ge=0,le=2**32-100)
    source_voltage_pu:float=Field(default=1.,ge=.9,le=1.1)
    source_mvasc3:float=Field(default=1000.,ge=10,le=1000000)
    trunk_fraction:float=Field(default=0.,ge=0,le=1,description='Minimum backbone fraction forming an initial common trunk in branched morphology.')
    mean_path_km_min:float|None=Field(default=None,gt=0)
    mean_path_km_max:float|None=Field(default=None,gt=0)
    line_r1_min:float|None=Field(default=None,gt=0,description='Effective sequence resistance in ohm/km; protected during retry.')
    line_r1_max:float|None=Field(default=None,gt=0)
    line_x1_min:float|None=Field(default=None,gt=0,description='Effective sequence reactance in ohm/km at specified operating frequency.')
    line_x1_max:float|None=Field(default=None,gt=0)
    regulator_targets_v:list[float]|None=Field(default=None,description='One instrument-secondary target voltage per regulator bank.')
    @model_validator(mode='after')
    def valid(self):
        if self.length_km_min>self.length_km_max or self.voltage_min_pu>self.voltage_max_pu:raise ValueError('Contradictory interval')
        for a,b in [(self.mean_path_km_min,self.mean_path_km_max),(self.line_r1_min,self.line_r1_max),(self.line_x1_min,self.line_x1_max)]:
            if (a is None)!=(b is None) or (a is not None and a>b):raise ValueError('Incomplete or reversed engineering interval')
        if (self.line_r1_min is None)!=(self.line_x1_min is None):raise ValueError('Both R1 and X1 intervals are required')
        if self.regulator_targets_v is not None and (len(self.regulator_targets_v)!=self.regulator_banks or any(not 110<=x<=130 for x in self.regulator_targets_v)):raise ValueError('One 110–130 V target is required per regulator bank')
        backbone=self.n_buses-self.regulator_banks-int(self.secondary_kv is not None)-self.single_phase_laterals-self.two_phase_laterals
        maximum_loads=self.n_buses-self.regulator_banks-1
        if self.occupied_load_buses is not None and not int(self.secondary_kv is not None)+1<=self.occupied_load_buses<=maximum_loads:raise ValueError('Invalid occupied load-bus count')
        if backbone<max(3,self.regulator_banks+2):raise ValueError('Insufficient buses for device interfaces and phase laterals')
        if bool(self.capacitor_kvar)!=bool(self.capacitor_banks):raise ValueError('Capacitor count and rating must both be positive or zero')
        if self.secondary_kv is not None and self.secondary_kv>=self.voltage_kv:raise ValueError('Secondary voltage must be below primary')
        for weights in (self.phase_weights,self.load_model_weights):
            if any(w<0 for w in weights) or sum(weights)<=0:raise ValueError('Invalid weights')
        if min(self.phase_weights)<=0:raise ValueError('Every phase weight must be positive')
        return self

def dump(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,indent=2,allow_nan=False))
def node(bus):return bus.split('.')[0].lower()
def native_capabilities():
    return dict(scope='New static, grounded phase-explicit radial DSS circuits from aggregate requirements only; no reference import.',schema=NativeDistributionSpec.model_json_schema(),devices=['single-/two-/three-phase lines','three single-phase regulators per bank','fixed capacitor banks','one optional secondary transformer','wye/delta PQ/Z/I loads'],export='Executable OpenDSS; source-bound language compilation and native verification',unsupported=['explicit neutral displacement','dynamic control','protection','time-series generation','exact benchmark replication','arbitrary conductor or per-bus specifications','multiple secondary transformer populations'],equipment_basis='Documented research sequence-impedance and rating priors, frequency-scaled X; not utility calibration.')

def build(s,folder,attempt=0):
    rng=np.random.default_rng(np.random.SeedSequence([s.seed,attempt,20261116]));folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    secondary=int(s.secondary_kv is not None);primary=s.n_buses-s.regulator_banks-secondary;backbone=primary-s.single_phase_laterals-s.two_phase_laterals
    phases={f'b{i}':[1,2,3] for i in range(primary)};edges=[];g=nx.Graph();g.add_node('b0');depth={'b0':0}
    for i in range(1,backbone):
        if s.morphology=='long_trunk' or i<=round(s.trunk_fraction*(backbone-1)):parent=f'b{i-1}'
        else:
            candidates=[b for b in g if g.degree(b)<4];weights=np.array([1/(1+depth[b]) for b in candidates]);parent=str(rng.choice(candidates,p=weights/weights.sum()))
        child=f'b{i}';edges.append([parent,child]);g.add_edge(parent,child);depth[child]=depth[parent]+1
    for i in range(backbone,primary):
        child=f'b{i}';parent=f'b{int(rng.integers(1,backbone))}';n=1 if i<backbone+s.single_phase_laterals else 2
        phases[child]=sorted(int(p) for p in rng.choice([1,2,3],n,replace=False));edges.append([parent,child]);g.add_edge(parent,child)
    lengths=rng.lognormal(0,.35,len(edges));lengths*=rng.uniform(s.length_km_min,s.length_km_max)/sum(lengths)
    regulated=[]
    # Select distinct three-phase backbone interfaces, ordered by rooted depth.
    backbone_edges=sorted(range(backbone-1),key=lambda i:(nx.shortest_path_length(g,'b0',edges[i][1]),i))
    positions=np.linspace(.25,.7,s.regulator_banks) if s.regulator_banks else []
    indices=[]
    for f in positions:
        idx=backbone_edges[min(len(backbone_edges)-1,round(f*(len(backbone_edges)-1)))]
        if idx in indices:idx=next(i for i in backbone_edges if i not in indices)
        indices.append(idx)
    for k,i in enumerate(indices):
        parent,child=edges[i];aux=f'reg{k+1}';phases[aux]=[1,2,3];regulated.append((parent,aux));edges[i][0]=aux
    kvln=s.voltage_kv/math.sqrt(3);dss=['Clear',f'Set DefaultBaseFrequency={s.frequency_hz}',f'New Circuit.synthetic bus1=b0.1.2.3 phases=3 basekv={s.voltage_kv} pu={s.source_voltage_pu} frequency={s.frequency_hz} mvasc3={s.source_mvasc3} mvasc1={s.source_mvasc3/2}']
    # Three explicit research conductor levels. Capacity/impedance are selected
    # using estimated downstream load; parallel bundles remain one equivalent edge.
    catalog=[(.32,.35,.65,1.05,180),(.16,.32,.45,.96,320),(.08,.29,.30,.87,520)]
    physical=nx.Graph();physical.add_edges_from(edges);physical.add_edges_from(regulated)
    if secondary:physical.add_edge(f'b{max(1,backbone//2)}','secondary');phases['secondary']=[1,2,3]
    if s.mean_path_km_min is not None:
        # Path length is linear in edge lengths for this fixed tree. Blend a
        # positive random allocation toward one extremal allocation, preserving
        # total physical length. This is geometry construction, not AC tuning.
        tree0=nx.bfs_tree(physical,'b0');coef=np.array([(1+len(nx.descendants(tree0,b)))/len(physical) for a,b in edges])
        total=float(sum(lengths));target=rng.uniform(s.mean_path_km_min,s.mean_path_km_max);current=float(coef@lengths)
        extreme=np.full(len(edges),total*1e-4/len(edges));index=int(np.argmax(coef) if target>current else np.argmin(coef));extreme[index]+=total*(1-1e-4)
        end=float(coef@extreme)
        if abs(end-current)>1e-12:lengths=(1-np.clip((target-current)/(end-current),0,1))*lengths+np.clip((target-current)/(end-current),0,1)*extreme
    load_buses=[f'b{i}' for i in range(1,primary)]+(['secondary'] if secondary else [])
    if s.occupied_load_buses is not None:
        selected_loads=sorted(rng.choice(load_buses[:-1] if secondary else load_buses,s.occupied_load_buses-secondary,replace=False))
        load_buses=selected_loads+(['secondary'] if secondary else [])
    weights=rng.lognormal(0,.35,len(load_buses));weights/=sum(weights)
    if secondary:
        weights[-1]=s.secondary_load_fraction;weights[:-1]*=(1-s.secondary_load_fraction)/sum(weights[:-1])
    power=dict(zip(load_buses,weights*s.total_kw));qpower=dict(zip(load_buses,weights*s.total_kvar));tree=nx.bfs_tree(physical,'b0')
    scale=1+attempt
    selected=[]
    for i,((a,b),length) in enumerate(zip(edges,lengths)):
        descendants={b,*nx.descendants(tree,b)};kva=sum(math.hypot(power.get(n,0),qpower.get(n,0)) for n in descendants)
        amps=kva/(len(phases[b])*kvln);choice=next((c for c in catalog if c[4]>=amps*1.5),catalog[-1]);parallel=max(1,math.ceil(amps*1.5/choice[4]))
        r1,x1,r0,x0,rating=choice;r1/=parallel*scale;r0/=parallel*scale;x1*=s.frequency_hz/50/(parallel*scale);x0*=s.frequency_hz/50/(parallel*scale)
        if s.line_r1_min is not None:
            # Preserve user-specified effective impedance even during retries.
            # Ampacity remains a separate disclosed research rating assumption.
            r1=rng.uniform(s.line_r1_min,s.line_r1_max);x1=rng.uniform(s.line_x1_min,s.line_x1_max);r0=3*r1;x0=3*x1
            parallel=1;normal=max(rating,math.ceil(amps*1.5/10)*10)
        else:normal=rating*parallel*scale
        n=len(phases[b]);mat=lambda x1,x0:' | '.join(' '.join(f'{((x0+2*x1)/3 if u==v else (x0-x1)/3):.12g}' for v in range(u+1)) for u in range(n))
        code=f'code{i}';suffix='.'+'.'.join(map(str,phases[b]))
        dss.append(f'New LineCode.{code} nphases={n} units=km basefreq={s.frequency_hz} rmatrix=[{mat(r1,r0)}] xmatrix=[{mat(x1,x0)}] cmatrix=[{mat(0,0)}] normamps={normal:.12g} rg=0 xg=0')
        dss.append(f'New Line.line{i} bus1={a}{suffix} bus2={b}{suffix} phases={n} linecode={code} length={length:.12g} units=km')
        selected.append(dict(line=f'line{i}',research_tier=catalog.index(choice) if s.line_r1_min is None else None,parallel_equivalent=parallel*scale if s.line_r1_min is None else 1,r1_ohm_per_km=r1,x1_ohm_per_km=x1,estimated_downstream_kva=kva,normamps=normal))
    ratings=[25,50,100,160,250,400,630,1000,1600,2500,4000,6300,10000,16000,25000,50000]
    rating=lambda kva:next((v for v in ratings if v>=kva),50000)
    for k,(a,b) in enumerate(regulated):
        downstream={b,*nx.descendants(tree,b)};kva=sum(math.hypot(power.get(n,0),qpower.get(n,0)) for n in downstream);cap=rating(kva*1.5/3)
        for ph in [1,2,3]:
            name=f'reg{k+1}_{ph}';dss.append(f'New Transformer.{name} phases=1 windings=2 buses=[{a}.{ph} {b}.{ph}] conns=[wye wye] kvs=[{kvln:.12g} {kvln:.12g}] kvas=[{cap} {cap}] xhl=1 %rs=[0.1 0.1] mintap=.9 maxtap=1.1 numtaps=32')
            target=s.regulator_targets_v[k] if s.regulator_targets_v is not None else 120
            dss.append(f'New RegControl.control{k+1}_{ph} transformer={name} winding=2 vreg={target} band=2 ptratio={kvln*1000/120:.12g} delay=15 tapdelay=2')
    if secondary:
        cap=rating(math.hypot(power['secondary'],qpower['secondary'])*1.5);a=f'b{max(1,backbone//2)}'
        dss.append(f'New Transformer.secondary phases=3 windings=2 buses=[{a}.1.2.3 secondary.1.2.3] conns=[delta wye] kvs=[{s.voltage_kv} {s.secondary_kv}] kvas=[{cap} {cap}] xhl=4 %rs=[0.5 0.5]')
    eligible=[b for b in load_buses if len(phases[b])>1];delta=set(rng.choice(eligible,min(len(eligible),round(s.delta_load_fraction*len(eligible))),replace=False))
    global_weights=np.array(s.phase_weights);model_weights=np.array(s.load_model_weights)/sum(s.load_model_weights)
    initial_models=[m for m,w in zip([1,2,5],s.load_model_weights) if w>0];rng.shuffle(initial_models);load_index=0
    for j,b in enumerate(load_buses):
        ph=phases[b];local_kv=s.secondary_kv if b=='secondary' else s.voltage_kv
        pairs=[(ph[k],ph[(k+1)%len(ph)]) for k in range(len(ph))] if b in delta and len(ph)==3 else ([tuple(ph)] if b in delta else [(p,) for p in ph])
        fractions=np.array([global_weights[p[0]-1] for p in pairs]);fractions/=fractions.sum()
        for k,(term,w) in enumerate(zip(pairs,fractions)):
            conn='delta' if b in delta else 'wye';v=local_kv if conn=='delta' else local_kv/math.sqrt(3);model=initial_models[load_index] if load_index<len(initial_models) else int(rng.choice([1,2,5],p=model_weights));load_index+=1;bus=b+'.'+'.'.join(map(str,term))
            dss.append(f'New Load.load{j}_{k} bus1={bus} phases=1 conn={conn} kv={v:.12g} kw={power[b]*w:.12g} kvar={qpower[b]*w:.12g} model={model} vminpu=.5 vmaxpu=1.5')
    for i in range(s.capacitor_banks):
        idx=max(1,min(backbone-1,round((i+1)/(s.capacitor_banks+1)*(backbone-1))))
        dss.append(f'New Capacitor.cap{i} bus1=b{idx}.1.2.3 phases=3 kv={s.voltage_kv} kvar={s.capacitor_kvar/s.capacitor_banks:.12g}')
    dss += [f'Set VoltageBases=[{s.voltage_kv}'+(f' {s.secondary_kv}' if secondary else '')+']','Set maxiterations=100 maxcontroliter=200 tolerance=1e-9','CalcVoltageBases','Solve']
    (folder/'Master.dss').write_text('\n'.join(dss)+'\n');dump(folder/'construction.json',dict(spec=s.model_dump(),attempt=attempt,equipment=selected,assumptions='Independent aggregate-conditioned radial sampling; optional user impedance envelope overrides research sequence priors and is protected during retry. Source/regulator settings in spec; static grounded PQ/Z/I loads. Ratings estimated independently from load, not a manufacturer catalogue. No benchmark model read.'))
    return folder/'Master.dss'

def extract_native(master):
    from opendssdirect import dss as d
    d.Basic.AllowChangeDir(False);d.Text.Command(f'Compile "{Path(master).resolve()}"')
    buses=[];loads=[];lines=[];transformers=[];caps=[];regs=[];taps={}
    for b in d.Circuit.AllBusNames():
        d.Circuit.SetActiveBus(b);buses.append(dict(id=b,phase_nodes=d.Bus.Nodes(),ln_base_kv=d.Bus.kVBase(),voltage_pu=d.Bus.puVmagAngle()[::2]))
    for l in d.Loads:loads.append(dict(id=l.Name(),bus=d.CktElement.BusNames()[0],phases=d.CktElement.NumPhases(),delta=bool(l.IsDelta()),model=l.Model(),kv=l.kV(),kw=l.kW(),kvar=l.kvar()))
    for l in d.Lines:lines.append(dict(rmatrix=l.RMatrix(),xmatrix=l.XMatrix(),id=l.Name(),bus1=l.Bus1(),bus2=l.Bus2(),phases=l.Phases(),is_switch=bool(l.IsSwitch()),length=l.Length(),unit_code=int(l.Units()),length_km=l.Length(),linecode=l.LineCode(),normamps=l.NormAmps()))
    for t in d.Transformers:
        ws=[]
        for w in range(1,t.NumWindings()+1):t.Wdg(w);ws.append(dict(winding=w,kv=t.kV(),kva=t.kVA(),tap=t.Tap(),delta=bool(t.IsDelta())))
        taps[t.Name()]=[w['tap'] for w in ws];transformers.append(dict(id=t.Name(),buses=d.CktElement.BusNames(),phases=d.CktElement.NumPhases(),xhl=t.Xhl(),windings=ws))
    for c in d.Capacitors:caps.append(dict(id=c.Name(),buses=d.CktElement.BusNames(),kv=c.kV(),kvar=c.kvar(),states=c.States()))
    for r in d.RegControls:regs.append(dict(id=r.Name(),transformer=r.Transformer(),winding=r.Winding(),vreg=r.ForwardVreg(),band=r.ForwardBand()))
    load_buses={node(l['bus']) for l in loads};v=[v for b in buses if b['id'] in load_buses for n,v in zip(b['phase_nodes'],b['voltage_pu']) if n in [1,2,3]]
    d.Vsources.First();source_pu=d.Vsources.PU();d.Text.Command('? Vsource.source.MVAsc3');source_mva=float(d.Text.Result())
    summary=dict(source_voltage_pu=source_pu,source_mvasc3=source_mva,nominal_load_kw=sum(l['kw'] for l in loads),nominal_load_kvar=sum(l['kvar'] for l in loads),frequency_hz=d.Solution.Frequency(),compiled_bus_count=len(buses))
    line_ratios=[]
    for line in d.Lines:line_ratios.append(max(d.CktElement.CurrentsMagAng()[::2])/line.NormAmps())
    tx_ratios=[]
    for t in d.Transformers:
        currents=d.CktElement.CurrentsMagAng()[::2];nc=d.CktElement.NumConductors();np_=d.CktElement.NumPhases()
        for w in range(1,t.NumWindings()+1):
            t.Wdg(w);rated=t.kVA()/(t.kV()*(math.sqrt(3) if np_==3 else 1));tx_ratios.append(max(currents[(w-1)*nc:(w-1)*nc+np_])/rated)
    p=dict(summary=summary,buses=buses,loads=loads,lines=lines,transformers=transformers,capacitors=caps,regcontrols=regs,_root='b0')
    baseline=dict(max_line_loading=max(line_ratios,default=0),max_transformer_loading=max(tx_ratios,default=0),converged=bool(d.Solution.Converged()),control_queue_done=bool(d.Solution.ControlActionsDone()),min_v=min(v),max_v=max(v),loss_kw=d.Circuit.Losses()[0]/1000,taps=taps)
    return p,baseline

def audit(s,p,b):
    g=nx.Graph();g.add_nodes_from(x['id'] for x in p['buses']);g.add_edges_from((node(l['bus1']),node(l['bus2'])) for l in p['lines']);g.add_edges_from((node(t['buses'][0]),node(t['buses'][1])) for t in p['transformers']);rooted=nx.bfs_tree(g,'b0')
    supply={'b0':{1,2,3}};compatible=True
    for a,bus in nx.bfs_edges(g,'b0'):
        l=next((l for l in p['lines'] if {node(l['bus1']),node(l['bus2'])}=={a,bus}),None)
        req=set(int(x) for x in l['bus2'].split('.')[1:]) if l else {1,2,3}
        compatible &= req<=supply[a];supply[bus]=req
    r=dict(buses=len(p['buses']),frequency_hz=p['summary']['frequency_hz'],load_kw=p['summary']['nominal_load_kw'],load_kvar=p['summary']['nominal_load_kvar'],physical_length_km=sum(l['length_km'] for l in p['lines']),regulator_banks=len(p['regcontrols'])//3,secondary_transformers=sum(t['id']=='secondary' for t in p['transformers']),capacitor_kvar=sum(c['kvar'] for c in p['capacitors']),capacitor_banks=len(p['capacitors']))
    occupied={node(l['bus']) for l in p['loads']}
    r['occupied_load_buses']=len(occupied)
    r['checks']=dict(equipment_ratings=b['max_line_loading']<=1+1e-6 and b['max_transformer_loading']<=1+1e-6,occupied_load_buses=s.occupied_load_buses is None or len(occupied)==s.occupied_load_buses,exact_buses=r['buses']==s.n_buses,frequency=r['frequency_hz']==s.frequency_hz,primary_voltage=abs(next(x['ln_base_kv'] for x in p['buses'] if x['id']=='b0')*math.sqrt(3)-s.voltage_kv)<1e-6,load_p=abs(r['load_kw']-s.total_kw)<1e-5,load_q=abs(r['load_kvar']-s.total_kvar)<1e-5,length=s.length_km_min-1e-8<=r['physical_length_km']<=s.length_km_max+1e-8,regulators=r['regulator_banks']==s.regulator_banks,secondary=r['secondary_transformers']==int(s.secondary_kv is not None),capacitors=abs(r['capacitor_kvar']-s.capacitor_kvar)<1e-5 and r['capacitor_banks']==s.capacitor_banks,single_phase=sum(l['phases']==1 for l in p['lines'])==s.single_phase_laterals,two_phase=sum(l['phases']==2 for l in p['lines'])==s.two_phase_laterals,radial=nx.is_tree(g),phase_continuity=bool(compatible),converged=b['converged'] and b['control_queue_done'],base_voltage=s.voltage_min_pu-1e-6<=b['min_v'] and b['max_v']<=s.voltage_max_pu+1e-6)
    for l in p['lines']:g[node(l['bus1'])][node(l['bus2'])]['length']=l['length_km']
    for t in p['transformers']:g[node(t['buses'][0])][node(t['buses'][1])]['length']=0.
    mean_path=float(np.mean(list(nx.single_source_dijkstra_path_length(g,'b0',weight='length').values())))
    r['mean_path_km']=mean_path
    r['checks'].update(source_voltage=abs(p['summary']['source_voltage_pu']-s.source_voltage_pu)<1e-8,source_strength=abs(p['summary']['source_mvasc3']-s.source_mvasc3)<1e-4,
        mean_path=s.mean_path_km_min is None or s.mean_path_km_min-1e-7<=mean_path<=s.mean_path_km_max+1e-7,
        regulator_targets=s.regulator_targets_v is None or all(abs(x['vreg']-s.regulator_targets_v[int(x['id'].split('_')[0].replace('control',''))-1])<1e-7 for x in p['regcontrols']))
    impedance_ok=True
    if s.line_r1_min is not None:
        for l in p['lines']:
            # Native envelope matrices are symmetric with Z0=3 Z1; recover
            # effective sequence values from each exported phase matrix.
            rv=l['rmatrix'][0]-l['rmatrix'][1] if l['phases']>1 else l['rmatrix'][0]*3/5
            xv=l['xmatrix'][0]-l['xmatrix'][1] if l['phases']>1 else l['xmatrix'][0]*3/5
            impedance_ok &= s.line_r1_min-1e-7<=rv<=s.line_r1_max+1e-7 and s.line_x1_min-1e-7<=xv<=s.line_x1_max+1e-7
    r['checks']['line_impedance']=bool(impedance_ok)
    return r

def _generate(s,folder):
    import shutil
    out=Path(folder);out.mkdir(parents=True,exist_ok=True);history=[];selected=None
    for attempt in range(24 if s.line_r1_min is not None else 6):
        d=out/f'candidate_{attempt:02d}';master=build(s,d,attempt)
        try:
            p,b=extract_native(master);a=audit(s,p,b);ok=all(a['checks'].values());dump(d/'model.json',p);dump(d/'baseline.json',b);dump(d/'audit.json',a);history.append(dict(attempt=attempt,accepted=ok,audit=a,baseline=b))
            if ok:selected=d;break
        except Exception as e:history.append(dict(attempt=attempt,accepted=False,error=type(e).__name__+': '+str(e)))
    if selected:shutil.copytree(selected,out/'accepted')
    r=dict(accepted=selected is not None,attempts=history,spec=s.model_dump(),audit=history[-1].get('audit'),directory=str(out/'accepted') if selected else None)
    dump(out/'generation.json',r);return r

def generate_native(spec,output):
    s=spec if isinstance(spec,NativeDistributionSpec) else NativeDistributionSpec.model_validate(spec);out=Path(output).resolve();out.mkdir(parents=True,exist_ok=True)
    if (out/'generation.json').exists():raise FileExistsError('Native generation output exists')
    dump(out/'input_spec.json',s.model_dump());p=subprocess.run([sys.executable,'-m','feeder_agents.native_distribution',str(out/'input_spec.json'),str(out)],capture_output=True,text=True,timeout=300)
    (out/'worker.log').write_text(p.stdout+p.stderr)
    if p.returncode:raise RuntimeError(p.stderr[-1800:])
    return json.loads((out/'generation.json').read_text())

if __name__=='__main__':_generate(NativeDistributionSpec.model_validate_json(Path(sys.argv[1]).read_text()),Path(sys.argv[2]))
