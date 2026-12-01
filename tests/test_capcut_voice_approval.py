"""Final microphone turns review one CapCut action before asynchronous dispatch.

The real Qt signal chain, parser, card, policy and gateway run here. Native
CapCut, provider, microphone and media work are replaced at their boundaries;
the fake asynchronous workers never start threads or perform native input.
"""
from contextlib import contextmanager
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QStandardPaths, QTimer, Signal
from PySide6.QtWidgets import QFileDialog
from shiboken6 import isValid

from automation import capcut_export, capcut_visual
from desktop import app as desktop_app
from desktop import capcut_visual as visual_desktop
from desktop.app import Window
from desktop.voice_panel import VoiceWorker
from security.policy import ApprovalMode


VISUAL = 'Hey Jarvis, capcut visual trim this test clip to five seconds'
EXPORT = 'Hey Jarvis, export current capcut project as Sunday clip dot mp4 in videos'
TARGET = (42, 24)


class InertWorker(QObject):
    """Expose the actual worker signal contract without a native thread."""

    progress = Signal(str)
    result = Signal(str, str)
    finished = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.start_count = 0
        self.interrupted = False

    def start(self):
        self.start_count += 1

    def isRunning(self):
        return bool(self.start_count)

    def isInterruptionRequested(self):
        return self.interrupted

    def requestInterruption(self):
        self.interrupted = True


@pytest.fixture
def capcut(tmp_path, monkeypatch, qt_application_session):
    # Suppress unrelated startup discovery and global hotkey registration.
    # None of these are part of the reviewed speech-to-action path.
    for method in ('check_maintenance', 'refresh_voice_models',
                   'refresh_local_model_status', 'apply_hotkey'):
        monkeypatch.setattr(Window, method, lambda *args, **kwargs: None)
    window = Window(tmp_path)
    window.read_replies.setChecked(False)
    window.voice_panel.allow.setChecked(True)
    monkeypatch.setattr(window, 'get_key', lambda provider: 'test-key')
    monkeypatch.setattr(window, 'selected_model', lambda provider: 'test-model')
    # Replace this module's platform view only. Mutating sys.platform itself
    # would also change pathlib and unrelated Qt adapters on a Linux runner.
    monkeypatch.setattr(desktop_app, 'sys',
                        SimpleNamespace(**{**vars(sys), 'platform': 'win32'}))

    def unexpected(*args, **kwargs):
        pytest.fail('Unexpected microphone, modal, provider or native action')

    modal = Mock(side_effect=unexpected)
    monkeypatch.setattr(window, 'confirm', modal)
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', modal)
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', modal)
    monkeypatch.setattr(window, 'start_worker', unexpected)
    monkeypatch.setattr(window.voice_panel, 'listen', unexpected)
    monkeypatch.setattr(window.voice_panel, 'speak_response', unexpected)
    monkeypatch.setattr(desktop_app, 'launch_app', unexpected)
    monkeypatch.setattr(desktop_app, 'launch_editor', unexpected)
    monkeypatch.setattr(visual_desktop, 'stream_chat', unexpected)
    monkeypatch.setattr(desktop_app, 'media_tools', unexpected)
    monkeypatch.setattr(desktop_app, 'editor_executable',
                        lambda *args: tmp_path / 'CapCut.exe')

    videos, documents = tmp_path / 'Videos', tmp_path / 'Documents'
    videos.mkdir()
    documents.mkdir()
    real_location = QStandardPaths.writableLocation

    def location(kind):
        if kind == QStandardPaths.StandardLocation.MoviesLocation:
            return str(videos)
        if kind == QStandardPaths.StandardLocation.DocumentsLocation:
            return str(documents)
        return real_location(kind)

    monkeypatch.setattr(QStandardPaths, 'writableLocation', location)
    bound = Mock()
    activated = Mock()

    @contextmanager
    def native_ui(check):
        check()
        yield SimpleNamespace(bind_existing=bound, pid=TARGET[0], editor=TARGET[1])

    monkeypatch.setattr(capcut_export, '_capcut_ui', native_ui)
    monkeypatch.setattr(capcut_visual, 'CapCutSession',
                        lambda ui, check, target: SimpleNamespace(activate=activated))
    workers = []

    def visual_worker(goal, key, model, capture, check, allowed, target, parent):
        worker = InertWorker(parent)
        worker.kind = 'visual'
        worker.goal, worker.key, worker.model = goal, key, model
        worker.capture, worker.check, worker.allowed = capture, check, allowed
        worker.target = target
        workers.append(worker)
        return worker

    def export_worker(operation, parent):
        worker = InertWorker(parent)
        worker.kind, worker.operation = 'export', operation
        workers.append(worker)
        return worker

    monkeypatch.setattr(visual_desktop, 'CapCutVisualWorker', visual_worker)
    monkeypatch.setattr(desktop_app, 'VideoExportWorker', export_worker)

    def export(output, check, *, expected_target):
        check()
        assert expected_target == TARGET
        return output

    exporter = Mock(side_effect=export)
    monkeypatch.setattr(desktop_app, 'save_open_capcut_export', exporter)
    plan_result = Mock()
    monkeypatch.setattr(window.conversation_plan, 'result', plan_result)
    recognizers = []

    def local_turn(text):
        panel = window.voice_panel
        worker = VoiceWorker(panel.consent, unexpected)
        recognizers.append(worker)
        panel.worker = worker
        panel.discard_recognition = False
        worker.transcript.connect(panel.on_transcript)
        worker.transcript.emit(text)
        assert not worker.isRunning()

    live = socket = None

    def live_session():
        nonlocal live, socket
        if live is None:
            live = window.voice_session()
            socket = SimpleNamespace(abort=Mock(), deleteLater=Mock())
            live.socket = socket
            live.set_state('listening')
        return live, socket

    def live_turn(text='', *, reply='', complete=True):
        value, origin = live_session()
        content = {'turnComplete': complete}
        if text:
            content['inputTranscription'] = {'text': text}
        if reply:
            content['outputTranscription'] = {'text': reply}
        value.receive_from(origin, json.dumps({'serverContent': content}))

    def turn(mode, text):
        (local_turn if mode == 'local' else live_turn)(text)

    case = SimpleNamespace(
        window=window, workers=workers, videos=videos, documents=documents,
        bound=bound, activated=activated, exporter=exporter, modal=modal,
        plan_result=plan_result, local_turn=local_turn, live_turn=live_turn,
        live_session=live_session, turn=turn)
    try:
        yield case
        modal.assert_not_called()
    finally:
        window.voice_rearm_timer.stop()
        window.voice_approval_timer.stop()
        window.voice_panel.wake_timer.stop()
        # Complete the fake signal lifecycle before closing the real window.
        # No fake QThread can remain running or keep native teardown waiting.
        if window.worker is not None and window.worker in workers:
            current = window.worker
            current.result.emit('cancelled', 'Synthetic test cleanup')
            current.finished.emit()
        window.voice_panel.worker = None
        for worker in recognizers:
            if isValid(worker):
                worker.deleteLater()
                QCoreApplication.sendPostedEvents(worker, QEvent.Type.DeferredDelete)
        window.close()
        window.deleteLater()
        qt_application_session.processEvents()
        # No exec() loop runs here. Flush only this fixture's owned objects;
        # unrelated deferred objects may still need their own test teardown.
        if isValid(window):
            QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize('recognizer_already_deleted', [False, True])
def test_fixture_teardown_deletes_only_owned_objects(
        tmp_path, qt_application_session, recognizer_already_deleted):
    unrelated = QObject()
    unrelated_destroyed = Mock()
    unrelated.destroyed.connect(unrelated_destroyed)
    owned = []
    try:
        with pytest.MonkeyPatch.context() as patches:
            with contextmanager(capcut.__wrapped__)(
                    tmp_path, patches, qt_application_session) as case:
                case.local_turn(VISUAL)
                first = case.window.voice_panel.worker
                code = case.window.voice_desktop_approval['code']
                case.local_turn('decline action ' + code)
                second = case.window.voice_panel.worker
                owned = [case.window, first, second, *case.window.findChildren(QTimer)]
                if recognizer_already_deleted:
                    first.deleteLater()
                    QCoreApplication.sendPostedEvents(first, QEvent.Type.DeferredDelete)
                    assert not isValid(first)
                # Another fixture may retain an object whose virtual callbacks
                # require its own teardown. Our cleanup must not delete it.
                unrelated.deleteLater()
        assert isValid(unrelated)
        unrelated_destroyed.assert_not_called()
        assert all(not isValid(value) for value in owned)
    finally:
        if isValid(unrelated):
            QCoreApplication.sendPostedEvents(unrelated, QEvent.Type.DeferredDelete)


def review(case, mode, kind):
    case.turn(mode, VISUAL if kind == 'visual' else EXPORT)
    value = case.window.voice_desktop_approval
    assert value is not None
    assert value['pending'] is case.window.chat_launch
    assert value['action'] is case.window.chat_launch[2]
    assert value['digest'] == value['action'].digest
    assert value['digest']
    assert ' '.join(value['code']) in case.window.chat_approval_label.text()
    assert case.workers == []
    case.activated.assert_not_called()
    case.exporter.assert_not_called()
    return value


def assert_dispatched_and_running(case, kind):
    action_kind = 'capcut_visual_edit' if kind == 'visual' else 'Save CapCut export'
    worker_kind = 'capcut_visual' if kind == 'visual' else 'video_export'
    rows = case.window.store.tasks()
    assert [row['status'] for row in rows if row['kind'] == action_kind] == ['dispatched']
    assert [row['status'] for row in rows if row['kind'] == worker_kind] == ['running']
    assert not any(row['status'] in ('completed', 'verified') for row in rows)
    assert case.window.capcut_voice_context['worker'] is case.workers[0]
    assert case.window.capcut_voice_task_active()
    case.plan_result.assert_not_called()


@pytest.mark.parametrize('mode', ['local', 'live'])
def test_visual_final_turn_reviews_then_exact_code_dispatches_only_one_worker(capcut, mode):
    value = review(capcut, mode, 'visual')
    assert 'visible CapCut client-area images' in capcut.window.chat_approval_label.text()
    assert 'trim this test clip to five seconds' in capcut.window.chat_approval_label.text()

    phrase = 'Hey Jarvis approve action ' + ' '.join(value['code'])
    capcut.turn(mode, phrase)

    assert capcut.window.chat_launch is None
    assert capcut.window.voice_desktop_approval is None
    assert len(capcut.workers) == 1
    worker = capcut.workers[0]
    assert worker.kind == 'visual' and worker.start_count == 1
    assert worker.target == TARGET
    assert worker.goal == 'trim this test clip to five seconds'
    capcut.activated.assert_called_once_with()
    assert_dispatched_and_running(capcut, 'visual')
    capcut.turn(mode, phrase)
    assert capcut.workers == [worker] and worker.start_count == 1
    if mode == 'live':
        live, socket = capcut.live_session()
        assert live.active and live.socket is socket
        socket.abort.assert_not_called()


@pytest.mark.parametrize('mode', ['local', 'live'])
@pytest.mark.parametrize('phrase,folder,filename', [
    (EXPORT, 'videos', 'Sunday clip.mp4'),
    ('Jarvis capcut-la current project-a Test Clip.MP4-nu export pannu documents-la',
     'documents', 'Test Clip.MP4'),
])
def test_export_final_turn_reviews_canonical_path_then_delegates_to_bound_exporter(
        capcut, mode, phrase, folder, filename):
    capcut.turn(mode, phrase)
    window = capcut.window
    value = window.voice_desktop_approval
    output = (getattr(capcut, folder) / filename).resolve()
    assert value is not None and value['pending'] is window.chat_launch
    assert str(output) in window.chat_approval_label.text()
    assert not output.exists()
    assert capcut.workers == []
    capcut.exporter.assert_not_called()
    capcut.activated.assert_not_called()

    capcut.turn(mode, 'approve action ' + value['code'])

    assert len(capcut.workers) == 1
    worker = capcut.workers[0]
    assert worker.kind == 'export' and worker.start_count == 1
    assert_dispatched_and_running(capcut, 'export')
    # Explicitly drive only the worker's operation closure. The real exporter
    # boundary is mocked; there is no FFmpeg, file write, or native input.
    assert worker.operation(lambda: None) == output
    capcut.exporter.assert_called_once()
    args, kwargs = capcut.exporter.call_args
    assert args[0] == output and callable(args[1])
    assert kwargs == {'expected_target': TARGET}
    assert not output.exists()
    if mode == 'live':
        live, socket = capcut.live_session()
        assert live.active and live.socket is socket
        socket.abort.assert_not_called()


@pytest.mark.parametrize('mode', ['local', 'live'])
@pytest.mark.parametrize('kind', ['visual', 'export'])
def test_wrong_code_does_not_replace_review_and_exact_decline_never_dispatches(capcut, mode, kind):
    value = review(capcut, mode, kind)
    wrong = '000000' if value['code'] != '000000' else '000001'
    capcut.turn(mode, 'approve action ' + wrong)
    assert capcut.window.voice_desktop_approval is value
    assert capcut.window.chat_launch is value['pending']
    assert capcut.workers == []

    capcut.turn(mode, 'decline action ' + value['code'])

    assert capcut.window.voice_desktop_approval is None
    assert capcut.window.chat_launch is None
    assert capcut.workers == []
    capcut.activated.assert_not_called()
    capcut.exporter.assert_not_called()
    assert any(row['status'] == 'denied' for row in capcut.window.store.tasks())
    capcut.turn(mode, 'approve action ' + value['code'])
    assert capcut.workers == []


@pytest.mark.parametrize('mode', ['local', 'live'])
@pytest.mark.parametrize('kind', ['visual', 'export'])
@pytest.mark.parametrize('approval_mode', [ApprovalMode.AUTOMATIC, ApprovalMode.FULL])
def test_automatic_and_full_modes_still_require_exact_spoken_capcut_approval(
        capcut, mode, kind, approval_mode):
    capcut.window.policy.set_mode(approval_mode)
    value = review(capcut, mode, kind)
    assert capcut.window.policy.requires_confirmation(value['action'])
    assert capcut.window.policy.mode is approval_mode

    capcut.turn(mode, 'approve action ' + value['code'])

    assert len(capcut.workers) == 1
    assert capcut.workers[0].start_count == 1
    assert capcut.window.policy.mode is approval_mode
    assert_dispatched_and_running(capcut, kind)


def test_generic_capcut_launch_is_not_eligible_for_a_voice_code(capcut):
    window = capcut.window
    assert window.queue_chat_launch('open CapCut', 'CapCut')
    assert window.chat_launch[2].kind == 'launch_editor'
    assert window.arm_voice_desktop_approval('Open CapCut') == 'Open CapCut'
    assert window.voice_desktop_approval is None
    capcut.local_turn('approve action 123456')
    assert window.chat_launch is not None
    assert capcut.workers == []


def untrusted_turn(case, origin, text):
    if origin == 'direct':
        case.window.on_voice_transcript(text)
    elif origin == 'panel_signal':
        case.window.voice_panel.utterance_detected.emit(text)
    elif origin == 'worker_result':
        class OtherWorker(QObject):
            result = Signal(str)
        worker = OtherWorker()
        worker.result.connect(case.window.on_voice_transcript)
        worker.result.emit(text)
    elif origin == 'unbound_live_final':
        live, _ = case.live_session()
        live.turn_finished.emit(text, '')
    elif origin == 'live_reply':
        case.live_turn(reply=text)
    elif origin == 'live_partial':
        case.live_turn(text, complete=False)
    else:
        raise AssertionError(origin)


UNTRUSTED = ['direct', 'panel_signal', 'worker_result',
             'unbound_live_final', 'live_reply', 'live_partial']


@pytest.mark.parametrize('kind', ['visual', 'export'])
@pytest.mark.parametrize('origin', UNTRUSTED)
def test_partial_model_and_unbound_text_cannot_prepare_capcut_review(capcut, kind, origin):
    untrusted_turn(capcut, origin, VISUAL if kind == 'visual' else EXPORT)
    assert capcut.window.chat_launch is None
    assert capcut.window.voice_desktop_approval is None
    assert capcut.workers == []
    capcut.bound.assert_not_called()
    capcut.activated.assert_not_called()
    capcut.exporter.assert_not_called()


@pytest.mark.parametrize('kind', ['visual', 'export'])
@pytest.mark.parametrize('origin', UNTRUSTED)
def test_partial_model_and_unbound_text_cannot_approve_current_capcut_review(capcut, kind, origin):
    mode = 'live' if origin in {'unbound_live_final', 'live_reply', 'live_partial'} else 'local'
    value = review(capcut, mode, kind)
    untrusted_turn(capcut, origin, 'approve action ' + value['code'])
    assert capcut.window.voice_desktop_approval is value
    assert capcut.window.chat_launch is value['pending']
    assert capcut.workers == []
    capcut.activated.assert_not_called()
    capcut.exporter.assert_not_called()


@pytest.mark.parametrize('mode', ['local', 'live'])
@pytest.mark.parametrize('phase', ['pending', 'active'])
def test_capcut_review_and_active_worker_block_competing_action_routes(capcut, monkeypatch, mode, phase):
    value = review(capcut, mode, 'visual')
    if phase == 'active':
        capcut.turn(mode, 'approve action ' + value['code'])
    pending, worker = capcut.window.chat_launch, capcut.window.worker
    routes = []
    for name in ('route_interface_command', 'route_task', 'queue_chat_launch',
                 'prepare_spoken_calculation'):
        route = Mock(return_value=False)
        monkeypatch.setattr(capcut.window, name, route)
        routes.append(route)

    for text in ('open Calculator', 'take control',
                 'capcut visual split this clip',
                 'export current capcut project as Another.mp4',
                 'Calculator-la 17 times 23 calculate pannu'):
        capcut.turn(mode, text)

    assert capcut.window.chat_launch is pending
    assert capcut.window.worker is worker
    assert len(capcut.workers) == (1 if phase == 'active' else 0)
    for route in routes:
        route.assert_not_called()
    if phase == 'pending':
        assert capcut.window.voice_desktop_approval is value


@pytest.mark.parametrize('phrase', [
    'Hey Jarvis capcut visual trim the clip?',
    'Hey Jarvis "capcut visual trim the clip"',
    'Do not say Hey Jarvis capcut visual trim the clip',
    'Hey Jarvis export current capcut project as Sample.mp4?',
    'Hey Jarvis "export current capcut project as Sample.mp4"',
])
def test_raw_local_final_text_cannot_be_normalized_into_a_capcut_request(capcut, phrase):
    capcut.local_turn(phrase)
    assert capcut.window.chat_launch is None
    assert capcut.window.voice_desktop_approval is None
    assert capcut.workers == []
    capcut.activated.assert_not_called()
    capcut.exporter.assert_not_called()
