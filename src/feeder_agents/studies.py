"""Paired factorial experiments on explicitly frozen physical networks."""
import csv
import fcntl
import html
import itertools
import json
import re
import statistics
import zipfile
from pathlib import Path

from .artifacts import atomic_json, digest, file_digest
from .generation import generate_feeder
from .schemas import ExperimentSpec, Feeder, StudyPlan
from .workflow import run_experiment, _runtime_fingerprint
from .rules import data, load_rules
from .research_metrics import research_measurements


def build_study_plan(research_question, base_parameters, pv_ratios, load_scales):
    parameters=dict(base_parameters)
    parameters.setdefault('repair_policy',{'strategy':'none'})
    parameters.setdefault('max_repairs',0)
    return StudyPlan(research_question=research_question,base_spec=ExperimentSpec.model_validate(parameters),
                     pv_ratios=pv_ratios,load_scales=load_scales)


def network_fingerprint(feeder):
    return digest({'buses':[b.model_dump() for b in feeder.buses], 'lines':[e.model_dump() for e in feeder.lines],
        'tie_lines':[e.model_dump() for e in feeder.tie_lines],
        'voltage_kv':feeder.voltage_kv,'frequency_hz':feeder.frequency_hz,'source_bus':feeder.source_bus,
        'phase_mode':feeder.phase_mode,'connections':[(l.id,l.bus,l.contract_kva,l.phases,l.category) for l in feeder.loads]})


def make_variant(base, pv_ratio, load_scale):
    variant=base.model_copy(deep=True)
    variant.total_kw=base.total_kw*load_scale
    for load,original in zip(variant.loads,base.loads):
        load.kw=original.kw*load_scale
        load.kvar=original.kvar*load_scale
        weights=base.design_evidence.get('inverse_pv_allocation',{}).get('weights')
        load.pv_kw=(base.total_kw*weights[load.id] if weights else original.kw)*pv_ratio
        for phase,original_phase in zip(load.phase_powers,original.phase_powers):
            phase.kw=original_phase.kw*load_scale;phase.kvar=original_phase.kvar*load_scale
        if load.phase_powers:
            from .phase_operations import set_phase_pv
            weights=base.design_evidence['phase_design']['pv_phase_weights']
            set_phase_pv(load,weights)
    variant.assumptions += [f'Paired case: load multiplier={load_scale}; PV capacity/unscaled baseline kW={pv_ratio}.',
                            'Topology, conductors, positions, load allocation and contract capacities frozen; no repair.']
    return variant


def run_study(plan, workspace, study_id, workers=1):
    plan=StudyPlan.model_validate(plan.model_dump())
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',study_id):
        raise ValueError('Invalid study_id')
    root=Path(workspace).resolve()/'studies'/study_id
    root.mkdir(parents=True,exist_ok=True)
    with (root/'.lock').open('w') as lock:
        try:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('Study is already running') from exc
        manifest={'plan':plan.model_dump(),'runtime':_runtime_fingerprint(),
                  'rules':load_rules(),'conductors':data('conductors.json')}
        manifest['configuration_hash']=digest(manifest)
        path=root/'manifest.json'
        if path.exists() and json.loads(path.read_text())!=manifest:
            raise ValueError('Study configuration/software changed; use a new study_id')
        atomic_json(path,manifest)
        atomic_json(root/'plan.json',plan.model_dump())
        atomic_json(root/'progress.json',{'status':'running','completed_combinations':0,
                    'total_combinations':len(plan.pv_ratios)*len(plan.load_scales)})
        try:
            return _execute_study(plan,root,workers,manifest['configuration_hash'])
        except Exception as exc:
            progress=json.loads((root/'progress.json').read_text())
            atomic_json(root/'progress.json',{**progress,'status':'failed','error_type':type(exc).__name__})
            raise


def _execute_study(plan,root,workers,configuration_hash):
    baseline=run_experiment(plan.base_spec,root,'base',workers)
    base_models=[]
    baseline_metrics=[]
    for sample in baseline['samples']:
        folder=root/'experiments/base'/sample['sample_id']
        if not sample.get('model_hash'):
            raise ValueError(f"Baseline {sample['sample_id']} has no model; cannot form paired cases")
        feeder=Feeder.model_validate_json((folder/'feeder.json').read_text())
        base_models.append(feeder)
        baseline_metrics.append(json.loads((folder/'simulation.json').read_text()))
    rows=[]; combinations=[]
    for index,(pv,scale) in enumerate(itertools.product(plan.pv_ratios,plan.load_scales)):
        spec=plan.base_spec.model_dump()
        spec.update(total_kw_min=plan.base_spec.total_kw_min*scale,
                    total_kw_max=plan.base_spec.total_kw_max*scale,pv_ratio=pv/scale)
        variants=[make_variant(base,pv,scale) for base in base_models]
        experiment_id=f'variant_{index:03d}'
        outcome=run_experiment(ExperimentSpec.model_validate(spec),root,experiment_id,workers,initial_feeders=variants)
        group_rows=[]
        for pair, sample in enumerate(outcome['samples']):
            folder=root/'experiments'/experiment_id/sample['sample_id']
            base=base_models[pair]
            metric={}; consistent=False
            if sample.get('model_hash'):
                final=Feeder.model_validate_json((folder/'feeder.json').read_text())
                metric=json.loads((folder/'simulation.json').read_text())
                metric=research_measurements(metric)
                consistent=network_fingerprint(final)==network_fingerprint(base) and final.loads==variants[pair].loads
                if not consistent:
                    raise ValueError('Paired invariant violation: network or requested loads changed')
            base_sim=baseline_metrics[pair]
            delta=(metric['min_voltage_pu']-base_sim['min_voltage_pu']
                   if metric.get('min_voltage_pu') is not None and base_sim.get('min_voltage_pu') is not None else None)
            row={'base_case_id':f"base/{baseline['samples'][pair]['sample_id']}",
                 'baseline_model_hash':digest(base.model_dump()),'network_hash':network_fingerprint(base),
                 'experiment_id':experiment_id,'sample_id':sample['sample_id'], 'seed':base.seed,
                 'pv_capacity_ratio':pv,'load_scale':scale,'effective_pv_ratio':pv/scale,
                 'paired_verified':consistent,'valid':sample['valid'],'accepted':sample['accepted'],
                 'operational_pass':sample['operational_pass'],'solver_converged':sample['solver_converged'],
                 'min_voltage_pu':metric.get('min_voltage_pu'),'max_voltage_pu':metric.get('max_voltage_pu'),
                 'delta_min_voltage_from_base':delta,'loss_kw':metric.get('loss_kw'),
                 'max_vuf_percent':metric.get('max_vuf_percent'),
                 'max_loading_ratio':metric.get('max_loading_ratio'),
                 'load_kw':metric.get('load_kw'),'generation_kw':metric.get('generation_kw'),
                 'source_kw':metric.get('source_kw'),'error':sample.get('error'),
                 'relative_path':f'experiments/{experiment_id}/{sample["sample_id"]}'}
            rows.append(row);group_rows.append(row)
        voltages=[r['min_voltage_pu'] for r in group_rows if r['valid'] and r['min_voltage_pu'] is not None]
        combinations.append({'experiment_id':experiment_id,'pv_capacity_ratio':pv,'load_scale':scale,
            'attempted':len(group_rows),'valid':sum(r['valid'] for r in group_rows),
            'operational_pass':sum(r['operational_pass'] for r in group_rows),
            'mean_min_voltage_pu':statistics.mean(voltages) if voltages else None})
        atomic_json(root/'progress.json',{'status':'running','completed_combinations':index+1,
                    'total_combinations':len(plan.pv_ratios)*len(plan.load_scales)})
    report=(f"\u53d7\u63a7\u7814\u7a76 `{root.name}`：{len(base_models)}\u6761\u57fa\u51c6\u7f51\u7edc，{len(combinations)}\u4e2a\u53c2\u6570\u7ec4\u5408，{len(rows)}\u4e2a\u53d8\u4f53。\n\n"
            f"\u914d\u5bf9\u4e00\u81f4\u6027\u901a\u8fc7 {sum(r['paired_verified'] for r in rows)}/{len(rows)}；\u8fd0\u884c\u68c0\u67e5\u901a\u8fc7 {sum(r['operational_pass'] for r in rows)}/{len(rows)}。\n\n"
            '\u8282\u70b9、\u7ebf\u8def、\u8bbe\u5907\u4e0e\u5408\u540c\u5bb9\u91cf\u56fa\u5b9a；\u4fee\u590d\u7981\u7528。PV\u8f74\u4ee5\u672a\u7f29\u653e\u57fa\u51c6\u5cf0\u503c\u8d1f\u8377\u4e3a\u5206\u6bcd，\u6539\u53d8\u8d1f\u8377\u4e0d\u6539\u53d8PV\u7edd\u5bf9\u5bb9\u91cf。'
            '\u7535\u538b\u5dee\u4ee5\u5404\u81ea\u57fa\u51c6\u6848\u4f8b\u4e3a\u53c2\u8003，\u4e0d\u4ee3\u8868\u7edf\u8ba1\u663e\u8457\u6027；\u538b\u529b\u6a21\u5f0f\u63a5\u53d7\u4e0d\u7b49\u4e8e\u8fd0\u884c\u5408\u683c。\n\n'
            f'\u76ee\u5f55：`{root}`；`comparison.csv`\u4e3a\u9010\u6848\u4f8b\u6307\u6807，`index.html`\u4e3a\u5bf9\u6bd4\u5165\u53e3，`dataset.zip`\u5305\u542b\u6a21\u578b\u548c\u8bc1\u636e。')
    result={'study_id':root.name,'configuration_hash':configuration_hash,'directory':str(root),
            'base_cases':len(base_models),'variant_count':len(rows),'combinations':combinations,
            'samples':rows,'verified_report':report}
    atomic_json(root/'summary.json',result)
    with (root/'comparison.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (root/'report.md').write_text(report,encoding='utf-8')
    _render_index(root,result)
    with zipfile.ZipFile(root/'dataset.zip.tmp','w',zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(root.rglob('*')):
            if file.is_file() and file.name not in {'.lock','dataset.zip','dataset.zip.tmp','progress.json'}:
                archive.write(file,file.relative_to(root))
    (root/'dataset.zip.tmp').replace(root/'dataset.zip')
    atomic_json(root/'progress.json',{'status':'completed','completed_combinations':len(combinations),
                'total_combinations':len(combinations)})
    return result


def read_verified_study(root):
    """Rebuild paired evidence from hash-checked models, never summary text."""
    from .workflow import read_verified_experiment
    root=Path(root).resolve()
    manifest=json.loads((root/'manifest.json').read_text())
    checksum=manifest.pop('configuration_hash')
    if digest(manifest)!=checksum:
        raise ValueError('Study manifest hash mismatch')
    plan=StudyPlan.model_validate(manifest['plan'])
    if json.loads((root/'plan.json').read_text())!=plan.model_dump():
        raise ValueError('Study plan does not match manifest')
    baseline=read_verified_experiment(root/'experiments/base')
    if baseline['specification']!=plan.base_spec.model_dump():
        raise ValueError('Study baseline specification mismatch')
    bases={s['sample_id']:Feeder.model_validate_json((root/'experiments/base'/s['sample_id']/'feeder.json').read_text())
           for s in baseline['samples']}
    rows=[]
    for index,(pv,scale) in enumerate(itertools.product(plan.pv_ratios,plan.load_scales)):
        name=f'variant_{index:03d}'
        folder=root/'experiments'/name
        verified=read_verified_experiment(folder)
        expected=plan.base_spec.model_dump()
        expected.update(total_kw_min=plan.base_spec.total_kw_min*scale,
                        total_kw_max=plan.base_spec.total_kw_max*scale,pv_ratio=pv/scale)
        if verified['specification']!=ExperimentSpec.model_validate(expected).model_dump():
            raise ValueError('Study variant specification mismatch')
        for sample in verified['samples']:
            sid=sample['sample_id'];base=bases[sid]
            consistent=False;metric={}
            if sample.get('model_hash'):
                final=Feeder.model_validate_json((folder/sid/'feeder.json').read_text())
                expected_model=make_variant(base,pv,scale)
                consistent=(network_fingerprint(final)==network_fingerprint(base)
                    and final.loads==expected_model.loads and final.total_kw==expected_model.total_kw)
                if not consistent:
                    raise ValueError('Paired invariant violation in saved model')
                metric=research_measurements(json.loads((folder/sid/'simulation.json').read_text()))
            rows.append(dict(sample_id=sid,base_case_id=f'base/{sid}',experiment_id=name,
                pv_capacity_ratio=pv,load_scale=scale,effective_pv_ratio=pv/scale,
                paired_verified=consistent,accepted=bool(sample['accepted'] and consistent),
                operational_pass=sample['operational_pass'],
                **{key:metric.get(key) for key in ('min_voltage_pu','max_voltage_pu','loss_kw','max_vuf_percent','max_loading_ratio','source_kw')}))
    accepted=sum(r['accepted'] for r in rows)
    paired=sum(r['paired_verified'] for r in rows)
    return dict(study_id=root.name,directory=str(root),configuration_hash=checksum,
        attempted=len(rows),accepted=accepted,failed_or_unaccepted=len(rows)-accepted,
        paired_verified=paired,base_cases=len(bases),variant_count=len(rows),samples=rows,
        verified_report=f'Paired study: {accepted}/{len(rows)} accepted cases; {paired}/{len(rows)} verified factor transformations. '
            'Topology, geometry, equipment and phase connections are frozen. PV ratios use original unscaled baseline demand. '
            'Acceptance follows the declared operating mode; measurements do not establish controller performance.')


def _render_index(root,result):
    rows=[]
    for sample in result['samples']:
        rows.append(f'<tr data-pair="{html.escape(sample["base_case_id"])}"><td>{html.escape(sample["base_case_id"])}</td>'
            f'<td>{sample["pv_capacity_ratio"]}</td><td>{sample["load_scale"]}</td>'
            f'<td>{sample["min_voltage_pu"]}</td><td>{sample["loss_kw"]}</td><td>{sample["operational_pass"]}</td>'
            f'<td>{sample["paired_verified"]}</td><td><a href="{sample["relative_path"]}/visualization.html">\u67e5\u770b\u7f51\u7edc</a></td></tr>')
    options=''.join(f'<option>{html.escape(name)}</option>' for name in sorted({r['base_case_id'] for r in result['samples']}))
    (root/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>\u53d7\u63a7\u9988\u7ebf\u7814\u7a76</title>'
        '<style>body{font:15px system-ui;max-width:1200px;margin:35px auto}td,th{padding:10px;border-bottom:1px solid #ddd}select{padding:8px}</style>'
        f'<h1>\u53d7\u63a7\u53c2\u6570\u7814\u7a76 · {html.escape(root.name)}</h1><p>{result["base_cases"]}\u6761\u57fa\u51c6\u7f51\u7edc，{result["variant_count"]}\u4e2a\u53d8\u4f53；\u4fee\u590d\u7981\u7528。</p>'
        '<p>PV\u5bb9\u91cf\u6bd4\u4f8b\u4ee5\u672a\u7f29\u653e\u7684\u57fa\u51c6\u8d1f\u8377\u4e3a\u5206\u6bcd。\u8fd0\u884c\u8d8a\u9650\u4fdd\u7559，\u4e0d\u7b49\u4e8e\u6a21\u578b\u65e0\u6548；\u914d\u5bf9\u68c0\u67e5\u786e\u8ba4\u7f51\u7edc\u548c\u8d1f\u8377\u53d8\u6362\u4fdd\u6301\u4e00\u81f4。</p>'
        '<p><a href="comparison.csv">\u4e0b\u8f7dCSV</a> · <a href="dataset.zip">\u4e0b\u8f7d\u5168\u90e8\u6a21\u578b</a> · <a href="report.md">\u7814\u7a76\u8bf4\u660e</a></p>'
        f'<label>\u7b5b\u9009\u540c\u4e00\u57fa\u7840\u7f51\u7edc：<select id="pair"><option value="">\u5168\u90e8</option>{options}</select></label>'
        '<table><thead><tr><th>\u57fa\u51c6\u6848\u4f8b</th><th>PV\u5bb9\u91cf\u6bd4\u4f8b</th><th>\u8d1f\u8377\u500d\u6570</th><th>\u6700\u4f4e\u7535\u538bpu</th><th>\u635f\u8017kW</th><th>\u8fd0\u884c\u5408\u683c</th><th>\u914d\u5bf9\u4e00\u81f4</th><th>\u6a21\u578b</th></tr></thead><tbody>'
        +''.join(rows)+'</tbody></table><script>document.querySelector("#pair").onchange=e=>document.querySelectorAll("tbody tr").forEach(r=>r.hidden=!!e.target.value&&r.dataset.pair!==e.target.value);</script>',encoding='utf-8')
