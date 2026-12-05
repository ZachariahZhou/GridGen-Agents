"""Audit new temporary exports, including missing and corrupted deliveries."""
import json
from pathlib import Path

import pytest

from feeder_agents.model_audit import audit_batch, write_audit


@pytest.mark.parametrize('family', ['single_voltage', 'hierarchical', 'transmission'])
def test_reload_and_audit_all_supported_families(tmp_path, family):
    if family == 'single_voltage':
        from feeder_agents.schemas import ExperimentSpec
        from feeder_agents.workflow import run_experiment
        run_experiment(ExperimentSpec(n_buses=9, total_kw_min=120, total_kw_max=120, max_repairs=0), tmp_path, 'audit')
        directory = tmp_path / 'experiments/audit'
    elif family == 'hierarchical':
        from feeder_agents.hierarchy_workflow import run_hierarchy
        run_hierarchy(dict(transformer_count=2, users=12, total_kw=48), tmp_path, 'audit')
        directory = tmp_path / 'hierarchical_experiments/audit'
    else:
        from feeder_agents.transmission import run_transmission
        run_transmission(dict(n_buses=9, total_mw=180), tmp_path, 'audit')
        directory = tmp_path / 'transmission_experiments/audit'
    report = audit_batch(directory)
    assert report['accepted'] == report['planned'] == 1, report
    assert report['samples'][0]['requirements_satisfied'] is None
    # Unknown requested properties must not become implicit passes.
    failed = audit_batch(directory, [dict(field='unobserved_property', expected=True)])
    assert failed['accepted'] == 0
    assert failed['samples'][0]['requirements_satisfied'] is False
    write_audit([report], tmp_path / 'audit_output')
    assert json.loads((tmp_path / 'audit_output/audit.json').read_text())['accepted'] == 1
    assert len((tmp_path / 'audit_output/audit.csv').read_text().splitlines()) == 2


def test_missing_planned_samples_count_as_failures(tmp_path):
    (tmp_path / 'manifest.json').write_text(json.dumps(dict(spec=dict(count=2, n_buses=9))))
    report = audit_batch(tmp_path)
    assert report['planned'] == 2 and report['accepted'] == 0
    assert len(report['samples']) == 2


def test_modified_export_cannot_reuse_saved_acceptance(tmp_path):
    from feeder_agents.schemas import ExperimentSpec
    from feeder_agents.workflow import run_experiment
    run_experiment(ExperimentSpec(n_buses=9, total_kw_min=120, total_kw_max=120, max_repairs=0), tmp_path, 'corrupt')
    directory = tmp_path / 'experiments/corrupt'
    master = directory / 'sample_00000/opendss/Master.dss'
    with master.open('a') as handle:
        handle.write('\nSet LoadMult=0.01\nSolve\n')
    report = audit_batch(directory)
    assert report['accepted'] == 0
    assert report['samples'][0]['export_matches_model'] is False
