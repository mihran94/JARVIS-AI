"""Local fixed-vocabulary wake recognition; no cloud or dictation in standby."""
from contextlib import closing
from functools import lru_cache
from importlib.util import find_spec
import json
import os
from pathlib import Path
from time import monotonic

from core.runtime_profile import DATA_FOLDER
from voice.errors import VoiceUnavailable


def model_path():
    local = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local' / 'share')))
    return Path(os.environ.get('JARVIS_WAKE_MODEL', str(
        local / DATA_FOLDER / 'voice-models' / 'vosk-model-small-en-us-0.15')))


def ready():
    return (all(find_spec(name) is not None for name in ('vosk', 'sounddevice'))
            and (model_path() / 'am' / 'final.mdl').is_file()
            and (model_path() / 'conf' / 'model.conf').is_file())


@lru_cache(maxsize=1)
def load_model(path):
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    return Model(str(path))


WAKE_PHRASES = ("hey jarvis", "hi jarvis", "jarvis")


def wake_result(payload):
    """Only a complete, confident fixed wake phrase may summon JARVIS."""
    try:
        result = json.loads(payload)
        if result.get('text', '').strip().casefold() not in WAKE_PHRASES:
            return False
        words = result.get('result', [])
        return bool(words) and all(float(word.get('conf', 0)) >= .80 for word in words)
    except (ValueError, TypeError, AttributeError):
        return False


class LocalWakeRecognizer:
    def __init__(self, consent):
        if not ready():
            raise VoiceUnavailable('Set up the optional local wake model before enabling wake standby.')
        self.consent = consent
        self.cancelled = lambda: False
        self.stream = self.decoder = None
        self.block = 1600
        self.microphone = None

    def set_cancel_check(self, check):
        self.cancelled = check

    def wait_for_wake_phrase(self, timeout_seconds=5):
        from vosk import KaldiRecognizer
        self.consent.require_listening()
        if self.microphone is not None:
            import numpy as np
            if self.decoder is None:
                self.decoder = KaldiRecognizer(load_model(model_path().resolve()), 16000,
                                              json.dumps([*WAKE_PHRASES, "[unk]"]))
                self.decoder.SetWords(True)
            with closing(self.microphone.blocks(timeout_seconds, self.consent, self.cancelled)) as blocks:
                for samples in blocks:
                    self.consent.require_listening()
                    if self.cancelled():
                        break
                    pcm = (np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes()
                    if self.decoder.AcceptWaveform(pcm) and wake_result(self.decoder.Result()):
                        self.consent.require_listening()
                        if not self.cancelled():
                            return 'Hey Jarvis', ''
            return '', ''
        import sounddevice as sd
        if self.stream is None:
            model = load_model(model_path().resolve())
            if self.cancelled():
                return '', ''
            rate = round(sd.query_devices(kind='input')['default_samplerate'])
            self.block = max(1, rate // 10)
            self.decoder = KaldiRecognizer(model, rate, json.dumps([*WAKE_PHRASES, "[unk]"]))
            self.decoder.SetWords(True)
            self.consent.require_listening()
            self.stream = sd.RawInputStream(samplerate=rate, channels=1, dtype='int16',
                                            blocksize=self.block)
            self.stream.start()
        deadline = monotonic() + timeout_seconds
        while not self.cancelled() and monotonic() < deadline:
            self.consent.require_listening()
            data, _ = self.stream.read(self.block)
            self.consent.require_listening()
            if self.cancelled():
                return '', ''
            if self.decoder.AcceptWaveform(bytes(data)) and wake_result(self.decoder.Result()):
                if self.consent.listening and not self.cancelled():
                    return 'Hey Jarvis', ''
        return '', ''

    def stop(self):
        self.cancelled = lambda: True
        stream, self.stream = self.stream, None
        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()
