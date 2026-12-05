"""Recheck locally generated batches using their exported solver models.

This is a user-facing audit utility, independent of paper experiments. Saved
acceptance flags are never used as a substitute for a fresh electrical solve.
"""
import csv
import json
import tempfile
from pathlib import Path

from .artifacts import atomic_json, file_digest


def _read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _same_dss_export(model, actual, exporter):
    # Compare the reproducible export to the saved model before executing DSS.
    # Unmatched exports are rejected, including any additional DSS commands.
    with tempfile.TemporaryDirectory(prefix='gridgen_export_check_') as temporary:
        expected = Path(temporary)
        exporter(model, expected)
        files = [p for p in expected.rglob('*') if p.is_file()]
        return bool(files) and all(
            (actual / p.relative_to(expected)).is_file()
            and p.read_bytes() == (actual / p.relative_to(expected)).read_bytes()
            for p in files
        )


def _transmission_sample(folder, payload):
    import numpy as np
    from .matpower import parse_matpower
    from .transmission import TransmissionSpec, validate_case
    from .requirement_contract import model_observations

    spec = TransmissionSpec.model_validate(payload)
    original = _read(folder / 'case.json')
    metadata = _read(folder / 'metadata.json')
    parsed = parse_matpower(folder / 'case_generated.m')
    exported = dict(version='2', baseMVA=parsed['base_mva'],
                    **{key: parsed[key] for key in ('bus', 'gen', 'branch')})
    export_match = original['baseMVA'] == exported['baseMVA']
    for key in ('bus', 'gen', 'branch'):
        a, b = np.asarray(original.get(key, [])), np.asarray(exported.get(key, []))
        export_match = export_match and a.shape == b.shape and np.allclose(a, b, rtol=1e-10, atol=1e-10)
        exported[key] = b
    # Operate on parsed numeric tables, never execute arbitrary MATLAB/Python.
    checked, _ = validate_case(exported, spec, metadata)
    observed = model_observations('transmission', exported, metadata, checked)
    return dict(solver_converged=checked['converged'], model_checks_passed=checked['accepted'],
                export_matches_model=bool(export_match), checks=checked['checks'],
                metrics=checked['metrics'], observed=observed,
                export_sha256=file_digest(folder / 'case_generated.m'))


def _distribution_sample(folder, payload, hierarchical):
    from .simulation import simulate, export_dss
    from .requirement_contract import model_observations

    if hierarchical:
        from .hierarchy import HierarchicalSpec, HierarchicalFeeder, export_hierarchy, evaluate_hierarchy
        spec = HierarchicalSpec.model_validate(payload)
        model = HierarchicalFeeder.model_validate(_read(folder / 'feeder.json'))
        exporter = export_hierarchy
    else:
        from .schemas import ExperimentSpec, Feeder
        spec = ExperimentSpec.model_validate(payload)
        model = Feeder.model_validate(_read(folder / 'feeder.json'))
        exporter = export_dss
    matches = _same_dss_export(model, folder / 'opendss', exporter)
    if not matches:
        return dict(solver_converged=False, model_checks_passed=False,
                    export_matches_model=False, error='Saved OpenDSS export differs from the model; solve skipped.',
                    checks={}, metrics={}, observed={})
    master = folder / 'opendss' / 'Master.dss'
    simulation = simulate(master)
    if hierarchical:
        checked = evaluate_hierarchy(model, spec, simulation)
        passed = checked['accepted']
        checks = checked['checks']
        observed = model_observations('distribution', model, validation=checked)
    else:
        from .evaluation import evaluate, verdict
        from .research_case import single_voltage_design_observations
        rows = evaluate(model, spec, simulation)
        # Stress cases may intentionally violate limits; this utility reports
        # those violations rather than counting stress acceptance as feasibility.
        passed = verdict(rows, spec.mode)['operational_pass']
        checks = {r['rule_id']: r['status'] for r in rows}
        observed = model_observations('single_voltage', model, validation=simulation)
        observed.update(single_voltage_design_observations(model, spec))
    metrics = {k: simulation.get(k) for k in ('min_voltage_pu', 'max_voltage_pu', 'loss_kw', 'max_vuf_percent')}
    return dict(solver_converged=bool(simulation.get('converged')), model_checks_passed=bool(passed),
                export_matches_model=matches, checks=checks, metrics=metrics, observed=observed,
                export_sha256=file_digest(master))


def audit_batch(directory, requirements=None):
    """Audit every planned sample; missing samples remain failures in the denominator.

    Optional requirements use observable field names, expected values, operators
    (eq/ge/le/contains/excludes), and tolerances. Unknown fields fail explicitly.
    The caller supplies these checks; they are not inferred from model outputs.
    """
    from .requirement_contract import compare

    directory = Path(directory).resolve()
    manifest = _read(directory / 'manifest.json')
    spec = manifest['spec']
    count = spec.get('count', 1)
    if type(count) is not int or count < 1:
        raise ValueError('Manifest count must be a positive integer')
    family = 'transmission' if 'total_mw' in spec else 'hierarchical' if 'transformer_count' in spec else 'single_voltage'
    rows = []
    for index in range(count):
        folder = directory / f'sample_{index:05d}'
        row = dict(run_directory=str(directory), sample_id=folder.name, family=family,
                   solver_converged=False, model_checks_passed=False, export_matches_model=False,
                   requirements_satisfied=None, accepted=False)
        try:
            result = (_transmission_sample(folder, spec) if family == 'transmission'
                      else _distribution_sample(folder, spec, family == 'hierarchical'))
            row.update(result)
            if requirements:
                row['requirement_checks'] = [dict(
                    **r, actual=result['observed'].get(r['field']),
                    passed=compare(result['observed'].get(r['field']), r['expected'],
                                   r.get('operator', 'eq'), r.get('tolerance', 1e-6)))
                    for r in requirements]
                row['requirements_satisfied'] = all(r['passed'] for r in row['requirement_checks'])
            row['accepted'] = bool(row['solver_converged'] and row['model_checks_passed']
                                   and row['export_matches_model'] and row['requirements_satisfied'] is not False)
        except Exception as exc:
            row['error'] = f'{type(exc).__name__}: {exc}'
        rows.append(row)
    return dict(run_directory=str(directory), family=family, manifest_sha256=file_digest(directory / 'manifest.json'),
                planned=count, accepted=sum(r['accepted'] for r in rows), samples=rows,
                scope='Fresh exported-model checks for GridGen batches. Additional requirements are optional, explicit inputs; no unstated research-purpose claim is scored.')


def write_audit(reports, directory):
    """Write detailed JSON and one row per planned model in CSV."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    rows = [row for report in reports for row in report['samples']]
    payload = dict(planned=len(rows), accepted=sum(row['accepted'] for row in rows), batches=reports)
    atomic_json(directory / 'audit.json', payload)
    columns = ['run_directory', 'sample_id', 'family', 'solver_converged', 'model_checks_passed',
               'export_matches_model', 'requirements_satisfied', 'accepted', 'error']
    with (directory / 'audit.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    return payload
