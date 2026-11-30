"""Final microphone turns may answer one exact Calculator review."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QObject, QStandardPaths, Signal

from automation.desktop_tasks import DesktopTask, VerifiedEdit
from desktop.app import Window
from desktop.voice_panel import VoiceWorker
from security.policy import ApprovalMode


COMMAND = "Jarvis, 17 times 23 calculate panni, ‘விடை’ன்னு போட்டு result-a Kanakku.txt-la save pannu"


@pytest.fixture
def window(tmp_path, monkeypatch, qt_application_session):
    value = Window(tmp_path)
    value.voice_panel.allow.setChecked(True)
    monkeypatch.setattr(value, 'start_worker', lambda *a, **kw: pytest.fail('Unexpected model request'))
    monkeypatch.setattr(QStandardPaths, 'writableLocation', lambda _: str(tmp_path))
    yield value
    value.voice_panel.worker = None
    value.close()
    value.deleteLater()
    qt_application_session.processEvents()


def local_turn(window, text):
    panel = window.voice_panel
    worker = VoiceWorker(panel.consent, lambda *_: None)
    panel.worker = worker
    panel.discard_recognition = False
    worker.transcript.connect(panel.on_transcript)
    worker.transcript.emit(text)
    return worker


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


@pytest.mark.parametrize('mode', ['local', 'live'])
def test_spoken_note_request_and_exact_approval_reach_verified_file(
        window, tmp_path, monkeypatch, mode):
    launches = []
    monkeypatch.setattr('desktop.app.launch_app', launches.append)
    monkeypatch.setattr('automation.calculator.foreground_calculator', lambda: object())
    monkeypatch.setattr('automation.calculator.calculate_in_window', lambda *a, **kw: '391')
    monkeypatch.setattr('desktop.app.target_is_foreground', lambda app: app == 'Notepad')

    def write_note(app, text, *, empty_only):
        assert (app, text, empty_only) == ('Notepad', 'விடை 391', True)
        return VerifiedEdit('Notepad contents verified')

    monkeypatch.setattr('desktop.app.type_into_target', write_note)
    if mode == 'local':
        turn = lambda text: local_turn(window, text)
    else:
        live, socket = live_session(window)
        turn = lambda text: live_turn(live, socket, text)

    turn(COMMAND)
    review = window.voice_desktop_approval
    assert review is not None
    assert review['pending'] is window.chat_launch
    assert review['digest'] == window.chat_launch[2].digest
    assert 'Kanakku.txt' in window.chat_approval_label.text()
    assert ' '.join(review['code']) in window.chat_approval_label.text()
    assert launches == [] and not (tmp_path / 'Kanakku.txt').exists()

    turn('Jarvis approve action ' + review['code'])
    assert window.chat_launch is None and window.voice_desktop_approval is None
    assert launches == ['Calculator']
    window.complete_desktop_task()
    window.complete_desktop_task()

    assert launches == ['Calculator', 'Notepad']
    assert (tmp_path / 'Kanakku.txt').read_text(encoding='utf-8') == 'விடை 391'
    assert any(row['kind'] == 'calculation_note' and row['status'] == 'verified'
               for row in window.store.tasks())
    assert any(item.kind == 'desktop_plan_approval' and item.outcome == 'allowed'
               for item in window.policy.decisions())


@pytest.mark.parametrize('mode', ['local', 'live'])
def test_spoken_calculations_still_require_review_in_automatic_mode(window, monkeypatch, mode):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    window.policy.set_mode(ApprovalMode.AUTOMATIC)
    if mode == 'local':
        local_turn(window, 'Calculator-la 17 times 23 calculate pannu')
    else:
        live, socket = live_session(window)
        live_turn(live, socket, 'Calculator-la 17 times 23 calculate pannu')
    assert window.chat_launch is not None
    assert window.voice_desktop_approval is not None
    assert window.policy.mode is ApprovalMode.AUTOMATIC
    launch.assert_not_called()


def test_generic_spoken_notepad_request_keeps_editable_draft(window):
    command = 'Notepad open panni ezhuthu நாளைக்கு promo video'
    local_turn(window, command)
    assert window.prompt.toPlainText() == '/suggest ' + command
    assert window.chat_launch is None and window.voice_desktop_approval is None


@pytest.mark.parametrize('origin', ['direct', 'panel_signal', 'worker_result'])
def test_arbitrary_text_and_worker_results_cannot_approve(window, monkeypatch, origin):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    window.queue_desktop_task('review', DesktopTask('Calculator', '17 * 23', True), voice_review=True)
    text = 'approve action ' + window.voice_desktop_approval['code']
    if origin == 'direct':
        window.on_voice_transcript(text)
    elif origin == 'panel_signal':
        window.voice_panel.utterance_detected.emit(text)
    else:
        class ResultWorker(QObject):
            result = Signal(str)
        worker = ResultWorker()
        worker.result.connect(window.on_voice_transcript)
        worker.result.emit(text)
    assert window.chat_launch is not None
    launch.assert_not_called()


def test_live_partial_reply_and_unbound_final_signal_cannot_approve(window, monkeypatch):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    live, socket = live_session(window)
    live_turn(live, socket, 'Calculator-la 17 times 23 calculate pannu')
    text = 'approve action ' + window.voice_desktop_approval['code']

    live_turn(live, socket, reply=text)
    live.turn_finished.emit(text, '')
    live_turn(live, socket, spoken=text, complete=False)
    assert window.chat_launch is not None
    launch.assert_not_called()
    live_turn(live, socket, spoken=' no do not do that')
    assert window.chat_launch is not None
    launch.assert_not_called()


def test_reconnected_socket_cannot_use_previous_voice_code(window, monkeypatch):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    live, old_socket = live_session(window)
    live_turn(live, old_socket, 'Calculator-la 17 times 23 calculate pannu')
    code = window.voice_desktop_approval['code']
    new_socket = SimpleNamespace(abort=Mock(), deleteLater=Mock())
    live.socket = new_socket
    live_turn(live, old_socket, 'approve action ' + code)
    assert window.chat_launch is not None
    live_turn(live, new_socket, 'approve action ' + code)
    assert window.voice_desktop_approval is None
    launch.assert_not_called()


def test_retired_local_recognizer_cannot_approve(window, monkeypatch):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    retired = local_turn(window, 'Calculator-la 17 times 23 calculate pannu')
    code = window.voice_desktop_approval['code']
    current = VoiceWorker(window.voice_panel.consent, lambda *_: None)
    window.voice_panel.worker = current
    retired.transcript.emit('approve action ' + code)
    assert window.chat_launch is not None
    launch.assert_not_called()


@pytest.mark.parametrize('phrase', [
    'Hey Jarvis approve action {code}?',
    'Hey Jarvis "approve action {code}"',
    'Do not say Hey Jarvis approve action {code}',
])
def test_wake_normalization_does_not_turn_unapproved_words_into_consent(window, monkeypatch, phrase):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    local_turn(window, 'Calculator-la 17 times 23 calculate pannu')
    review = window.voice_desktop_approval
    local_turn(window, phrase.format(code=review['code']))
    assert window.voice_desktop_approval is review
    launch.assert_not_called()


def test_readout_turn_emissions_remain_available_without_approval_authority(window, monkeypatch):
    launch = Mock()
    monkeypatch.setattr('desktop.app.launch_app', launch)
    live, socket = live_session(window)
    live_turn(live, socket, 'Calculator-la 17 times 23 calculate pannu')
    review = window.voice_desktop_approval
    text = 'approve action ' + review['code']
    live.readout = 'News readout'
    emitted = []
    live.turn_finished.connect(lambda spoken, reply: emitted.append((spoken, reply)))
    live.emit_finished_turn((text, ''), socket)
    assert emitted == [(text, '')]
    assert live.final_turn_socket is None
    assert window.voice_desktop_approval is review
    launch.assert_not_called()
