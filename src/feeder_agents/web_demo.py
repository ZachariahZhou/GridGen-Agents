"""Small public-demo workflows using the same engineering implementation."""
import io
import json
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

MAX_BUSES = 300
MAX_SESSION_RUNS = 10


def session_workspace(state):
    """Create a server-owned directory; never derive its path from visitor input."""
    if '_gridgen_workspace' not in state:
        state['_gridgen_workspace'] = tempfile.mkdtemp(prefix='gridgen-web-')
        state['_gridgen_runs'] = 0
    return Path(state['_gridgen_workspace'])


def claim_run(state):
    if state.get('_gridgen_runs', 0) >= MAX_SESSION_RUNS:
        raise ValueError('This session has reached its demo run limit. Download your results before starting a new session.')
    state['_gridgen_runs'] = state.get('_gridgen_runs', 0) + 1
    return 'web_' + uuid4().hex[:16]


def check_demo_plan(brief):
    """Reject unsupported/large plans instead of silently changing the request."""
    family = brief.get('plan_type')
    if family not in ('feeder', 'hierarchical', 'transmission'):
        raise ValueError('The hosted demo supports ordinary distribution, MV/LV and transmission generation. Use the full package for response searches, time series or batch studies.')
    spec = brief['plan']['spec']
    if spec.get('count', 1) != 1:
        raise ValueError('The hosted demo generates one model per request. Use the full package for batches.')
    nodes = spec.get('n_buses')
    if nodes is None:
        raise ValueError('Please specify an exact bus count for natural-language requests in the hosted demo.')
    if isinstance(nodes, bool) or not isinstance(nodes, int) or not 3 <= nodes <= MAX_BUSES:
        raise ValueError(f'The hosted demo supports 3 to {MAX_BUSES} buses per model.')
    if spec.get('repair_policy', {}).get('strategy') == 'agent':
        raise ValueError('Per-sample LLM repair selection is not enabled in the hosted demo. Use the standard engineering repair policy or the full package.')


def generate_example(workspace, run_id, family, seed=42):
    if family == 'Rural distribution':
        from .schemas import ExperimentSpec
        from .workflow import run_experiment
        spec = ExperimentSpec(n_buses=25, count=1, seed=seed, total_kw_min=400, total_kw_max=400,
                              pv_ratio=0.3, max_repairs=0, repair_policy={'strategy': 'none'},
                              scenario={'kind': 'rural', 'layout': 'structured_radial',
                                        'topology': {'family': 'comb', 'branch_count': 4, 'trunk_fraction': 0.5},
                                        'load_shape': 'downstream_heavy', 'load_concentration': 2})
        output = run_experiment(spec, workspace, run_id)
    elif family == 'Urban MV/LV distribution':
        from .hierarchy_workflow import run_hierarchy
        output = run_hierarchy(dict(scene='urban', transformer_count=3, lv_branches=2, users=24,
                                    total_kw=96, pv_ratio=0.3, count=1, seed=seed), workspace, run_id)
    elif family == 'Transmission':
        from .transmission import run_transmission
        output = run_transmission(dict(n_buses=37, n_generators=6, voltage_kv=110, total_mw=300,
                                      power_factor=0.97, topology='meshed', extra_edges=12,
                                      mesh_style='local', radius_km=40, shunt_compensation=0.7,
                                      count=1, seed=seed), workspace, run_id)
    else:
        raise ValueError('Unknown example family')
    return finish_run(output, workspace)


def generate_from_language(request, workspace, run_id, model=None):
    from .agent import configured_model
    from .design import design_from_request
    from .delivery import execute_delivery
    from .requirements import RequirementLedger
    from .requirement_contract import audit_delivery

    if not request.strip() or len(request) > 4000:
        raise ValueError('Enter a request of 1 to 4000 characters.')
    model = configured_model(timeout=60, max_retries=0) if model is None else model
    brief = design_from_request(request, workspace, run_id, execute=False, model=model,
                                normalize_requirements=True, planning_mode='adaptive',
                                planning_memory_mode='learn')
    if brief.get('status') != 'draft':
        return dict(accepted=False, status=brief.get('status', 'planning_failed'),
                    issues=brief.get('issues', []) + brief.get('questions', []), planning=brief)
    check_demo_plan(brief)
    # Keep the inspected plan fixed. Hosted delivery does not perform an
    # unbounded replan that could expand the demo's resource envelope.
    delivered = execute_delivery(brief, workspace, run_id, request, model,
                                 feedback=True, recovery=False, workers=1)
    result = finish_run(delivered['output'], workspace)
    ledger = brief.get('requirement_ledger')
    if ledger:
        audit = audit_delivery(RequirementLedger.model_validate(ledger), brief, delivered['output'])
        result['requirement_acceptance'] = audit
        result['accepted'] = result['accepted'] and audit['all_satisfied']
    if brief.get('research_design'):
        from .research_intent import audit_research_delivery
        audit = audit_research_delivery(brief, delivered['output'])
        result['research_acceptance'] = audit
        result['accepted'] = result['accepted'] and audit['accepted']
    result['status'] = 'completed' if result['accepted'] else 'unmet_requirements'
    result['specification'] = brief['plan']['spec']
    return result


def finish_run(output, workspace):
    from .model_audit import audit_batch
    directory = Path(output['directory']).resolve()
    if not directory.is_relative_to(Path(workspace).resolve()):
        raise ValueError('Output must belong to the active session')
    audit = audit_batch(directory)
    passed = audit['accepted'] == audit['planned'] == 1
    return dict(accepted=passed, status='completed' if passed else 'unmet_requirements',
                directory=str(directory), audit=audit)


def model_download(result, workspace):
    """Package only the current session's model exports and acceptance evidence."""
    directory = Path(result['directory']).resolve()
    if not directory.is_relative_to(Path(workspace).resolve()):
        raise ValueError('Output must belong to the active session')
    keep = {'feeder.json', 'case.json', 'metadata.json', 'equipment_catalog.json',
            'validation.json', 'simulation.json', 'solution.json', 'visualization.html',
            'case_generated.m'}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for folder in sorted(directory.glob('sample_*')):
            for path in sorted(folder.rglob('*')):
                if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(directory):
                    continue
                relative = path.relative_to(folder)
                if path.name in keep or relative.parts[0] == 'opendss':
                    archive.write(path, str(path.relative_to(directory)))
        archive.writestr('acceptance.json', json.dumps({k: v for k, v in result.items() if k != 'directory'}, indent=2))
    return buffer.getvalue()
