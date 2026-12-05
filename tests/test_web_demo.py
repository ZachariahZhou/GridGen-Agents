import io
import os
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from feeder_agents.model_settings import current_model_settings, model_settings
from feeder_agents.web_demo import check_demo_plan, generate_example, model_download, session_workspace


def test_session_directories_are_distinct(tmp_path, monkeypatch):
    import feeder_agents.web_demo as web
    def make(**kwargs):
        path = tmp_path / str(len(list(tmp_path.iterdir())))
        path.mkdir()
        return str(path)
    monkeypatch.setattr(web.tempfile, 'mkdtemp', make)
    first, second = {}, {}
    a, b = session_workspace(first), session_workspace(second)
    assert a != b
    assert session_workspace(first) == a
    (a / 'private.txt').write_text('private')
    assert not (b / 'private.txt').exists()


def test_provider_context_is_thread_local_and_redacts_visitor_key(monkeypatch):
    from feeder_agents.agent import configured_model
    from feeder_agents.ui_diagnostics import redact_text
    monkeypatch.setenv('OPENAI_API_KEY', 'original-process-key')
    barrier = threading.Barrier(2)
    def worker(name):
        settings = dict(FEEDER_MODEL=name, OPENAI_API_KEY=name + '-private-key', OPENAI_BASE_URL='https://api.example.org/v1')
        with model_settings(settings):
            barrier.wait(timeout=5)
            model = configured_model()
            assert model.model_name == name
            assert model.openai_api_key.get_secret_value() == settings['OPENAI_API_KEY']
            assert redact_text(settings['OPENAI_API_KEY']) == '[REDACTED]'
        assert current_model_settings() == {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(worker, ['visitor-a', 'visitor-b']))
    assert os.environ['OPENAI_API_KEY'] == 'original-process-key'


def test_nested_provider_errors_do_not_expose_keys_in_download_records():
    from feeder_agents.ui_diagnostics import redact_tree
    with model_settings({'OPENAI_API_KEY': 'visitor-fake-sensitive-key'}):
        value = redact_tree({'issues': [{'message': 'Rejected visitor-fake-sensitive-key'}], 'count': 1})
    assert value == {'issues': [{'message': 'Rejected [REDACTED]'}], 'count': 1}


@pytest.mark.parametrize('spec', [dict(n_buses=301), dict(n_buses=25, count=2), dict(n_buses=None),
                                dict(n_buses=25, repair_policy={'strategy': 'agent'})])
def test_hosted_limits_reject_without_rewriting(spec):
    before = dict(spec)
    with pytest.raises(ValueError):
        check_demo_plan(dict(plan_type='feeder', plan=dict(spec=spec)))
    assert spec == before


def test_hosted_limits_reject_specialized_searches():
    with pytest.raises(ValueError):
        check_demo_plan(dict(plan_type='inverse_design'))


@pytest.mark.parametrize('family', ['Rural distribution', 'Urban MV/LV distribution', 'Transmission'])
def test_quick_examples_use_real_solvers_and_session_only_downloads(tmp_path, family):
    result = generate_example(tmp_path, 'demo', family)
    assert result['accepted'], result
    payload = model_download(result, tmp_path)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert 'acceptance.json' in archive.namelist()
        assert any(n.endswith(('Master.dss', '.m')) for n in archive.namelist())
        assert not any('sqlite' in n or '.env' in n or 'planning' in n for n in archive.namelist())
    with pytest.raises(ValueError):
        model_download(result, tmp_path / 'another_session')


def test_hosted_ui_without_credentials_and_example(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import feeder_agents.web_demo as web
    monkeypatch.setattr(web, 'session_workspace', lambda state: tmp_path)
    monkeypatch.chdir(tmp_path)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'streamlit_app.py').run(timeout=20)
    assert not app.exception
    assert app.title[0].value == 'GridGen-Agent'
    next(b for b in app.button if b.label == 'Generate example').click().run(timeout=45)
    assert not app.exception
    assert app.session_state['latest_result']['accepted']
    assert app.session_state['latest_download']


def test_language_workflow_checks_export_and_request_without_new_planning(tmp_path, monkeypatch):
    from feeder_agents import design, delivery, web_demo
    calls = []
    def draft(request, workspace, run_id, **kwargs):
        calls.append(kwargs['execute'])
        return dict(status='draft', plan_type='feeder', plan=dict(spec=dict(count=1, n_buses=25)))
    def execute(brief, workspace, run_id, request, model, **kwargs):
        assert kwargs['recovery'] is False
        result = generate_example(workspace, run_id, 'Rural distribution')
        return dict(output=dict(directory=result['directory']))
    monkeypatch.setattr(design, 'design_from_request', draft)
    monkeypatch.setattr(delivery, 'execute_delivery', execute)
    result = web_demo.generate_from_language('Generate exactly 25 buses.', tmp_path, 'language', model=object())
    assert result['accepted'] and calls == [False]
