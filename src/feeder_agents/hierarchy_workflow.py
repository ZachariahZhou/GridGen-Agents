"""Versioned artifacts for MV/LV generation; old single-voltage checks are not reused."""
import fcntl
import hashlib
import html
import json
import multiprocessing
from pathlib import Path
import re
import zipfile

from .artifacts import atomic_json, digest, file_digest
from .hierarchy import HierarchicalSpec, generate_hierarchy, export_hierarchy, evaluate_hierarchy


def read_hierarchy_result(root):
    """Check saved artifacts and recompute acceptance, without another power flow."""
    from .hierarchy import HierarchicalFeeder
    root=Path(root).resolve()
    result=json.loads((root/'result.json').read_text())
    if digest({k:v for k,v in result.items() if k!='result_hash'})!=result.get('result_hash'):
        raise ValueError('Hierarchy result checksum changed')
    for name,expected in result['artifacts'].items():
        path=(root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file() or file_digest(path)!=expected:
            raise ValueError('Hierarchy artifact missing or changed: '+name)
    from .hierarchy import historical_hierarchy_spec
    spec=historical_hierarchy_spec(json.loads((root/'manifest.json').read_text())['spec'])
    for sample in result['samples']:
        if not re.fullmatch(r'sample_[0-9]{5}',sample['sample_id']):raise ValueError('Invalid saved sample ID')
        if sample.get('error'):continue
        folder=root/sample['sample_id']
        feeder=HierarchicalFeeder.model_validate(json.loads((folder/'feeder.json').read_text()))
        simulation=json.loads((folder/'simulation.json').read_text())
        checked=evaluate_hierarchy(feeder,spec,simulation)
        if 'feedback' in sample:
            from .hierarchy_feedback import verify_saved_feedback
            verify_saved_feedback(folder/'feedback',feeder,spec)
        if checked['accepted']!=sample['accepted']:raise ValueError('Saved acceptance differs from current verification')
    if len(result['samples'])!=spec.count or result['accepted']!=sum(s['accepted'] for s in result['samples']):
        raise ValueError('Inconsistent hierarchy result counts')
    return result


def visualization(feeder,result,checks):
    from .visual_theme import fit_coordinates,svg_page
    xy=fit_coordinates({b.id:(b.x_km,b.y_km) for b in feeder.buses})
    buses={b.id:b for b in feeder.buses};svg=[]
    for edge in [*feeder.lines,*feeder.transformers]:
        x,y=xy[edge.bus1];xx,yy=xy[edge.bus2]
        if hasattr(edge,'kva'):
            measured=result.get('transformer_metrics',{}).get(edge.id,{})
            color='#ba8545';width=7
            label=f'{edge.id}: {edge.primary_kv}/{edge.secondary_kv}kV, {edge.kva}kVA, delta/wye lag; loading={measured.get("max_phase_loading_ratio")}'
            # Co-located windings: transformer symbol stays visible at map scale.
            svg.append(f'<rect x="{x-5}" y="{y-5}" width="10" height="10" fill="{color}" tabindex="0"><title>{html.escape(label)}</title></rect>')
        else:
            current=result.get('line_current_a',{}).get(edge.id)
            equipment=feeder.equipment_catalog[edge.conductor]
            rating=equipment['normamps']
            color='#b64b4b' if current is not None and current>rating else '#356a93' if buses[edge.bus1].voltage_kv>1 else '#318579'
            width=3 if buses[edge.bus1].voltage_kv>1 else 1.5
            label=f'{edge.id}: region={buses[edge.bus1].region_id}, {buses[edge.bus1].voltage_kv}kV, phases={edge.phases}, {edge.length_km:.5f}km, I={current}, rating={rating}A, product={edge.conductor}, installation={equipment.get("installation",edge.construction)}, R-temperature={equipment.get("resistance_temperature_c","source")}C'
        dash='6 3' if getattr(edge,'construction',None)=='cable' else 'none'
        svg.append(f'<line stroke-dasharray="{dash}" x1="{x}" y1="{y}" x2="{xx}" y2="{yy}" stroke="{color}" stroke-width="{width}" tabindex="0"><title>{html.escape(label)}</title></line>')
    for edge in feeder.tie_lines:
        x,y=xy[edge.bus1];xx,yy=xy[edge.bus2];mx,my=(x+xx)/2,(y+yy)/2
        label=f'{edge.id}: normally-open MV tie; {edge.length_km:.5f} km; I={result.get("line_current_a",{}).get(edge.id)} A; terminal status={result.get("line_open_status",{}).get(edge.id)}'
        svg.append(f'<g><title>{html.escape(label)}</title><line x1="{x}" y1="{y}" x2="{xx}" y2="{yy}" stroke="#bd7628" stroke-width="2" stroke-dasharray="8 4 2 4"/>'
                   f'<circle cx="{mx}" cy="{my}" r="5" fill="white" stroke="#bd7628" stroke-width="1.5"/>'
                   f'<text x="{mx+8}" y="{my-7}" font-size="10" fill="#925719">NO</text></g>')
    for b in feeder.buses:
        x,y=xy[b.id];label=f'{b.id}: region={b.region_id}, {b.role}, {b.voltage_kv}kV, phases={b.phases}, V={result.get("bus_phase_voltage_pu",{}).get(b.id)}, VUF={result.get("bus_vuf_percent",{}).get(b.id)}'
        color='#84719a' if b.role=='customer' else '#536a81'
        svg.append(f'<circle cx="{x}" cy="{y}" r="3" fill="{color}" tabindex="0"><title>{html.escape(label)}</title></circle>')
    for b in feeder.buses:
        if b.role in ('source','lv_bus'):
            x,y=xy[b.id]
            svg.append(f'<text x="{x+9}" y="{y-9}" font-family="Arial, sans-serif" font-size="11" fill="#45566b">{html.escape(b.id)}</text>')
    body=''.join(svg)
    state='\u901a\u8fc7' if checks['accepted'] else '\u672a\u901a\u8fc7'
    analysis=feeder.design_evidence.get('lv_equipment',{})
    decision=analysis.get('installation_decision')
    analysis_text=(decision['reason'] if decision else analysis.get('decision_notice',analysis.get('decision_source','\u65e7\u6a21\u578b')))
    if analysis.get('regions'):
        analysis_text='；'.join(r['name']+'：'+r['decision']['selected']+' — '+r['decision']['reason'] for r in analysis['regions'])
    analysis_html=html.escape(str(analysis.get('installation',''))+'：'+analysis_text)
    topology=feeder.design_evidence.get('resolved_mv_topology',{}).get('family','legacy balanced_tree')
    return svg_page('\u591a\u7535\u538b\u914d\u7535\u7f51\u7edc · MV–LV feeder','\u4e2d\u538b—\u914d\u53d8—\u4f4e\u538b—\u7528\u6237 · \u5408\u6210\u7a7a\u95f4\u5750\u6807',body,
        [('\u4e2d\u538b','#356a93'),('\u914d\u53d8（\u65b9\u5f62）','#ba8545'),('\u4f4e\u538b','#318579'),('\u7528\u6237','#84719a'),('\u5e38\u5f00\u8054\u7edc NO','#bd7628'),('\u7ebf\u8def\u8d8a\u9650','#b64b4b')],
        [('\u6bcd\u7ebf',len(feeder.buses)),('\u914d\u53d8',len(feeder.transformers)),('\u7528\u6237',len(feeder.loads)),('\u9a8c\u6536',state)],
        notes='\u4e2d\u538b\u62d3\u6251：'+topology+'；\u5e38\u5f00\u8054\u7edc\u7ebf '+str(len(feeder.tie_lines))+' \u6761（\u6a59\u8272\u70b9\u5212\u7ebf，\u7a7a\u5fc3\u5706 NO）；\u5b9e\u9645\u8fd0\u884c\u5f84\u5411。\u5b9e\u7ebf：\u67b6\u7a7a；\u865a\u7ebf：\u7535\u7f06。\u7b49\u6bd4\u4f8b\u5408\u6210\u5750\u6807，\u4ea4\u53c9\u4e0d\u4ee3\u8868\u8fde\u63a5，\u975eGIS；\u7b49\u6548\u63a5\u5730，\u65e0\u663e\u5f0f\u4e2d\u6027\u7ebf。\u4f4e\u538b\u6577\u8bbe：'+str(analysis.get('installation',''))+' · '+analysis_text)


def _solve(master,connection):
    from .simulation import simulate
    try:connection.send({'result':simulate(master)})
    except Exception as exc:connection.send({'error':f'{type(exc).__name__}: {exc}'})
    finally:connection.close()


def solve_isolated(master,timeout=45):
    context=multiprocessing.get_context('spawn')
    receive,send=context.Pipe(duplex=False)
    process=context.Process(target=_solve,args=(master,send));process.start();send.close()
    try:
        if not receive.poll(timeout):raise TimeoutError('Hierarchy solve exceeded timeout')
        response=receive.recv()
        if 'error' in response:raise ValueError(response['error'])
        return response['result']
    finally:
        receive.close();process.join(timeout=1)
        if process.is_alive():process.terminate();process.join(timeout=1)
        if process.is_alive():process.kill();process.join(timeout=1)


def run_hierarchy(spec,workspace,run_id,*,agent_feedback=False,feedback_model=None,feedback_rounds=3,request="",local_topology=False,use_memory=True,protect_customer_allocation=None,electrical_memory=False):
    from .rules import data
    if protect_customer_allocation is None:
        protect_customer_allocation='customer_allocation' in (spec.model_fields_set if isinstance(spec,HierarchicalSpec) else spec)
    if local_topology:agent_feedback=True
    if not 0<=feedback_rounds<=8:raise ValueError('Feedback rounds must be between 0 and 8')
    spec=HierarchicalSpec.model_validate(spec.model_dump() if isinstance(spec,HierarchicalSpec) else spec)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',run_id):raise ValueError('Invalid run ID')
    root=Path(workspace).resolve()/'hierarchical_experiments'/run_id
    root.mkdir(parents=True,exist_ok=True)
    # Fingerprint both model code and the electrical catalogues used in construction.
    code_root=Path(__file__).parent
    fingerprint=digest({p.name:file_digest(p) for p in sorted(code_root.glob('*.py'))})
    manifest=dict(schema_version=1,spec=spec.model_dump(),code_hash=fingerprint,
                  equipment_hash=digest(data('hierarchy_equipment.json')),
                  lv_equipment_hash=digest(data('lv_conductors.json')),
                  lv_underground_hash=digest(data('lv_underground.json')),
                  joint_equipment_hash=digest(data('equipment_joint.json')),
                  mv_equipment_hash=digest(data('conductors.json')))
    if agent_feedback:
        manifest['feedback']=dict(enabled=True,max_rounds=feedback_rounds,request=request,local_topology=local_topology,protect_customer_allocation=protect_customer_allocation,model=getattr(feedback_model,'model_name',None))
        manifest['feedback']['use_memory']=use_memory
    with (root/'.lock').open('w') as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (root/'manifest.json').exists():
            if json.loads((root/'manifest.json').read_text())!=manifest:raise ValueError('Hierarchy configuration/code changed; use a new run ID')
            if (root/'result.json').exists():
                return read_hierarchy_result(root)
        atomic_json(root/'manifest.json',manifest)
        samples=[]
        for i in range(spec.count):
            folder=root/f'sample_{i:05d}';folder.mkdir(exist_ok=True)
            seed=int.from_bytes(hashlib.sha256(f'{spec.seed}:{i}'.encode()).digest()[:4],'big')
            try:
                feeder=generate_hierarchy(spec,seed)
                atomic_json(folder/'feeder.json',feeder.model_dump())
                atomic_json(folder/'equipment_catalog.json',feeder.equipment_catalog)
                master=export_hierarchy(feeder,folder/'opendss')
                result=solve_isolated(master)
                checks=evaluate_hierarchy(feeder,spec,result)
                feedback={}
                if agent_feedback:
                    from .hierarchy_feedback import run_feedback
                    from .verified_memory import VerifiedMemory
                    from .electrical_memory import ElectricalRepairMemory
                    store=(ElectricalRepairMemory(Path(workspace)/'electrical_repair_experiences.sqlite') if electrical_memory
                           else VerifiedMemory(Path(workspace)/'feedback_experiences.sqlite')) if use_memory else None
                    revised=run_feedback(feeder,spec,result,folder/'feedback',model=feedback_model,max_rounds=feedback_rounds,request=request,local_topology=local_topology,protect_customer_allocation=protect_customer_allocation,experience_store=store)
                    feeder=revised['feeder'];result=revised['simulation'];checks=revised['checks']
                    feedback={k:v for k,v in revised['report'].items() if k not in ('trace','model_calls')}
                    atomic_json(folder/'feeder.json',feeder.model_dump())
                    atomic_json(folder/'equipment_catalog.json',feeder.equipment_catalog)
                    export_hierarchy(feeder,folder/'opendss')
                atomic_json(folder/'simulation.json',result);atomic_json(folder/'validation.json',checks)
                # Structural reporting must never reclassify completed electrical checks.
                diagnostic_status={}
                try:
                    from .graph_structure import graph_structure_report
                    atomic_json(folder/'structure_diagnostic.json',graph_structure_report(feeder))
                except Exception as diagnostic_exc:
                    diagnostic_status={'structure_diagnostic_error':f'{type(diagnostic_exc).__name__}: {diagnostic_exc}'}
                    try:
                        atomic_json(folder/'structure_diagnostic_error.json',diagnostic_status)
                    except OSError:
                        pass  # The error is still retained in the sample result below.
                (folder/'visualization.html').write_text(visualization(feeder,result,checks))
                samples.append(dict(sample_id=folder.name,seed=seed,**checks,**diagnostic_status,**({'feedback':feedback} if agent_feedback else {})))
            except Exception as exc:
                error=dict(sample_id=folder.name,seed=seed,accepted=False,error=f'{type(exc).__name__}: {exc}')
                from .lv_equipment import EquipmentSelectionError
                if isinstance(exc,EquipmentSelectionError):error['construction_failure']=exc.diagnostic
                atomic_json(folder/'error.json',error);samples.append(error)
        accepted=sum(s['accepted'] for s in samples)
        from .lv_equipment import resolve_installation
        lv_profile,lv_installation=resolve_installation(spec)
        report=f'\u591a\u7535\u538b\u79d1\u7814\u9988\u7ebf：{spec.voltage_kv}/{spec.lv_voltage_kv}kV；{spec.transformer_count}\u53f0\u914d\u53d8；{spec.users}\u4e2a\u5355\u76f8\u7528\u6237；{spec.n_buses}\u4e2a\u603b\u6bcd\u7ebf。\u5c1d\u8bd5{spec.count}\u4f8b，\u901a\u8fc7{accepted}\u4f8b。\n\n\u4f4e\u538b\u76ee\u5f55：{lv_profile}；\u6577\u8bbe：{lv_installation}。\u4ea7\u54c1\u548c\u963b\u6297\u7b49\u503c\u8f6c\u6362\u5206\u522b\u8bb0\u5f55，\u914d\u53d8\u53c2\u6570\u6210\u5957\u9009\u53d6\u5e76\u8bb0\u5f55\u8fc1\u79fb。\u7b49\u6548\u63a5\u5730\u6a21\u578b，\u4e0d\u542b\u4e2d\u6027\u7ebf\u4f4d\u79fb、\u65f6\u5e8f\u548c\u4fdd\u62a4\u9a8c\u8bc1。'
        from .hierarchy_topology_design import resolve_mv_topology,resolve_lv_topology
        report+='\n\n\u4e2d\u538b\u62d3\u6251：'+resolve_mv_topology(spec).family+'；\u4f4e\u538b\u62d3\u6251：'+resolve_lv_topology(spec)+'。\u73af\u7f51\u4fdd\u7559\u5e38\u5f00\u8054\u7edc\u7ebf，\u5e26\u7535\u8fde\u63a5\u4e3a\u5355\u7b49\u6548\u7535\u6e90\u5f84\u5411\u56fe；\u4e0d\u4ee3\u8868\u591a\u7535\u6e90\u6216N-1\u4fdd\u8bc1。'
        report+='\n\n\u5404\u6837\u672c structure_diagnostic.json \u5355\u72ec\u8bb0\u5f55\u56fe\u7ed3\u6784\u4e0e\u5efa\u6a21\u7b80\u5316。\u7535\u6c14\u901a\u8fc7\u4e0d\u7b49\u4e8e\u771f\u5b9e\u9988\u7ebf\u603b\u4f53\u7684\u7edf\u8ba1\u76f8\u4f3c\u6027\u5df2\u9a8c\u8bc1。'
        from .installation_planning import decision_summary
        report+='\n\n'+decision_summary(spec)
        if spec.structure_targets is not None:
            report+='\n\n\u663e\u5f0f\u7ed3\u6784\u76ee\u6807：'+json.dumps(spec.structure_targets.model_dump(exclude_none=True),ensure_ascii=False)+'。\u6df1\u5ea6\u4ece\u7535\u6e90\u6309\u4e2d\u538b\u5e26\u7535\u8fb9\u8ba1\u8df3\u6570；\u914d\u53d8\u8ddd\u79bb\u7edf\u8ba1\u975e\u6e90\u4e2d\u538b\u8282\u70b9。\u672a\u6ee1\u8db3\u76ee\u6807\u4e0d\u9a8c\u6536；\u65e0\u5408\u6cd5\u5c40\u90e8\u52a8\u4f5c\u4e0d\u7b49\u540c\u4e8e\u5168\u5c40\u4e0d\u53ef\u884c。'
        if agent_feedback:
            report+='\n\n\u8bc4\u4f30\u53cd\u9988\u5faa\u73af：Agent\u4f9d\u636e\u91cf\u6d4b\u9009\u62e9\u8bbe\u5907\u6216\u83b7\u51c6\u7684\u5c40\u90e8\u62d3\u6251\u4fee\u590d\u5de5\u5177，\u7a0b\u5e8f\u6821\u9a8c\u56fa\u5b9a\u6761\u4ef6\u5e76\u91cd\u65b0\u8ba1\u7b97；\u6bcf\u4f8b\u6700\u591a'+str(feedback_rounds)+'\u8f6e。\n'+ '\n'.join(s['sample_id']+'：'+s.get('feedback',{}).get('stop_reason',s.get('error','\u672a\u5b8c\u6210')) for s in samples)
        (root/'report.md').write_text(report)
        rows=''.join(f'<li><a href="{s["sample_id"]}/visualization.html">{s["sample_id"]}</a>：'+('\u901a\u8fc7' if s['accepted'] else '\u672a\u901a\u8fc7')+'</li>' for s in samples)
        (root/'index.html').write_text('<meta charset="utf-8"><h1>\u4e2d\u4f4e\u538b\u5206\u5c42\u79d1\u7814\u6848\u4f8b</h1><p>'+html.escape(report)+'</p><ul>'+rows+'</ul><a href="dataset.zip">\u4e0b\u8f7dOpenDSS、\u6a21\u578b\u4e0e\u9a8c\u8bc1\u7ed3\u679c</a>')
        with zipfile.ZipFile(root/'dataset.zip','w',zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(root.rglob('*')):
                if path.is_file() and path.name not in ('.lock','dataset.zip','result.json'):archive.write(path,path.relative_to(root))
        artifacts={str(p.relative_to(root)):file_digest(p) for p in root.rglob('*') if p.is_file() and p.name not in ('.lock','result.json')}
        output=dict(experiment_id=run_id,directory=str(root),attempted=spec.count,accepted=accepted,
                    failed_or_unaccepted=spec.count-accepted,samples=samples,verified_report=report,artifacts=artifacts)
        output['result_hash']=digest(output)
        atomic_json(root/'result.json',output)
        return output
