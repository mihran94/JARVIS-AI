"""Only the current, unexpired microphone review can authorize a calculation."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QApplication

from automation.desktop_tasks import DesktopTask
from desktop.app import Window
from desktop.voice_panel import VoiceWorker


@pytest.fixture
def reviewed_calculation(tmp_path, monkeypatch):
    app = QApplication.instance()
    window = Window(tmp_path)
    window.read_replies.setChecked(False)
    panel = window.voice_panel
    panel.allow.setChecked(True)
    launch = Mock(return_value=None)
    monkeypatch.setattr('desktop.app.launch_app', launch)
    # These tests stop at the existing approved scheduling boundary. A timer
    # must not advance into Windows Calculator while native input is absent.
    monkeypatch.setattr(window.desktop_task_timer, 'start', lambda *args: None)
    workers = []

    def rearm():
        worker = VoiceWorker(panel.consent, lambda *_: None)
        workers.append(worker)
        panel.worker = worker
        panel.discard_recognition = False
        worker.transcript.connect(panel.on_transcript)
        return worker

    rearm()

    def review():
        assert window.queue_desktop_task(
            'review', DesktopTask('Calculator', '17 * 23', True), voice_review=True)
        assert window.voice_desktop_approval is not None
        return window.voice_desktop_approval['code']

    def emit(text):
        # Preserve real Qt sender provenance through Worker -> VoicePanel ->
        # Window; calling the consumer directly would not be trusted speech.
        panel.worker.transcript.emit(text)

    try:
        yield SimpleNamespace(window=window, panel=panel, launch=launch,
                              review=review, emit=emit, rearm=rearm)
    finally:
        window.voice_approval_timer.stop()
        window.desktop_task_timer.stop()
        panel.wake_timer.stop()
        panel.worker = None
        window.desktop_pending = None
        window.chat_launch = None
        window.clear_voice_desktop_approval()
        for worker in workers:
            worker.deleteLater()
        window.close()
        window.deleteLater()
        app.processEvents()


def test_wrong_code_preserves_the_current_review(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()
    pending = case.window.chat_launch
    wrong = '000000' if code != '000000' else '000001'

    case.emit('approve action ' + wrong)

    case.launch.assert_not_called()
    assert case.window.chat_launch is pending
    assert case.window.voice_desktop_approval['code'] == code
    assert case.window.desktop_pending is None


def test_repeated_final_transcript_can_execute_only_once(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()

    case.emit('approve action ' + code)
    pending = case.window.desktop_pending
    case.emit('approve action ' + code)

    case.launch.assert_called_once_with('Calculator')
    assert pending is not None
    assert case.window.desktop_pending is pending
    assert case.window.chat_launch is None
    assert case.window.voice_desktop_approval is None


def test_exact_spoken_decline_never_schedules_native_work(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()

    case.emit('decline action ' + code)

    case.launch.assert_not_called()
    assert case.window.chat_launch is None
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None


def test_expired_code_cannot_approve_its_review(reviewed_calculation, monkeypatch):
    case = reviewed_calculation
    code = case.review()
    expires = case.window.voice_desktop_approval['expires']
    monkeypatch.setattr('desktop.app.time.monotonic', lambda: expires)

    case.emit('approve action ' + code)

    case.launch.assert_not_called()
    assert case.window.chat_launch is None
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None


def test_stop_resume_does_not_restore_the_old_spoken_code(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()
    case.window.stop()
    case.window.resume()
    case.panel.allow.setChecked(False)
    case.panel.allow.setChecked(True)
    case.rearm()
    assert not case.window.policy.stopped
    assert case.panel.consent.listening

    case.emit('approve action ' + code)

    case.launch.assert_not_called()
    assert case.window.chat_launch is None
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None


def test_revoke_then_grant_invalidates_the_bound_consent_revision(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()
    revision = case.window.voice_desktop_approval['consent_revision']
    # Exercise revision checking independently of the checkbox's eager
    # cancellation hook: permission is valid again when the phrase arrives.
    case.panel.consent.revoke()
    case.panel.consent.grant()
    assert case.panel.consent.listening
    assert case.panel.consent.revision != revision

    case.emit('approve action ' + code)

    case.launch.assert_not_called()
    assert case.window.chat_launch is None
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None


def test_mute_then_unmute_does_not_restore_the_review(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()
    case.window.set_microphone_muted(True)
    case.window.set_microphone_muted(False)
    case.rearm()
    assert not case.panel.microphone_muted

    case.emit('approve action ' + code)

    case.launch.assert_not_called()
    assert case.window.chat_launch is None
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None


def test_conversation_change_rejects_the_old_code(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()
    pending = case.window.chat_launch
    case.window.session = 'another-conversation'

    case.emit('approve action ' + code)

    case.launch.assert_not_called()
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None
    # A stale review must not decline a pending action in another session.
    assert case.window.chat_launch is pending


def test_equal_but_replaced_pending_tuple_is_not_the_approved_identity(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()
    original = case.window.chat_launch
    replacement = tuple(list(original))
    assert replacement == original and replacement is not original
    case.window.chat_launch = replacement

    case.emit('approve action ' + code)

    case.launch.assert_not_called()
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None
    assert case.window.chat_launch is replacement


@pytest.mark.parametrize('change', ['hide', 'alter_label'])
def test_review_must_still_be_the_displayed_card(reviewed_calculation, change):
    case = reviewed_calculation
    code = case.review()
    if change == 'hide':
        case.window.chat_approval.hide()
    else:
        case.window.chat_approval_label.setText('A different action is displayed.')

    case.emit('approve action ' + code)

    case.launch.assert_not_called()
    assert case.window.chat_launch is None
    assert case.window.voice_desktop_approval is None
    assert case.window.desktop_pending is None


def test_bare_yes_does_not_answer_the_review(reviewed_calculation):
    case = reviewed_calculation
    code = case.review()
    pending = case.window.chat_launch

    case.emit('yes')

    case.launch.assert_not_called()
    assert case.window.chat_launch is pending
    assert case.window.voice_desktop_approval['code'] == code
    assert case.window.desktop_pending is None


def test_new_review_does_not_reuse_an_issued_code(reviewed_calculation, monkeypatch):
    case = reviewed_calculation
    values = iter((123456, 123456, 654321))
    monkeypatch.setattr('desktop.app.secrets.randbelow', lambda _: next(values))
    first = case.review()
    case.emit('decline action ' + first)
    second = case.review()

    assert first == '123456'
    assert second == '654321'
    case.emit('approve action ' + first)

    case.launch.assert_not_called()
    assert case.window.voice_desktop_approval['code'] == second
    assert case.window.chat_launch is not None
