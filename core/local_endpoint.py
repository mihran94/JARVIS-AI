"""A configurable port can never change the local model's loopback host."""
import os


def configured_port(environment=None):
    value = (os.environ if environment is None else environment).get('JARVIS_OLLAMA_PORT', '11434')
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
        raise ValueError('JARVIS_OLLAMA_PORT must be a local TCP port number.')
    port = int(value)
    if not 1024 <= port <= 65535:
        raise ValueError('JARVIS_OLLAMA_PORT must be between 1024 and 65535.')
    return port


OLLAMA_PORT = configured_port()
OLLAMA_BASE = f'http://127.0.0.1:{OLLAMA_PORT}'
