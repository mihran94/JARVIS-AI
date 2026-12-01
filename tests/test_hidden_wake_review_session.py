"""The hidden-wake overlay timeout must not end the authorised session.

The confirmed defect was the transition

    hidden local standby -> "Hey Jarvis" -> temporary Live overlay ->
    spoken Calculator/CapCut request -> visible review

The old 12-second overlay timeout stopped Live while the owner was still
speaking the request. Stopping Live closes the microphone session and
replaces the socket, so the review that arrived afterwards was bound to an
origin that no longer existed and the nominal 90-second approval was dead
before the owner ever saw it.

These tests drive the real overlay timer path and assert that:

* the overlay is suspended while the conversation is still running,
* a pending Calculator review keeps its session and its 90-second lifetime,
* a pending CapCut review keeps its session,
* an approved CapCut visual task and an approved CapCut export keep theirs,
* a genuine stop (muted microphone, ended session) still ends everything,
* the consent revision and the approval expiry are never touched.
"""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QStandardPaths

from desktop.app import Window
from desktop.voice_panel import VoiceWorker
from test_capcut_voice_approval import capcut, review


CALCULATOR = 'Calculator-la 17 times 23 calculate pannu'


@pytest.fixture
def window(tmp_path, monkeypatch, qt_application_session):
    for method in ('check_maintenance', 'refresh_voice_models',
                   'refresh_local_model_status', 'apply_hotkey'):
        monkeypatch.setattr(Window, method, lambda *args, **kwargs: None)
    value = Window(tmp_path)
    value.voice_panel.allow.setChecked(True)
    monkeypatch.setattr(value, 'get_key', lambda provider: 'test-key')
    monkeypatch.setattr(value, 'selected_model', lambda provider: 'test-model')
    monkeypatch.setattr(value, 'start_worker', lambda *a, **kw: pytest.fail('Unexpected model request'))
    monkeypatch.setattr(QStandardPaths, 'writableLocation', lambda _: str(tmp_path))
    yield value
    value.voice_rearm_timer.stop()
    value.voice_approval_timer.stop()
    value.voice_panel.wake_timer.stop()
    value.voice_panel.worker = None
    value.close()
    value.deleteLater()
    qt_application_session.processEvents()


def overlay_session(window):
    """The state the desktop is in after a hidden wake."""
    window.wake_standby = True
    window.overlay_voice_session = True
    window.overlay_needs_greeting = False
    window.display_m_overlay('listening')
    return window


def live_session(window):
    live = window.voice_session()
    socket = SimpleNamespace(abort=Mock(), deleteLater=Mock())
    live.socket = socket
    live.set_state('listening')
    return live, socket


def live_turn(live, socket, spoken='', reply='', *, complete=True):
    content = {'turnComplete': complete}
    if spoken:
        content['inputTranscription'] = {'text': spoken}
    if reply:
        content['outputTranscription'] = {'text': reply}
    live.receive_from(socket, json.dumps({'serverContent': content}))


def fire_overlay_timeout(window):
    """The 12-second overlay timer fires."""
    window.finish_wake_overlay()


def test_the_overlay_timeout_does_not_stop_the_session_while_the_owner_speaks(window):
    overlay_session(window)
    live, socket = live_session(window)
    live.set_state('listening')
    # The owner has spoken and the turn has not finished: the request is
    # still on its way.
    live.transcript[0] = 'open the calculator and'

    fire_overlay_timeout(window)

    assert live.active
    assert live.socket is socket
    assert window.overlay_voice_session


def test_the_overlay_timeout_ends_an_idle_overlay_session(window):
    overlay_session(window)
    live, socket = live_session(window)
    live.set_state('listening')

    fire_overlay_timeout(window)

    assert not live.active
    assert not window.overlay_voice_session


def test_a_pending_calculator_review_survives_the_overlay_timeout(window):
    overlay_session(window)
    live, socket = live_session(window)
    live_turn(live, socket, CALCULATOR)
    review = window.voice_desktop_approval
    assert review is not None

    fire_overlay_timeout(window)

    assert window.voice_desktop_approval is review
    assert live.active
    assert live.socket is socket
    assert review['expires'] > 0


def test_the_overlay_timeout_does_not_extend_the_approval_expiry(window, monkeypatch):
    import time

    overlay_session(window)
    live, socket = live_session(window)
    live_turn(live, socket, CALCULATOR)
    review = window.voice_desktop_approval
    original = review['expires']

    fire_overlay_timeout(window)

    assert window.voice_desktop_approval['expires'] == original
    # The original lifetime is still the original lifetime.
    assert original <= time.monotonic() + 90


def test_the_overlay_timeout_does_not_change_the_consent_revision(window):
    overlay_session(window)
    live, socket = live_session(window)
    live_turn(live, socket, CALCULATOR)
    review = window.voice_desktop_approval
    revision = window.voice_panel.consent.revision

    fire_overlay_timeout(window)

    assert window.voice_panel.consent.revision == revision
    assert window.voice_desktop_approval['consent_revision'] == revision


def test_the_reviewed_code_still_works_after_the_overlay_timeout(window, monkeypatch):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    monkeypatch.setattr('automation.calculator.foreground_calculator', lambda: object())
    monkeypatch.setattr('automation.calculator.calculate_in_window', lambda *a, **kw: '391')
    overlay_session(window)
    live, socket = live_session(window)
    live_turn(live, socket, CALCULATOR)
    review = window.voice_desktop_approval
    assert review is not None

    fire_overlay_timeout(window)
    assert window.voice_desktop_approval is review

    live_turn(live, socket, 'approve action ' + review['code'])
    assert window.voice_desktop_approval is None
    assert window.chat_launch is None
    launch.assert_called_once()


def test_a_muted_microphone_still_ends_the_session(window):
    overlay_session(window)
    live, socket = live_session(window)
    live.set_state('listening')

    window.voice_panel.microphone_muted = True
    fire_overlay_timeout(window)

    assert not window.overlay_voice_session
    assert not live.active


def test_a_finished_session_still_returns_to_the_standby(window):
    overlay_session(window)
    live, socket = live_session(window)
    live.set_state('idle')

    fire_overlay_timeout(window)

    assert not window.overlay_voice_session
    assert not live.active


def test_the_police_stop_of_the_session_is_not_delayed(window):
    overlay_session(window)
    live, socket = live_session(window)
    live.set_state('listening')

    window.voice_panel.stop_continuous = Mock()
    window.enter_wake_standby()

    assert not window.overlay_voice_session
    assert not live.active


# ── the CapCut cases of the same defect ─────────────────────────────────────

@pytest.mark.parametrize('kind', ['visual', 'export'])
def test_a_pending_capcut_review_survives_the_overlay_timeout(capcut, kind):
    pending = review(capcut, 'live', kind)
    overlay_session(capcut.window)
    live, socket = capcut.live_session()

    fire_overlay_timeout(capcut.window)

    assert capcut.window.voice_desktop_approval is pending
    assert live.active
    assert live.socket is socket


@pytest.mark.parametrize('kind', ['visual', 'export'])
def test_an_approved_capcut_task_survives_the_overlay_timeout(capcut, kind):
    pending = review(capcut, 'live', kind)
    capcut.turn('live', 'approve action ' + pending['code'])
    worker = capcut.workers[-1]
    overlay_session(capcut.window)
    live, socket = capcut.live_session()

    fire_overlay_timeout(capcut.window)

    assert not worker.interrupted
    assert live.active
    assert live.socket is socket
    assert capcut.window.capcut_voice_task_active()
