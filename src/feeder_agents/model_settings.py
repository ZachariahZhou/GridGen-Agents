"""Request-local model configuration for concurrent web sessions."""
from contextlib import contextmanager
from contextvars import ContextVar

_SETTINGS = ContextVar('gridgen_model_settings', default=None)
_KEYS = {'FEEDER_MODEL', 'OPENAI_API_KEY', 'OPENAI_BASE_URL'}


def current_model_settings():
    return dict(_SETTINGS.get() or {})


@contextmanager
def model_settings(settings):
    """Override provider settings without mutating process-global environment."""
    if set(settings) - _KEYS:
        raise ValueError('Unsupported model setting')
    token = _SETTINGS.set(dict(settings))
    try:
        yield
    finally:
        _SETTINGS.reset(token)
