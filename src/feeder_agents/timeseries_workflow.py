"""Immutable daily scenario bundles for an existing distribution feeder."""
import csv
import json
from pathlib import Path
import shutil
import zipfile

from .artifacts import atomic_json, file_digest
from .timeseries_schema import DailyScenarioPlan
from .timeseries_profiles import build_profiles, load_model
from .timeseries_export import export_daily, write_profiles_csv
from .timeseries_evaluation import evaluate_daily


def run_daily_scenario(model_path,plan,output_directory,*,context=None):
    plan=DailyScenarioPlan.model_validate(plan)
    model_path=Path(model_path).resolve();directory=Path(output_directory).resolve()
    feeder=load_model(model_path)
    profiles=build_profiles(feeder,plan)
    directory.mkdir(parents=True,exist_ok=False)
    source_hash=file_digest(model_path)
    shutil.copyfile(model_path,directory/'feeder.json')
    atomic_json(directory/'plan.json',plan.model_dump(mode='json'))
    if context is not None:atomic_json(directory/'request.json',context)
    atomic_json(directory/'profiles.json',profiles)
    if plan.profile_source=='simbench':
        shutil.copyfile(Path(__file__).parent/'data/daily_simbench_profiles.json',directory/'source_profile_library.json')
    write_profiles_csv(profiles,directory/'profiles.csv')
    master=export_daily(feeder,profiles,directory/'opendss')
    atomic_json(directory/'progress.json',dict(status='starting',attempted_steps=0,completed_steps=0))
    (directory/'measurements.jsonl').touch()
    from .dss_worker import solve_daily
    from .solver_accounting import SolverMeter, solver_phase
    error=None
    with SolverMeter() as meter,solver_phase('daily_validation'):
        try:
            solve_daily(master,directory/'profiles.json',directory)
        except Exception as exc:
            error=dict(type=type(exc).__name__,message=str(exc))
    measurements=[]
    if (directory/'measurements.jsonl').exists():
        for line in (directory/'measurements.jsonl').read_text().splitlines():
            try:measurements.append(json.loads(line))
            except ValueError:break  # A killed writer can leave one partial final line.
    result=evaluate_daily(profiles,measurements,plan)
    if error:result.update(status='interrupted',accepted=False,execution_error=error)
    result.update(directory=str(directory),source_model_sha256=source_hash,
        source_preserved=file_digest(model_path)==source_hash,solver_accounting=meter.snapshot())
    if not result['source_preserved']:result.update(accepted=False,status='source_changed')
    rows=result.pop('rows')
    with (directory/'metrics.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    from .timeseries_plots import plot_daily
    try:
        plot_daily(profiles,rows,plan,directory)
        result['plots']='daily_overview.png and daily_overview.pdf'
    except ImportError:
        result['plots']='Unavailable: install the plots extra (matplotlib) to render figures; all numerical data are retained.'
    atomic_json(directory/'summary.json',result)
    (directory/'README.md').write_text('# Daily feeder scenario\n\n'
        'The original feeder is preserved in feeder.json. See plan.json for all scaling and acceptance assumptions, '
        'profiles.json for provenance, and metrics.csv for all 96 intervals. '
        'measurements.jsonl contains native per-element AC readback.\n\n'
        'Compile opendss/RunDaily.dss to reproduce fixed-control daily power flows. '
        'OpenDSS daily clock 00:15 represents the first interval [00:00,00:15); '
        'the canonical CSV uses interval starts. No transient simulation or automatic voltage control is included.\n\n'
        'Limits are evaluated without modifying the network or shrinking the requested profiles. '
        'A stress-test acceptance means a numerically delivered scenario, not absence of operating violations.\n')
    if plan.profile_source=='simbench':
        with (directory/'README.md').open('a') as stream:
            stream.write('\nSimBench-derived profile data and the extracted source library retain ODbL-1.0 / DbCL-1.0 licensing. '
                'Attribution and license links are in profiles.json and source_profile_library.json. '
                'This dataset license does not replace the separate code or base-model licenses.\n')
    files={str(p.relative_to(directory)):file_digest(p) for p in sorted(directory.rglob('*')) if p.is_file()}
    atomic_json(directory/'manifest.json',dict(schema_version=1,artifact_kind='daily_scenario',files=files))
    with zipfile.ZipFile(directory/'daily_scenario.zip','w',compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in [*files,'manifest.json']:bundle.write(directory/name,name)
    return read_daily_result(directory)


def read_daily_result(directory):
    directory=Path(directory).resolve()
    manifest=json.loads((directory/'manifest.json').read_text())
    required={'feeder.json','plan.json','profiles.json','profiles.csv','summary.json','metrics.csv',
        'measurements.jsonl','progress.json','opendss/DailyMaster.dss','opendss/LoadShapes.dss','opendss/RunDaily.dss'}
    if not required.issubset(manifest['files']):raise ValueError('Daily artifact integrity manifest is incomplete')
    for relative,expected in manifest['files'].items():
        file=(directory/relative).resolve()
        if not file.is_relative_to(directory) or not file.is_file() or file_digest(file)!=expected:
            raise ValueError(f'Daily artifact integrity check failed: {relative}')
    summary=json.loads((directory/'summary.json').read_text())
    plan=DailyScenarioPlan.model_validate_json((directory/'plan.json').read_text())
    profiles=json.loads((directory/'profiles.json').read_text())
    library=directory/'source_profile_library.json' if plan.profile_source=='simbench' else None
    if library and 'source_profile_library.json' not in manifest['files']:
        raise ValueError('Daily artifact integrity: missing source-library evidence')
    compiled=build_profiles(load_model(directory/'feeder.json'),plan,source_library=library)
    if compiled!=profiles:
        raise ValueError('Daily acceptance: stored profiles do not match the saved model, plan and source library')
    measurements=[]
    if (directory/'measurements.jsonl').is_file():
        for line in (directory/'measurements.jsonl').read_text().splitlines():
            try:measurements.append(json.loads(line))
            except ValueError:break
    checked=evaluate_daily(profiles,measurements,plan)
    for key in ('delivery_pass','operational_pass','completed_steps','converged_steps','profile_matched_steps',
            'operating_pass_steps','failed_intervals','violated_intervals','measured_energy'):
        if summary.get(key)!=checked[key]:raise ValueError('Saved daily acceptance differs from measured evidence: '+key)
    accepted=checked['accepted'] and summary.get('source_preserved',False) and not summary.get('execution_error')
    if summary['accepted']!=accepted:raise ValueError('Saved daily acceptance differs from measured evidence')
    if file_digest(directory/'feeder.json')!=summary['source_model_sha256']:
        raise ValueError('Daily artifact integrity: original feeder hash differs')
    archive=directory/'daily_scenario.zip'
    try:
        if not archive.resolve().is_relative_to(directory):raise ValueError('Daily archive escaped its artifact directory')
        import hashlib
        with zipfile.ZipFile(archive) as bundle:
            expected=set(manifest['files'])|{'manifest.json'}
            if len(bundle.namelist())!=len(expected) or set(bundle.namelist())!=expected:
                raise ValueError('Daily archive integrity: member list differs')
            for name in expected:
                if bundle.getinfo(name).file_size!=(directory/name).stat().st_size:
                    raise ValueError('Daily archive integrity: member size differs: '+name)
                if hashlib.sha256(bundle.read(name)).hexdigest()!=file_digest(directory/name):
                    raise ValueError('Daily archive integrity: member differs: '+name)
    except (OSError,zipfile.BadZipFile,KeyError) as exc:
        raise ValueError('Daily archive integrity check failed') from exc
    return dict(summary,directory=str(directory))
