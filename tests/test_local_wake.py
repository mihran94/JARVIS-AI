import json
from types import SimpleNamespace
import sys

import pytest

from voice import local_wake
from voice.consent import VoiceConsent
from voice.errors import VoiceError


@pytest.mark.parametrize('text,confidence,accepted', [
    ('hey jarvis', .95, True), ('hi jarvis', .92, True), ('jarvis', .9, True),
    ('hi jarvis', .5, False), ('say hi jarvis', .99, False),
    ('jarvis', .4, False), ('someone mentioned jarvis', 1, False),
    ('[unk]', 1, False), ('background music', 1, False),
])
def test_only_complete_confident_wake_phrases_are_accepted(text, confidence, accepted):
    payload = json.dumps({'text': text, 'result': [{'word': text, 'conf': confidence}]})
    assert local_wake.wake_result(payload) is accepted


@pytest.mark.parametrize('payload', ['bad json', '{}', '[]', '{"text":"jarvis"}'])
def test_incomplete_decoder_results_do_not_wake(payload):
    assert not local_wake.wake_result(payload)


def test_local_wake_closes_capture_and_refuses_revoked_audio(monkeypatch):
    consent = VoiceConsent()
    consent.grant()
    events = []
    class Stream:
        def __init__(self, **kwargs):
            events.append('opened')
        def start(self): pass
        def read(self, count):
            consent.revoke()
            return bytes(count * 2), False
        def stop(self): events.append('stopped')
        def close(self): events.append('closed')
    class Decoder:
        def __init__(self, *args): pass
        def SetWords(self, value): pass
        def AcceptWaveform(self, data):
            pytest.fail('Revoked microphone input must not be processed')
    monkeypatch.setattr(local_wake, 'ready', lambda: True)
    monkeypatch.setattr(local_wake, 'load_model', lambda _: object())
    monkeypatch.setitem(sys.modules, 'sounddevice', SimpleNamespace(
        query_devices=lambda **_: {'default_samplerate': 16000}, RawInputStream=Stream))
    monkeypatch.setitem(sys.modules, 'vosk', SimpleNamespace(KaldiRecognizer=Decoder))
    listener = local_wake.LocalWakeRecognizer(consent)
    with pytest.raises(VoiceError):
        listener.wait_for_wake_phrase()
    listener.stop()
    assert events == ['opened', 'stopped', 'closed']
