"""Check the compact twelve-purpose evidence without provider or solver calls."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs/results/intent_v4'


def read(path):
    return json.loads(path.read_text())


def rows(name):
    with (DATA / name).open(newline='') as stream:
        return list(csv.DictReader(stream))


def verify():
    from feeder_agents.research_catalog import CATALOG
    from summarize_core_intent_matrix import model_data

    assert len(CATALOG) == 12
    expected = dict(requests=39, passed=39, exported_cases=59,
                    accepted_cases=59, core_requests=36, combined_requests=3)
    assert read(DATA / 'summary.json')['totals'] == expected
    requests, measurements = rows('requests.csv'), rows('measurements.csv')
    assert len(requests) == 39 and len(measurements) == 59
    assert len({row['id'] for row in requests}) == 39
    for row in requests:
        assert row['passed'] == 'True'
        samples = [sample for sample in measurements if sample['id'] == row['id']]
        assert len(samples) == int(row['actual_cases'])
        assert all(int(sample['nodes']) == int(row['n_buses']) for sample in samples)
        folder = DATA / 'requests' / row['id']
        assert read(folder / 'input.json')['id'] == row['id']
        evaluation = read(folder / 'evaluation.json')
        assert evaluation['passed'] and all(evaluation['checks'].values())
    for family in CATALOG:
        assert sum(row['family'] == family for row in requests) == 3
    models = read(DATA / 'models/index.json')
    assert len(models) == 12
    for entry in models:
        path = DATA / entry['model']
        assert path.resolve().is_relative_to(DATA.resolve())
        features, *_ = model_data(path)
        assert features['connected'] and features['nodes'] == entry['n_buses']
        native = (path.parent / 'case_generated.m' if entry['domain'] == 'transmission'
                  else path.parent / 'opendss/Master.dss')
        assert native.is_file()
    manifest = read(DATA / 'manifest.json')
    for name, digest in manifest['files'].items():
        path = DATA / name
        assert path.resolve().is_relative_to(DATA.resolve())
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
    return dict(**expected, representative_native_models=len(models),
                integrity_files=len(manifest['files']),
                scope='Recorded final evidence and model contents; no fresh AC or language calls')


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
