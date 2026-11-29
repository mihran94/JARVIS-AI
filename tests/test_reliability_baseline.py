"""Recovery and session-boundary regressions; no hardware/provider calls."""
import json
import os
import time
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtMultimedia import QAudioFormat
from PySide6.QtWidgets import QApplication, QPushButton

from core import coding_tasks
from core.store import Store
from desktop import camera, live_voice
from security.policy import Policy


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize('state', ['pending', 'running'])
def test_restart_keeps_interrupted_coding_task_explicitly_retryable(tmp_path, state):
    store = Store(tmp_path / 'history.sqlite3')
    task = coding_tasks.create(store, 'Improve greeting', 'OpenAI')
    coding_tasks.set_state(store, task, state)
    reopened = Store(tmp_path / 'history.sqlite3')
    recovered = coding_tasks.load(reopened, task.ident)
    assert recovered.state == 'interrupted'
    assert recovered.goal == task.goal and recovered.provider == task.provider
    assert [item.ident for item in coding_tasks.resumable(reopened)] == [task.ident]
    assert recovered.resumable
    assert not recovered.appliable
    # Reopening must not start or automatically approve the saved operation.
    assert reopened.tasks()[0]['status'] == 'interrupted'


@pytest.mark.parametrize('saved', ['not-hex', 'abc', 42, ['camera']])
def test_corrupt_camera_preference_does_not_prevent_startup(app, tmp_path, monkeypatch, saved):
    store = Store(tmp_path / 'history.sqlite3')
    store.set('camera:device', saved)
    monkeypatch.setattr(camera, 'QCamera', None)
    toggle = QPushButton()
    toggle.setCheckable(True)
    panel = camera.CameraPanel(store, Policy(), toggle)
    try:
        assert panel.choice.currentIndex() == 0
        assert not toggle.isChecked()
        assert store.get('camera:device') == saved
    finally:
        panel.close()
        panel.deleteLater()


class Socket(QObject):
    connected = Signal()
    disconnected = Signal()
    errorOccurred = Signal(object)
    textMessageReceived = Signal(str)
    binaryMessageReceived = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)

    def open(self, url):
        pass

    def abort(self):
        self.disconnected.emit()


class Audio(QObject):
    stateChanged = Signal(object)

    def __init__(self, *args):
        super().__init__()

    def setVolume(self, value):
        pass

    def setBufferSize(self, value):
        self.buffer_size = value

    def stop(self):
        pass

    def reset(self):
        pass


def test_late_packets_from_old_socket_cannot_stop_replacement_session(app, monkeypatch):
    monkeypatch.setattr(live_voice, 'QWebSocket', Socket)
    monkeypatch.setattr(live_voice, 'QAudioSource', Audio)
    monkeypatch.setattr(live_voice, 'QAudioSink', Audio)
    fmt = QAudioFormat()
    fmt.setSampleRate(24000)
    fmt.setChannelCount(1)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    device = SimpleNamespace(preferredFormat=lambda: fmt, isNull=lambda: False,
                             isFormatSupported=lambda value: True)
    monkeypatch.setattr(live_voice.AudioTest, 'pcm_format', lambda value: fmt)
    live = live_voice.LiveVoice()
    live.start('test-key', 'test', microphone=device, output_device=device)
    assert live.player.buffer_size == 12000
    old = live.socket
    live.stop()
    live.start('test-key', 'test', microphone=device, output_device=device)
    current = live.socket
    try:
        old.textMessageReceived.emit(json.dumps({'error': {'message': 'old session'}}))
        old.binaryMessageReceived.emit(b'{"error":{"message":"old binary"}}')
        assert live.socket is current and live.state == 'connecting'
    finally:
        live.stop()


def test_stop_during_speaker_reset_does_not_reopen_audio(app):
    live = live_voice.LiveVoice()
    live.socket = Socket()
    resets, starts = [], []

    class Speaker(Audio):
        def reset(self):
            resets.append(True)
            if len(resets) == 1:
                live.stop()

        def start(self):
            starts.append(True)
            return object()

    live.player = Speaker()
    live.output = object()
    live.set_state('speaking')
    live.interrupt()
    assert live.state == 'idle' and live.output is None
    assert starts == []


def test_completed_turn_callback_preserves_reentrant_next_turn(app):
    live = live_voice.LiveVoice()
    live.set_state('listening')
    live.transcript = ['first question', 'first reply']
    heard = []

    def next_turn(question, reply):
        heard.append((question, reply))
        live.transcript = ['next question', '']

    live.turn_finished.connect(next_turn)
    live.receive('{"serverContent":{"turnComplete":true}}')
    assert heard == [('first question', 'first reply')]
    assert live.transcript == ['next question', '']


def test_heard_callback_replacing_session_discards_rest_of_old_packet(app):
    live = live_voice.LiveVoice()
    live.socket = object()
    live.set_state('listening')
    replacement = object()

    def replace(text):
        live.socket = replacement
        live.transcript = ['new session', '']

    live.heard_changed.connect(replace)
    live.receive(json.dumps({'serverContent': {
        'inputTranscription': {'text': 'old input'},
        'outputTranscription': {'text': 'old reply'}, 'turnComplete': True,
    }}))
    assert live.socket is replacement
    assert live.transcript == ['new session', '']


def test_retry_after_restart_still_requires_new_approval(app, tmp_path, monkeypatch):
    from desktop.app import QMessageBox, Window

    store = Store(tmp_path / 'history.sqlite3')
    task = coding_tasks.create(store, 'Change the greeting', 'OpenAI')
    coding_tasks.set_state(store, task, 'running')
    window = Window(tmp_path)
    monkeypatch.setattr(QMessageBox, 'warning', staticmethod(lambda *args: None))
    called, approvals = [], []
    monkeypatch.setattr(window, 'run_improvement',
                        lambda *args, **kwargs: called.append((args, kwargs)))
    window.confirm = lambda action: approvals.append(action) or False
    try:
        window.retry_improvement()
        assert [action.kind for action in approvals] == ['retry_saved_improvement']
        assert called == []
        window.confirm = lambda action: True
        window.retry_improvement()
        assert len(called) == 1
        assert called[0][0][0] == task.goal
        assert called[0][1]['task'].ident == task.ident
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_window_defers_close_without_blocking_until_voice_worker_exits(app, tmp_path, monkeypatch):
    from desktop.app import Window

    window = Window(tmp_path)
    busy = [True]
    stopped, waited, cancelled = [], [], []
    window.voice_panel.worker = SimpleNamespace(isRunning=lambda: busy[0],
                                                isInterruptionRequested=lambda: True)
    monkeypatch.setattr(window, 'stop', lambda: stopped.append(True))
    monkeypatch.setattr(window.voice_panel, 'stop_voice', lambda: cancelled.append(True))
    monkeypatch.setattr(window.voice_panel, 'wait_for_workers', lambda: waited.append(True))
    try:
        window.show()
        app.processEvents()
        window.close()
        assert window.isVisible()
        assert window.close_when_done
        assert stopped == []
        assert cancelled == [True]
        assert window.policy.stopped
        assert waited == []
        busy[0] = False
        deadline = time.monotonic() + 2
        while window.isVisible() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert not window.isVisible()
        assert waited == [True]
        assert stopped == []
    finally:
        window.voice_panel.worker = None
        window.close()
        window.deleteLater()
        app.processEvents()

def test_explicit_exit_button_closes_even_when_normal_close_uses_tray(app, tmp_path, monkeypatch):
    from desktop.app import Window

    window = Window(tmp_path)
    hidden = []
    monkeypatch.setattr(window, 'keep_running_in_tray', lambda: True)
    window.background_controls = SimpleNamespace(tray=SimpleNamespace(isVisible=lambda: True),
                                                 hide=lambda: hidden.append(True))
    try:
        window.show()
        app.processEvents()
        button = next(b for b in window.findChildren(QPushButton) if b.text() == 'Exit JARVIS')
        button.click()
        assert window.exit_requested
        assert not window.isVisible()
        assert hidden == []
    finally:
        window.background_controls = None
        window.close()
        window.deleteLater()
        app.processEvents()


def test_browser_merge_preserves_saved_gemini_mode_and_reconnect_consent(app, tmp_path, monkeypatch):
    from desktop.app import Window

    Store(tmp_path / 'history.sqlite3').set('voice:auto_gemini', True)
    window = Window(tmp_path)
    started = []
    monkeypatch.setattr(window, 'toggle_live_voice', lambda: started.append(True))
    try:
        assert window.store.get('voice:auto_gemini') is True
        window.voice_panel.allow.setChecked(False)
        window.start_automatic_voice()
        assert started == []
        window.voice_panel.allow.setChecked(True)
        window.set_microphone_muted(False)
        assert started == [True]
        window.schedule_live_reconnect()
        assert window.live_reconnect_timer.isActive()
        assert window.live_reconnect_attempts == 1
        window.set_microphone_muted(True)
        assert not window.live_reconnect_timer.isActive()
        window.schedule_live_reconnect()
        assert not window.live_reconnect_timer.isActive()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_voice_retries_after_long_outage_and_routes_only_local_until_reconnected(app, tmp_path, monkeypatch):
    from desktop.app import Window
    window = Window(tmp_path)
    calls = []
    monkeypatch.setattr(window, 'start_worker', lambda *args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.setattr(window, 'start_offline_voice', lambda: None)
    try:
        window.store.set('voice:auto_gemini', True)
        window.store.set('voice:offline_fallback', True)
        window.voice_panel.allow.setChecked(True)
        window.chat_provider.setCurrentText('Gemini')
        window.store.set('chat_provider', 'Gemini')
        for _ in range(9):
            window.schedule_live_reconnect()
            assert window.live_reconnect_timer.isActive()
            assert window.live_reconnect_timer.interval() <= 60000
            window.live_reconnect_timer.stop()
        assert window.live_reconnect_attempts == 9
        assert window.live_network_unavailable
        window.send_chat_reply('ஒரு சின்ன இடைவேளை எடுக்கலாமா?')
        assert calls[-1][0][0] == 'Ollama'
        assert calls[-1][0][2] == ''
        assert window.chat_provider.currentText() == 'Gemini'
        assert window.store.get('chat_provider') == 'Gemini'
        window.on_live_voice_state('listening')
        assert not window.live_network_unavailable and window.live_reconnect_attempts == 0
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_offline_voice_uses_local_tamil_capture_and_stops_on_cloud_recovery(app, tmp_path, monkeypatch):
    from desktop.app import Window
    window = Window(tmp_path)
    heard = []
    monkeypatch.setattr('voice.local_stt.ready', lambda: True)
    monkeypatch.setattr(window.voice_panel, 'listen', lambda *args, **kwargs: heard.append((args, kwargs)))
    try:
        window.chat_provider.setCurrentText('Gemini')
        window.voice_panel.allow.setChecked(True)
        window.store.set('voice:offline_fallback', True)
        window.live_network_unavailable = True
        window.start_offline_voice()
        window.voice_rearm_timer.stop()
        window.rearm_local_voice()
        assert heard == [(('once',), {'timeout': 25.0, 'language': 'ta_en'})]
        assert window.local_voice_allowed()
        window.on_live_voice_state('listening')
        assert not window.offline_voice_session and not window.hands_free_voice.isChecked()
        window.set_microphone_muted(True)
        window.start_offline_voice()
        assert not window.offline_voice_session
    finally:
        window.voice_rearm_timer.stop()
        window.close()
        window.deleteLater()
        app.processEvents()
