"""The on-device model that JARVIS starts on this computer.

WHAT IS COVERED
    * The local model is only ever reached on the loopback interface, so
      it can never be turned into an open relay.
    * A model that is not installed is reported as missing, and nothing
      is downloaded.
    * The models the local server has are read from the server itself.
    * The model JARVIS uses is the owner's choice when it is there, and
      the one that is there when it is not.
"""
import httpx
import pytest

from core.local_model import (
    DEFAULT_BASE, DEFAULT_MODEL, LocalModelSupervisor, LocalModelUnavailable,
    candidate_paths, find_executable, is_loopback,
)


def tags_response(models):
    """The answer the local server gives about its models."""
    return {'models': [{'name': name} for name in models]}


def server(models=('qwen3:8b',), status=200):
    """A fake local server that answers about its models."""
    def handler(request):
        return httpx.Response(status, json=tags_response(models))
    return httpx.MockTransport(handler)


def test_only_the_loopback_interface_is_allowed():
    assert is_loopback('http://127.0.0.1:11434/api/tags') is True
    assert is_loopback('http://localhost:11434') is True
    assert is_loopback('http://192.168.1.10:11434') is False
    assert is_loopback('http://example.com') is False


def test_a_supervisor_refuses_an_address_that_is_not_this_machine():
    with pytest.raises(ValueError):
        LocalModelSupervisor(base='http://192.168.1.10:11434')


def test_the_models_the_server_has_are_read_from_the_server():
    supervisor = LocalModelSupervisor(transport=server(['qwen3:8b', 'llama3:8b']))
    assert supervisor.installed_models() == ['qwen3:8b', 'llama3:8b']


def test_a_server_that_is_not_there_has_no_models():
    supervisor = LocalModelSupervisor(transport=server(status=404))
    assert supervisor.installed_models() == []
    assert supervisor.is_running() is False


def test_a_model_that_is_not_installed_is_reported_as_missing():
    supervisor = LocalModelSupervisor(model='qwen3:8b',
                                      transport=server(['llama3:8b']),
                                      executable='/nowhere/ollama')
    status = supervisor.status()
    assert status.installed is False
    assert 'not installed' in status.detail
    assert status.ready is False


def test_the_model_is_ready_when_the_server_has_it():
    supervisor = LocalModelSupervisor(model='qwen3:8b',
                                      transport=server(['qwen3:8b']),
                                      executable='/nowhere/ollama')
    status = supervisor.status()
    assert status.running is True
    assert status.ready is True
    assert 'ready' in status.detail


def test_the_model_is_not_ready_when_the_server_does_not_have_it():
    supervisor = LocalModelSupervisor(model='qwen3:8b',
                                      transport=server(['llama3:8b']),
                                      executable='/nowhere/ollama')
    status = supervisor.status()
    assert status.running is True
    assert status.ready is False
    assert 'llama3:8b' in status.detail


def test_the_owner_model_wins_when_the_server_has_it():
    supervisor = LocalModelSupervisor(model='qwen3:8b',
                                      transport=server(['qwen3:8b', 'llama3:8b']),
                                      executable='/nowhere/ollama')
    assert supervisor.choose_model() == 'qwen3:8b'


def test_a_model_of_the_same_family_is_used_when_the_exact_one_is_missing():
    supervisor = LocalModelSupervisor(model='qwen3:8b',
                                      transport=server(['qwen3:4b']),
                                      executable='/nowhere/ollama')
    assert supervisor.choose_model() == 'qwen3:4b'


def test_the_first_model_is_used_when_the_owner_model_is_not_there():
    supervisor = LocalModelSupervisor(model='mixtral:8x7b',
                                      transport=server(['llama3:8b', 'gemma2:9b']),
                                      executable='/nowhere/ollama')
    assert supervisor.choose_model() == 'llama3:8b'


def test_starting_a_model_that_is_not_installed_says_so(monkeypatch):
    # Exercise an absent installation even on a developer's PC with Ollama.
    monkeypatch.setattr('core.local_model.find_executable', lambda: '')
    supervisor = LocalModelSupervisor(executable='')
    with pytest.raises(LocalModelUnavailable):
        supervisor.start()


def test_the_executable_is_looked_for_in_the_known_places():
    paths = [str(path) for path in candidate_paths()]
    assert all('ollama' in path.casefold() for path in paths)
    assert isinstance(find_executable(), str)


def test_the_default_model_is_the_one_the_registry_names():
    assert DEFAULT_MODEL == 'qwen3:8b'
    assert DEFAULT_BASE == 'http://127.0.0.1:11434'


# ── the environment proxies must not reach the on-device model (OPS-01) ─────

def _record_clients(monkeypatch):
    """Record how every httpx client in this process is configured."""
    recorded = []
    original = httpx.Client

    class RecordingClient(original):
        def __init__(self, *args, **kwargs):
            recorded.append(kwargs)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, 'Client', RecordingClient)
    return recorded


def test_the_model_listing_ignores_the_environment_proxies(monkeypatch):
    """A proxy variable on the machine must not redirect a local request.

    The listing is a health check of a server that runs on this computer.
    It must reach it directly, exactly like the generation adapter does, and
    it must not be sent through a proxy that happens to be configured.
    """
    for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy',
                 'https_proxy', 'all_proxy'):
        monkeypatch.setenv(name, 'http://127.0.0.1:9/proxy-that-must-not-be-used')

    recorded = _record_clients(monkeypatch)
    supervisor = LocalModelSupervisor(transport=server(['qwen3:8b']))
    assert supervisor.installed_models() == ['qwen3:8b']
    assert recorded, 'the supervisor did not make a request'
    assert all(kwargs.get('trust_env') is False for kwargs in recorded), recorded


def test_the_generation_adapter_uses_the_same_direct_behaviour(monkeypatch):
    """The listing and the generation must agree about the proxy rule."""
    from providers import ollama

    for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy',
                 'https_proxy', 'all_proxy'):
        monkeypatch.setenv(name, 'http://127.0.0.1:9/proxy-that-must-not-be-used')

    recorded = _record_clients(monkeypatch)
    ok, message = ollama.probe_model_listing('qwen3:8b',
                                              transport=server(['qwen3:8b']))
    assert ok, message
    assert recorded, 'the adapter did not make a request'
    assert all(kwargs.get('trust_env') is False for kwargs in recorded), recorded
