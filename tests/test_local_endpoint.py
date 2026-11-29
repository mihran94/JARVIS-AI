import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from core.local_endpoint import configured_port


@pytest.mark.parametrize('value', ['https://example.com', '0', '80', '65536', '-1', '١١٤٣٥'])
def test_local_port_configuration_cannot_choose_a_remote_host_or_privileged_port(value):
    with pytest.raises(ValueError):
        configured_port({'JARVIS_OLLAMA_PORT': value})


def test_custom_port_is_consistent_in_supervisor_registry_and_requests():
    assert configured_port({}) == 11434
    assert configured_port({'JARVIS_OLLAMA_PORT': '11435'}) == 11435
    environment = dict(os.environ, JARVIS_OLLAMA_PORT='11435')
    code = ('import json; from core.local_model import DEFAULT_ENDPOINT as a; '
            'from providers.ollama import DEFAULT_ENDPOINT as b, TAGS_ENDPOINT; '
            'from providers.registry import specs; '
            'print(json.dumps([a,b,specs()["Ollama"].endpoint,TAGS_ENDPOINT]))')
    result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                            env=environment, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values[:3] == ['http://127.0.0.1:11435/v1/chat/completions'] * 3
    assert values[3] == 'http://127.0.0.1:11435/api/tags'
