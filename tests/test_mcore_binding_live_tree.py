"""The M-CORE binding as the live running tree holds it.

The delivery's own tests cover the binding against a window that keeps the
status label on itself. The live tree keeps that label on the chat column
of the prime shell, and its HUD repaints many times a second. These tests
cover the two things that differ there: where the label is found, and how
often the credential behind the provider is read.
"""
from types import SimpleNamespace

from desktop import mcore_binding as binding
from desktop import prime_ui


class FakeCombo:
    def __init__(self, text):
        self._text = text

    def currentText(self):
        return self._text


class FakeStatusLabel:
    def __init__(self, text):
        self._text = text
        self.writes = 0

    def text(self):
        return self._text

    def setText(self, value):
        self._text = value
        self.writes += 1


def make_window(**overrides):
    window = SimpleNamespace()
    window.policy = SimpleNamespace(stopped=False)
    window.voice_panel = SimpleNamespace(speaking=False, listening=False, muted=False)
    window.ai_visual_state = 'idle'
    window.system_metrics_data = {}
    window.system_metrics_updated_at = None
    window.system_summary = ''
    window.chat_provider = FakeCombo('Gemini')
    window.conversation_provider = lambda: 'Gemini'
    window.router = SimpleNamespace(spec=lambda name: SimpleNamespace(local=False))
    window.vault = SimpleNamespace(get=lambda name: '')
    window.live_voice = None
    window.upload_list = None
    window.store = SimpleNamespace(get=lambda key, default=None: default)
    for key, value in overrides.items():
        setattr(window, key, value)
    return window


def test_the_status_label_is_found_on_the_window_itself():
    """The delivery's layout keeps the label on the window."""
    label = FakeStatusLabel('UPTIME   01:00\nENGINE   Gemini')
    window = make_window(status_detail=label)
    assert binding.status_label(window) is label


def test_the_status_label_is_found_on_the_prime_chat_column():
    """The live tree keeps the label on the chat column of the prime shell."""
    label = FakeStatusLabel('UPTIME   01:00\nENGINE   Gemini')
    window = make_window(prime_chat=SimpleNamespace(status_detail=label))
    assert binding.status_label(window) is label


def test_a_window_without_a_status_label_is_not_an_error():
    assert binding.status_label(make_window()) is None


def test_the_engine_line_is_rewritten_where_the_live_tree_keeps_it():
    """A provider that cannot answer must not read as a live connection."""
    label = FakeStatusLabel('UPTIME   01:00\nNETWORK   Upload 1 KiB/s\nENGINE   Gemini')
    window = make_window(prime_chat=SimpleNamespace(status_detail=label))
    binding.MCoreBinding(window).apply()
    text = label.text()
    assert 'ENGINE   Gemini · Sign-in required' in text
    assert 'API Providers' in text


def test_the_engine_line_is_not_rewritten_when_it_already_says_it():
    """The HUD repaints often, so an unchanged line is left alone."""
    label = FakeStatusLabel('UPTIME   01:00\nENGINE   Gemini')
    window = make_window(status_detail=label)
    binding.MCoreBinding(window).apply()
    writes = label.writes
    binding.MCoreBinding(window).apply()
    assert label.writes == writes


def test_the_credential_is_read_once_and_then_kept():
    """Reading the Windows Credential Manager on every repaint is too much."""
    reads = []

    def get(name):
        reads.append(name)
        return ''

    window = make_window(vault=SimpleNamespace(get=get))
    live = binding.MCoreBinding(window)
    live.apply()
    live.apply()
    live.apply()
    assert len(reads) == 1


def test_a_new_provider_is_read_at_once():
    """The owner can change the provider at any moment."""
    reads = []

    def get(name):
        reads.append(name)
        return ''

    window = make_window(vault=SimpleNamespace(get=get))
    live = binding.MCoreBinding(window)
    live.apply()
    window.chat_provider = FakeCombo('Ollama')
    live.apply()
    assert reads == ['Gemini', 'Ollama']


def test_the_engine_line_carries_the_state_the_contract_resolved():
    """The HUD shows what the state model says, not what it assumes."""
    window = make_window()
    assert prime_ui.engine_with_state(window, 'Gemini') == 'Gemini'
    window.mcore_snapshot = SimpleNamespace(provider_text='Sign-in required')
    assert prime_ui.engine_with_state(window, 'Gemini Live') == 'Gemini Live · Sign-in required'
