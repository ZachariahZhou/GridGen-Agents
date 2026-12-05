"""Hosted, session-isolated entry point: streamlit run streamlit_app.py."""
import hmac
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'src'))

import streamlit as st
import streamlit.components.v1 as components

from feeder_agents.model_settings import model_settings
from feeder_agents.ui_diagnostics import redact_text, redact_tree
from feeder_agents.web_demo import (
    MAX_BUSES, MAX_SESSION_RUNS, claim_run, generate_example,
    generate_from_language, model_download, session_workspace,
)

st.set_page_config(page_title='GridGen-Agent', page_icon='⚡', layout='wide')


@st.cache_resource
def computation_slot():
    return threading.BoundedSemaphore(1)


def demo_settings():
    try:
        return dict(st.secrets.get('demo', {}))
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return {}


settings = demo_settings()
workspace = session_workspace(st.session_state)
st.title('GridGen-Agent')
st.markdown('**Describe a power grid. Generate a callable model. Inspect its electrical checks.**')
st.caption('LangChain requirement compilation · LangGraph distribution workflow · OpenDSS / MATPOWER exports')
st.sidebar.header('Session')
st.sidebar.caption('Your models and memory are isolated from other browser sessions. Download results before leaving; hosted storage is temporary.')
st.sidebar.write(f"Runs used: {st.session_state.get('_gridgen_runs', 0)} / {MAX_SESSION_RUNS}")
st.sidebar.caption(f'Hosted limits: one model per request, up to {MAX_BUSES} buses; one active computation per server.')
st.sidebar.link_button('Source code and full tool', 'https://github.com/ZachariahZhou/GridGen-Agents')

example_tab, language_tab, results_tab, workflow_tab = st.tabs([
    'Quick example', 'Natural-language design', 'Model and checks', 'Workflow',
])


def run_job(operation, provider=None):
    gate = computation_slot()
    if not gate.acquire(blocking=False):
        st.info('Another model is being generated. Please try again shortly.')
        return
    try:
        run_id = claim_run(st.session_state)
        st.session_state.pop('latest_result', None)
        st.session_state.pop('latest_download', None)
        # Explicit empty overrides prevent a visitor request from accidentally
        # inheriting a local developer key when this entry point runs locally.
        with model_settings(provider or {'FEEDER_MODEL': None, 'OPENAI_API_KEY': None, 'OPENAI_BASE_URL': None}):
            try:
                with st.status('Building and validating the model...', expanded=True) as status:
                    st.write('Compile or load the specification, construct the model, and run electrical checks.')
                    result = redact_tree(operation(run_id))
                    st.session_state['latest_result'] = result
                    if result.get('directory'):
                        st.session_state['latest_download'] = model_download(result, workspace)
                    else:
                        st.session_state.pop('latest_download', None)
                    passed = bool(result.get('accepted'))
                    status.update(label='Model accepted' if passed else 'Requirements need attention',
                                  state='complete' if passed else 'error', expanded=False)
                if passed:
                    st.success('Model generated and checked. Open Model and checks to view and download it.')
                else:
                    st.warning('This request has not passed all checks. Inspect the details before using the model.')
            except Exception as exc:
                st.error(redact_text(f'{type(exc).__name__}: {exc}'))
    except ValueError as exc:
        st.warning(str(exc))
    finally:
        gate.release()


with example_tab:
    st.subheader('Try a complete workflow without an API key')
    st.write('Each click constructs a new model from an input specification. Examples are computed on the server, not loaded from a published feeder collection.')
    family = st.selectbox('Model family', ['Rural distribution', 'Urban MV/LV distribution', 'Transmission'])
    seed = st.number_input('Random seed', min_value=0, max_value=2147483647, value=42, step=1)
    descriptions = {
        'Rural distribution': '25 buses, 10 kV, 400 kW load and 30% PV, with a radial backbone.',
        'Urban MV/LV distribution': 'Three transformers and 24 customers, 10/0.4 kV, 96 kW load and phase-resolved injections.',
        'Transmission': '37 buses, 110 kV, six generators, 300 MW load and a meshed topology.',
    }
    st.info(descriptions[family])
    if st.button('Generate example', type='primary'):
        run_job(lambda run_id: generate_example(workspace, run_id, family, int(seed)))

with language_tab:
    st.subheader('Design from your own requirement')
    st.write('Specify an exact bus count, voltage, total load, and any properties that matter to your study. The hosted demo checks the plan before running it.')
    shared_enabled = settings.get('shared_key_enabled', False) is True
    shared_ready = shared_enabled and bool(settings.get('api_key')) and bool(settings.get('access_code'))
    shared = st.checkbox('Use the demonstration provider', value=False) if shared_ready else False
    access_code = st.text_input('Demonstration access code', type='password') if shared else ''
    model_name = str(settings.get('model', 'qwen3.7-plus'))
    if not shared:
        model_name = st.text_input('Model identifier', value=model_name, max_chars=200)
        visitor_key = st.text_input('Your provider API key', type='password', key='visitor_api_key', max_chars=1024)
    else:
        visitor_key = ''
        st.caption(f'Configured demonstration model: {model_name}')
    base_url = str(settings.get('base_url', 'https://dashscope.aliyuncs.com/compatible-mode/v1'))
    st.caption(f'Provider endpoint: {base_url}. Requests and relevant model observations are sent to this provider. Keys are held in the current session and are not written into model downloads.')
    request = st.text_area('Design request', max_chars=4000, height=140,
        value='Generate a rural 10 kV radial feeder with exactly 37 buses and 360 kW total load. Set PV capacity to 30% of load and export an OpenDSS model.')
    if st.button('Generate from request', type='primary'):
        authorized = shared and hmac.compare_digest(access_code.encode('utf-8'), str(settings['access_code']).encode('utf-8'))
        api_key = str(settings['api_key']) if authorized else visitor_key
        if shared and not authorized:
            st.error('The demonstration access code is incorrect.')
        elif not api_key.strip() or not model_name.strip():
            st.info('Provide your model identifier and API key, or try Quick example without an API key.')
        else:
            provider = dict(FEEDER_MODEL=model_name.strip(), OPENAI_API_KEY=api_key.strip(), OPENAI_BASE_URL=base_url)
            run_job(lambda run_id: generate_from_language(request, workspace, run_id), provider)

with results_tab:
    latest = st.session_state.get('latest_result')
    if latest is None:
        st.info('Generate a model to see its visualization, downloadable files and acceptance checks.')
    else:
        a, b = st.columns(2)
        a.metric('Final acceptance', 'Passed' if latest.get('accepted') else 'Not passed')
        b.metric('Models checked', latest.get('audit', {}).get('planned', 0))
        if st.session_state.get('latest_download'):
            st.download_button('Download model and checks', st.session_state['latest_download'],
                               file_name='gridgen-model.zip', mime='application/zip')
        if latest.get('directory'):
            directory = Path(latest['directory']).resolve()
            if directory.is_relative_to(workspace.resolve()):
                views = sorted(directory.glob('sample_*/visualization.html'))
                if views:
                    components.html(views[0].read_text(encoding='utf-8'), height=740, scrolling=True)
        with st.expander('Specification and acceptance evidence'):
            st.json({k: v for k, v in latest.items() if k != 'directory'})

with workflow_tab:
    st.subheader('One engineering workflow, two entry points')
    st.markdown('''
1. **Specify** a model in natural language, or select a structured example.
2. **Compile and inspect** the requested properties and supported model family.
3. **Construct** topology, equipment, loads and generation with engineering tools.
4. **Validate and repair** within the declared requirements and permissions.
5. **Reload and check** the exported OpenDSS or MATPOWER model.
6. **Download** the model and its acceptance evidence.

Natural-language interpretation uses LangChain; the distribution construction
loop uses LangGraph. The solvers perform the electrical calculations. The demo
does not change the requested size or relax limits to claim success.

The full package also exposes protected revisions, response-target searches,
batch generation and additional tools. These longer workflows remain available
through the local app and CLI. The public demo is a small, temporary workspace.
''')
