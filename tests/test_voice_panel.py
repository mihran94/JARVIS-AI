"""The Voice page: the permission, the wake phrase and the adapters."""
import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication, QEvent

from desktop.voice_panel import VoicePanel
from voice.consent import VoiceConsent
from voice.errors import VoiceUnavailable, VoiceError
from voice.wake import WakePhraseMatcher


@pytest.fixture(scope='module')
def app():
    application = QApplication.instance() or QApplication([])
    yield application
    # Release native voice widgets while QApplication still exists. Leaving
    # queued QObject destruction to interpreter shutdown can fail on Windows.
    for widget in application.topLevelWidgets():
        if isinstance(widget, VoicePanel):
            widget.stop_voice()
            widget.wait_for_workers()
            widget.close()
            widget.deleteLater()
            QCoreApplication.sendPostedEvents(widget, QEvent.Type.DeferredDelete)
    application.processEvents()


@pytest.fixture()
def panel(app):
    voice = VoicePanel()
    yield voice
    voice.stop_voice()
    voice.wait_for_workers()
    voice.close()
    voice.deleteLater()
    QCoreApplication.sendPostedEvents(voice, QEvent.Type.DeferredDelete)


class FakeRecognizer:
    """A recogniser that says what the test wants it to say."""

    def __init__(self, transcript='', wake=('', ''), error=None):
        self.transcript = transcript
        self.wake = wake
        self.error = error
        self.stopped = False

    def recognize_once(self, timeout_seconds=5.0):
        if self.error:
            raise self.error
        return self.transcript

    def wait_for_wake_phrase(self, timeout_seconds=5.0):
        if self.error:
            raise self.error
        return self.wake

    def stop(self):
        self.stopped = True


def test_the_page_builds(panel):
    assert panel.allow.text() == 'Allow the microphone'
    assert panel.stop_button.text() == 'Stop voice'


def test_the_microphone_stays_closed_until_it_is_allowed(panel):
    assert panel.consent.granted is False
    assert panel.consent.listening is False
    assert 'has not been allowed' in panel.permission.text()


def test_allowing_the_microphone_is_shown_to_the_owner(panel):
    panel.allow.setChecked(True)
    assert panel.consent.granted is True
    assert panel.consent.listening is True
    assert 'allowed for the voice feature' in panel.permission.text()


def test_unchecking_the_box_withdraws_the_permission(panel):
    panel.allow.setChecked(True)
    panel.allow.setChecked(False)
    assert panel.consent.granted is False
    assert panel.consent.listening is False


def test_the_stop_control_closes_the_microphone(panel):
    panel.allow.setChecked(True)
    panel.stop_voice()
    assert panel.consent.stopped is True
    assert panel.consent.granted is False
    assert panel.consent.listening is False
    assert 'closed by the stop control' in panel.permission.text()


def test_resuming_does_not_silently_reopen_the_microphone(panel):
    panel.allow.setChecked(True)
    panel.stop_voice()
    panel.resume_voice()
    assert panel.consent.stopped is False
    assert panel.consent.granted is False
    assert panel.consent.listening is False


def test_listening_without_the_permission_is_refused(panel):
    panel.listen('once')
    assert 'Allow the microphone' in panel.transcript.toPlainText()


def test_the_wake_phrase_is_recognised_in_a_transcript(panel):
    panel.on_transcript('Hey Jarvis Blue, what is the weather')
    text = panel.transcript.toPlainText()
    assert 'Wake call' in text
    assert 'Command:' in text


def test_a_sentence_without_the_wake_phrase_is_not_a_wake_call(panel):
    panel.on_transcript('please open the settings')
    assert 'Not a wake call' in panel.transcript.toPlainText()


def test_the_wake_phrase_can_be_changed(panel):
    panel.phrase.setText('Computer Jarvis')
    assert panel.matcher.canonical_phrase == 'Computer Jarvis'
    panel.on_transcript('Computer Jarvis, run the tests')
    assert 'Wake call' in panel.transcript.toPlainText()


def test_the_adapters_are_not_reached_when_the_permission_is_missing(panel):
    called = []

    def factory(*args, **kwargs):
        called.append(args)
        return FakeRecognizer('never')

    panel._recognizer_factory = factory
    panel.listen('once')
    assert called == []


def test_a_recognised_transcript_is_shown(panel, app):
    panel.allow.setChecked(True)
    panel._recognizer_factory = lambda *a, **k: FakeRecognizer('the build is green')
    panel.listen('once')
    panel.worker.wait(4000)
    app.processEvents()
    assert 'the build is green' in panel.transcript.toPlainText()


def test_a_wake_call_is_shown_with_its_command(panel, app):
    panel.allow.setChecked(True)
    panel._recognizer_factory = lambda *a, **k: FakeRecognizer(wake=('Hey Jarvis', 'open the bridge'))
    panel.listen('wake')
    panel.worker.wait(4000)
    app.processEvents()
    text = panel.transcript.toPlainText()
    assert 'Wake call' in text
    assert 'open the bridge' in text


def test_an_unavailable_recogniser_is_reported_instead_of_crashing(panel, app):
    panel.allow.setChecked(True)

    def factory(*args, **kwargs):
        raise VoiceUnavailable('Windows speech recognition needs Windows.')

    panel._recognizer_factory = factory
    panel.listen('once')
    panel.worker.wait(4000)
    app.processEvents()
    assert 'needs Windows' in panel.transcript.toPlainText()


def test_a_failed_recognition_does_not_keep_the_audio(panel, app):
    panel.allow.setChecked(True)
    panel._recognizer_factory = lambda *a, **k: FakeRecognizer(error=VoiceError('the microphone is busy'))
    panel.listen('once')
    panel.worker.wait(4000)
    app.processEvents()
    assert 'busy' in panel.transcript.toPlainText()


def test_the_recogniser_is_closed_after_every_request(panel, app):
    panel.allow.setChecked(True)
    fake = FakeRecognizer('done')
    panel._recognizer_factory = lambda *a, **k: fake
    panel.listen('once')
    panel.worker.wait(4000)
    assert fake.stopped is True


def test_speaking_without_windows_is_reported(panel):
    def factory():
        raise VoiceUnavailable('Windows text to speech needs Windows.')

    panel._speaker_factory = factory
    panel.speak_text.setText('hello')
    panel.speak()
    panel.speaker_worker.wait(4000)
    QApplication.instance().processEvents()
    assert 'needs Windows' in panel.transcript.toPlainText()


def test_speaking_says_the_text(panel):
    said = []

    class Speaker:
        def speak(self, text, language=None, rate=None):
            said.append(text)

    panel._speaker_factory = Speaker
    panel.speak_text.setText('the build is green')
    panel.speak()
    panel.speaker_worker.wait(4000)
    QApplication.instance().processEvents()
    assert said == ['the build is green']


def test_speaking_nothing_does_nothing(panel):
    called = []
    panel._speaker_factory = lambda: called.append(1)
    panel.speak()
    assert called == []


def test_the_matcher_stays_the_same_object_for_the_default_phrase(panel):
    assert isinstance(panel.matcher, WakePhraseMatcher)
    assert panel.matcher.canonical_phrase


def test_a_fresh_panel_does_not_share_the_permission():
    first = VoicePanel()
    second = VoicePanel()
    first.allow.setChecked(True)
    assert second.consent.granted is False


def test_the_page_survives_a_stopped_voice_feature(app):
    panel = VoicePanel()
    panel.allow.setChecked(True)
    panel.stop_voice()
    panel.allow.setChecked(True)
    assert panel.consent.granted is False


def test_voice_once_forwards_a_reviewable_draft_only_when_allowed(panel):
    heard = []
    wake = []
    panel.utterance_detected.connect(heard.append)
    panel.wake_detected.connect(lambda transcript, command: wake.append(command))

    panel.on_transcript('check my Python project')
    panel.on_wake_call('Hey Jarvis', 'open calculator')
    assert heard == []
    assert wake == []

    panel.allow.setChecked(True)
    panel.on_transcript('check my Python project')
    assert heard == ['check my Python project']
    panel.on_transcript('Hey Jarvis, review this code')
    assert len(wake) == 1
    assert 'review this code' in wake[0]

    panel.stop_voice()
    panel.on_transcript('delete my documents')
    panel.on_wake_call('Hey Jarvis', 'delete my documents')
    assert heard == ['check my Python project']
    assert len(wake) == 1


def test_listen_once_can_be_reused_without_renewing_owner_consent(panel, app):
    panel.allow.setChecked(True)
    speech = []
    panel.utterance_detected.connect(speech.append)
    panel._recognizer_factory = lambda *a, **kw: FakeRecognizer('please review this Python module')
    panel.listen('once')
    panel.worker.wait(4000)
    app.processEvents()
    assert speech == ['please review this Python module']
    assert panel.consent.granted is True
    assert panel.consent.listening is True


def test_dialogue_hears_wake_then_dictated_request(panel, app):
    panel.allow.setChecked(True)
    heard = []
    panel.wake_detected.connect(lambda wake, command: heard.append((wake, command)))
    fake = FakeRecognizer(
        transcript='Help me write an email', wake=('Hey Jarvis', ''))
    panel._recognizer_factory = lambda *args: fake
    panel.listen('dialogue')
    panel.worker.wait(4000)
    app.processEvents()
    assert heard == [('Hey Jarvis', 'Help me write an email')]
    assert fake.stopped is True


def test_dialogue_fails_closed_if_mic_revoked_while_dictating(panel, app):
    panel.allow.setChecked(True)
    events = []
    panel.wake_detected.connect(lambda *args: events.append(args))

    class RevokedDuringDictation(FakeRecognizer):
        def recognize_once(self, timeout_seconds=5.0):
            panel.consent.revoke()
            return 'delete my files'

    panel._recognizer_factory = lambda *args: RevokedDuringDictation(
        wake=('Hey Jarvis', ''))
    panel.listen('dialogue')
    panel.worker.wait(4000)
    app.processEvents()
    assert events == []
    assert not panel.consent.listening


def test_speech_output_runs_outside_qt_main_thread(panel, app):
    import threading
    main_thread = threading.get_ident()
    playback_threads = []

    class Speaker:
        def speak_interruptibly(self, text, should_stop):
            playback_threads.append((threading.get_ident(), text, should_stop()))

    panel._speaker_factory = Speaker
    panel.speak_response('Hello from JARVIS')
    assert panel.speaker_worker is not None
    panel.speaker_worker.wait(4000)
    app.processEvents()
    assert playback_threads == [(playback_threads[0][0], 'Hello from JARVIS', False)]
    assert playback_threads[0][0] != main_thread


def test_speech_worker_failure_is_reported_without_crashing(panel, app):
    def factory():
        raise VoiceUnavailable('No compatible voice installed')

    panel._speaker_factory = factory
    panel.speak_response('Testing the audio')
    panel.speaker_worker.wait(4000)
    app.processEvents()
    assert 'No compatible voice installed' in panel.transcript.toPlainText()


def test_the_voice_can_be_muted(panel):
    panel.allow.setChecked(True)
    panel.mute_button.setChecked(True)
    assert panel.muted is True
    assert panel.mute_button.text() == 'Unmute replies'
    assert not panel.speak_button.isEnabled()
    assert panel.consent.granted is True


def test_a_muted_voice_says_nothing(panel):
    said = []

    class Speaker:
        def speak(self, text, language=None, rate=None):
            said.append(text)

    panel._speaker_factory = Speaker
    panel.speak_text.setText('hello')
    panel.mute_button.setChecked(True)
    panel.speak()
    assert said == []
    assert 'muted' in panel.transcript.toPlainText()


def test_unmuting_brings_the_voice_back(panel):
    panel.mute_button.setChecked(True)
    panel.mute_button.setChecked(False)
    assert panel.muted is False
    assert panel.speak_button.isEnabled()


def test_the_privacy_line_says_when_the_microphone_is_closed(panel):
    assert 'closed' in panel.privacy.text()


def test_the_privacy_line_follows_the_stop(panel):
    panel.allow.setChecked(True)
    panel.stop_voice()
    assert 'Stopped' in panel.privacy.text()


def test_settings_audio_test_requires_permission_and_discards_samples(tmp_path, monkeypatch):
    from array import array
    from types import SimpleNamespace

    from desktop.app import Window

    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    panel = window.audio_test
    monkeypatch.setattr('desktop.audio_test.QMediaDevices', None)
    panel.refresh_devices()
    panel.test_microphone()
    assert 'unavailable' in panel.devices.text()
    assert 'unavailable' in panel.status.text()
    monkeypatch.setattr('desktop.audio_test.QMediaDevices', object())
    monkeypatch.setattr('desktop.audio_test.QAudio',
                        SimpleNamespace(Error=SimpleNamespace(NoError=0)))
    try:
        panel.test_microphone()
        assert 'Allow the microphone' in panel.status.text()
        assert panel.mode is None

        window.voice_panel.allow.setChecked(True)
        monkeypatch.setattr(panel, 'pcm_format', lambda _device: object())
        assert panel.begin('microphone', SimpleNamespace(isNull=lambda: False), 5)
        samples = array('h', [0, -8192, 16384]).tobytes()
        stopped = []
        panel.buffer = SimpleNamespace(readAll=lambda: samples)
        panel.stream = SimpleNamespace(error=lambda: 0,
                                       stop=lambda: stopped.append(True),
                                       deleteLater=lambda: None)
        panel.poll()
        assert panel.level.value() == 50
        window.voice_panel.allow.setChecked(False)
        assert stopped == [True]
        assert not window.voice_panel.audio_test_active
        assert panel.buffer is None
        assert panel.mode is None
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_settings_speaker_test_plays_a_local_tone_and_releases_buffer(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from desktop.app import Window

    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    panel = window.audio_test
    fmt = SimpleNamespace(sampleRate=lambda: 8000, channelCount=lambda: 1)
    monkeypatch.setattr(panel, 'pcm_format', lambda _device: fmt)
    monkeypatch.setattr('desktop.audio_test.QMediaDevices', SimpleNamespace(
        defaultAudioOutput=lambda: SimpleNamespace(isNull=lambda: False)))
    monkeypatch.setattr('desktop.audio_test.QAudio', SimpleNamespace(
        Error=SimpleNamespace(NoError=0), State=SimpleNamespace(IdleState=1)))
    played = []
    monkeypatch.setattr('desktop.audio_test.QAudioSink', lambda *_: SimpleNamespace(
        start=lambda source: played.append(bytes(source.readAll())),
        error=lambda: 0, state=lambda: 1,
        stop=lambda: None, deleteLater=lambda: None))
    try:
        panel.test_speaker()
        assert len(played) == 1 and len(played[0]) == 8000 and any(played[0])
        panel.poll()
        assert 'If you heard it' in panel.status.text()
        assert panel.buffer is None
        assert not window.voice_panel.audio_test_active
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_native_standby_closes_gate_before_cue_and_command(monkeypatch):
    from desktop import voice_panel
    from voice.consent import VoiceConsent
    consent = VoiceConsent()
    consent.grant()
    events = []
    gate = FakeRecognizer(wake=('Hey Jarvis', ''))
    command = FakeRecognizer(transcript='என்ன நேரம்?')
    monkeypatch.setattr(gate, 'stop', lambda: events.append('gate closed'))
    monkeypatch.setattr(voice_panel, 'WindowsSpeechRecognizer', lambda *_: gate)
    monkeypatch.setattr(voice_panel, 'acknowledge_wake', lambda stop: events.append('cue'))
    def factory(*_):
        events.append('command opened')
        return command
    monkeypatch.setattr(voice_panel, 'default_recognizer_factory', factory)
    worker = voice_panel.VoiceWorker(consent, factory, mode='continuous', language='ta_en')
    endpoint = object()
    worker.microphone = endpoint
    worker.wake_started.connect(lambda: events.append('hologram'))
    worker.wake_call.connect(lambda _, text: events.append(text))
    worker.run()
    assert events == ['hologram', 'gate closed', 'cue', 'command opened', 'என்ன நேரம்?']
    assert gate.microphone is command.microphone is endpoint


def test_wake_only_standby_never_opens_dictation_or_local_speech(monkeypatch):
    from desktop import voice_panel
    monkeypatch.setattr('voice.local_wake.ready', lambda: False)
    consent = VoiceConsent()
    consent.grant()
    gate = FakeRecognizer(wake=('Hey Jarvis', 'discard this unrequested dictation'))
    monkeypatch.setattr(voice_panel, 'WindowsSpeechRecognizer', lambda *_: gate)
    def forbidden(*_):
        pytest.fail('Wake standby must not start dictation or a second voice')
    monkeypatch.setattr(voice_panel, 'default_recognizer_factory', forbidden)
    monkeypatch.setattr(voice_panel, 'acknowledge_wake', forbidden)
    worker = voice_panel.VoiceWorker(consent, forbidden, mode='wake_only', language='ta_en')
    calls = []
    worker.wake_call.connect(lambda *args: calls.append(args))
    worker.run()
    assert calls == [('Hey Jarvis', '')]
    assert gate.stopped


def test_saved_microphone_never_falls_back_when_disconnected(monkeypatch):
    from types import SimpleNamespace
    from desktop import audio_test
    selected = SimpleNamespace(id=lambda: b'selected')
    default = SimpleNamespace(id=lambda: b'other')
    connected = [selected, default]
    null = SimpleNamespace(isNull=lambda: True)
    monkeypatch.setattr(audio_test, 'QMediaDevices', SimpleNamespace(
        audioInputs=lambda: connected, defaultAudioInput=lambda: default))
    monkeypatch.setattr(audio_test, 'QAudioDevice', lambda: null)
    settings = SimpleNamespace(saved_device_id=lambda _: b'selected'.hex())
    assert audio_test.AudioTest.audio_device(settings, 'microphone') is selected
    connected.remove(selected)
    assert audio_test.AudioTest.audio_device(settings, 'microphone') is null
    connected.append(selected)
    assert audio_test.AudioTest.audio_device(settings, 'microphone') is selected
    settings.saved_device_id = lambda _: ''
    assert audio_test.AudioTest.audio_device(settings, 'microphone') is default


def test_selected_microphone_capture_refuses_missing_endpoint_and_closes_exact_source(monkeypatch):
    import numpy as np
    from types import SimpleNamespace
    from PySide6 import QtMultimedia as multimedia
    from voice.consent import VoiceConsent
    from voice.errors import VoiceUnavailable
    from voice.qt_input import SelectedMicrophone

    fmt = multimedia.QAudioFormat()
    fmt.setSampleRate(16000)
    fmt.setChannelCount(2)
    fmt.setSampleFormat(multimedia.QAudioFormat.SampleFormat.Int16)
    picked = SimpleNamespace(id=lambda: b'selected', isNull=lambda: False,
                             preferredFormat=lambda: fmt)
    other = SimpleNamespace(id=lambda: b'other')
    events = []
    exposed = [other]
    monkeypatch.setattr(multimedia, 'QMediaDevices', SimpleNamespace(audioInputs=lambda: exposed))
    data = np.tile(np.array([0, 16384], dtype='<i2'), 800).tobytes()
    stream = SimpleNamespace(bytesAvailable=lambda: len(data), read=lambda _: data)

    def source(device, form):
        assert device is picked and form is fmt
        events.append('open')
        return SimpleNamespace(start=lambda: stream,
                               error=lambda: multimedia.QAudio.Error.NoError,
                               stop=lambda: events.append('close'))
    monkeypatch.setattr(multimedia, 'QAudioSource', source)
    consent = VoiceConsent()
    consent.grant()
    mic = SelectedMicrophone(picked)
    with pytest.raises(VoiceUnavailable, match='disconnected'):
        next(mic.blocks(1, consent, lambda: False))
    assert events == []
    exposed.append(picked)
    from contextlib import closing
    with closing(mic.blocks(1, consent, lambda: False)) as capture:
        np.testing.assert_allclose(next(capture), np.full(800, 0.25))
    assert events == ['open', 'close']

def test_interrupt_reply_requests_worker_stop_without_revoking_consent(panel, monkeypatch):
    from types import SimpleNamespace
    calls = []
    panel.allow.setChecked(True)
    panel.pending_speech = 'Queued'
    panel.pending_sample = 'en'
    panel.pending_local_only = True
    panel.pending_language = 'ta'
    worker = SimpleNamespace(
        isRunning=lambda: True, requestInterruption=lambda: calls.append('stop'))
    with monkeypatch.context() as patch:
        patch.setattr(panel, 'speaker_worker', worker)
        assert panel.interrupt_speech() is True
        assert calls == ['stop']
        assert panel.pending_speech == ''
        assert panel.pending_sample is None
        assert panel.pending_language is None
        assert not panel.pending_local_only
        assert panel.consent.granted and not panel.consent.stopped
        assert not panel.muted
    assert panel.interrupt_speech() is False
