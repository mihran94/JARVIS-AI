"""Checks that the M-CORE contract is bound to the running application.

The contract and the state model are already covered as data by
``test_mcore_hud_contract.py``. These tests cover the seam: the facts are
collected from what the window really observed, the resolved controls are
written back onto the window, and a control that cannot run carries the
reason that can be read aloud.
"""
from types import SimpleNamespace

import pytest

from desktop import mcore_binding as binding
from desktop import mcore_contract as contract
from desktop import mcore_hud_state as hud


class FakeButton:
    """A button that records what the contract decided about it."""

    def __init__(self):
        self.enabled = True
        self.tooltip = ''

    def setEnabled(self, value):
        self.enabled = bool(value)

    def setToolTip(self, text):
        self.tooltip = text


class FakeStatusLabel:
    def __init__(self, text):
        self._text = text

    def text(self):
        return self._text

    def setText(self, text):
        self._text = text


class FakeCombo:
    """A combo box that only knows the value it shows."""

    def __init__(self, value):
        self._value = value

    def currentText(self):
        return self._value

    def setToolTip(self, text):
        self.tooltip = text


def make_window(**overrides):
    """A window stand-in that reports only what a test gives it."""
    window = SimpleNamespace()
    window.policy = SimpleNamespace(stopped=False)
    window.voice_panel = SimpleNamespace(speaking=False, listening=False, muted=False,
                                         microphone_muted=False, speaker_worker=None,
                                         consent=SimpleNamespace(listening=False))
    window.ai_visual_state = 'idle'
    window.live_voice = None
    window.router = SimpleNamespace(spec=lambda name: SimpleNamespace(local=False))
    window.vault = SimpleNamespace(get=lambda name: '')
    window.conversation_provider = lambda: 'Gemini'
    window.chat_launch = None
    window.coding_pending = None
    window.worker = None
    window.system_metrics_data = {}
    window.system_metrics_updated_at = None
    window.system_summary = ''
    window.chat_approve_button = FakeButton()
    window.chat_decline_button = FakeButton()
    window.chat_task_approve = FakeButton()
    window.chat_task_decline = FakeButton()
    window.chat_provider = FakeCombo('Gemini')
    window.motion_mode_choice = FakeCombo('Normal')
    window.status_detail = FakeStatusLabel(
        'UPTIME   01:20\nPROCESSES   314\nNETWORK   Upload 14.6 KiB/s\n'
        'PLATFORM   Windows\nENGINE   Gemini')
    for name, value in overrides.items():
        setattr(window, name, value)
    return window


# -- the facts come from what the window observed --------------------------

def test_a_microphone_that_is_off_is_reported_as_off():
    window = make_window()
    window.mic_status_label = lambda: 'OFF'
    facts = binding.build_facts(window)
    assert facts.mic_state == 'off'


def test_a_live_microphone_is_reported_as_live():
    window = make_window()
    window.mic_status_label = lambda: 'LIVE'
    facts = binding.build_facts(window)
    assert facts.mic_state == 'live'


def test_the_voice_state_follows_the_window():
    window = make_window()
    assert binding.build_facts(window).voice_state == 'idle'
    window.voice_panel.speaking = True
    assert binding.build_facts(window).voice_state == 'speaking'
    window.voice_panel.speaking = False
    window.voice_panel.listening = True
    assert binding.build_facts(window).voice_state == 'listening'
    window.policy.stopped = True
    assert binding.build_facts(window).voice_state == 'stopped'


def test_a_local_provider_is_available_without_a_key():
    window = make_window()
    window.router = SimpleNamespace(spec=lambda name: SimpleNamespace(local=True))
    name, state, _ = binding.provider_facts(window)
    assert (name, state) == ('Gemini', hud.PROVIDER_AVAILABLE)


def test_a_provider_without_a_key_asks_for_a_sign_in():
    window = make_window()
    name, state, reason = binding.provider_facts(window)
    assert (name, state) == ('Gemini', hud.PROVIDER_SIGNIN)
    assert 'API Providers' in reason


def test_a_stored_key_makes_the_provider_available():
    window = make_window()
    window.vault = SimpleNamespace(get=lambda name: 'secret')
    name, state, _ = binding.provider_facts(window)
    assert (name, state) == ('Gemini', hud.PROVIDER_AVAILABLE)


def test_an_unreachable_vault_is_reported_as_unavailable():
    def explode(name):
        raise RuntimeError('Windows Credential Manager is unavailable.')

    window = make_window()
    window.vault = SimpleNamespace(get=explode)
    _, state, reason = binding.provider_facts(window)
    assert state == hud.PROVIDER_UNAVAILABLE
    assert 'Credential Manager' in reason


def test_a_waiting_review_is_the_state_the_owner_sees():
    window = make_window()
    assert binding.build_facts(window).task_state == 'none'
    window.chat_launch = ('CapCut', 'ticket', 'action', 'operation')
    facts = binding.build_facts(window)
    assert facts.task_state == 'awaiting_result'
    assert facts.approval_pending is True


def test_an_unmeasured_reading_is_never_reported_as_zero():
    window = make_window()
    window.system_metrics_data = {}
    facts = binding.build_facts(window)
    assert facts.cpu_percent is None
    assert facts.ram_percent is None
    snapshot = hud.derive(facts)
    assert snapshot.metrics['cpu'] == hud.UNAVAILABLE
    assert '0' not in snapshot.metrics.values()


# -- the contract reaches the window ---------------------------------------

def test_every_published_control_is_resolved_for_the_window():
    window = make_window()
    applied = binding.MCoreBinding(window).apply()
    assert len(window.mcore_controls) == len(contract.CONTROLS) == 38
    assert applied.state


def test_approving_is_refused_when_no_review_is_pending():
    window = make_window()
    binding.MCoreBinding(window).apply()
    assert window.chat_approve_button.enabled is False
    assert 'no review' in window.chat_approve_button.tooltip.lower()


def test_approving_is_allowed_when_a_review_is_pending():
    window = make_window()
    window.chat_launch = ('CapCut', 'ticket', 'action', 'operation')
    binding.MCoreBinding(window).apply()
    assert window.chat_approve_button.enabled is True
    assert window.chat_task_approve.enabled is True


def test_a_disabled_control_always_says_why():
    window = make_window()
    binding.MCoreBinding(window).apply()
    for status in window.mcore_controls.values():
        if not status.enabled:
            assert status.reason.strip(), status.id


def test_the_engine_line_does_not_read_as_a_live_connection():
    """A provider that cannot answer yet must not look connected."""
    window = make_window()
    binding.MCoreBinding(window).apply()
    text = window.status_detail.text()
    assert 'Sign-in required' in text
    assert 'ENGINE   Gemini · Sign-in required' in text


def test_a_ready_provider_says_so_on_the_engine_line():
    window = make_window()
    window.vault = SimpleNamespace(get=lambda name: 'secret')
    binding.MCoreBinding(window).apply()
    text = window.status_detail.text()
    assert 'ENGINE   Gemini · Available' in text


def test_the_engine_line_is_never_left_with_two_states():
    """Applying the binding twice must not stack the provider state."""
    window = make_window()
    binding.MCoreBinding(window).apply()
    binding.MCoreBinding(window).apply()
    text = window.status_detail.text()
    assert text.count('Sign-in required') == 1
    assert text.count('Add a key for Gemini') == 1
    assert 'ENGINE   Gemini · Sign-in required' in text


def test_the_binding_survives_a_window_that_is_still_being_built():
    """The HUD must not break while the window is still being constructed."""
    window = make_window()
    window.voice_panel = None
    window.router = None
    window.vault = None
    window.status_detail = None
    applied = binding.MCoreBinding(window).apply()
    assert applied.state
    assert window.mcore_controls


@pytest.mark.parametrize('control_id', ['G01', 'G02', 'G03', 'G05', 'T02', 'T03', 'P05'])
def test_the_live_control_statuses_match_the_contract(control_id):
    window = make_window()
    status = binding.MCoreBinding(window).control(control_id)
    expected = contract.status_for(control_id, binding.build_facts(window))
    assert status.id == expected.id
    assert status.enabled == expected.enabled
    assert status.authority_scope == expected.authority_scope


def test_the_binding_does_not_read_the_settings_on_every_refresh():
    """The HUD repaints often, so the binding must not poll the settings."""
    window = make_window()
    reads = []
    window.store = SimpleNamespace(get=lambda key, default=None: reads.append(key))
    binding.MCoreBinding(window).apply()
    binding.MCoreBinding(window).apply()
    assert reads == []
