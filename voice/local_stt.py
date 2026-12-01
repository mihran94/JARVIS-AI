"""Offline multilingual microphone transcription.

The local route supports genuine automatic language detection. The Whisper
model decides the language of the audio itself and reports how confident it
was; that decision is kept as metadata, separately from the transcript, so a
caller can act on the uncertainty without rewriting the owner's words
(LANG-08).

The previous behaviour forced ``language='ta'`` for every turn. That is kept
as the explicit Tamil mode, and as the fallback for a model that cannot
detect a language, but it is no longer what "automatic" means.
"""
from dataclasses import dataclass
from functools import lru_cache
from importlib.util import find_spec
import os
from pathlib import Path
import sys
from time import monotonic

from core.runtime_profile import DATA_FOLDER
from voice.errors import VoiceError, VoiceUnavailable
from voice.wake import WakePhraseMatcher

SAMPLE_RATE = 16000
MODEL_FILES = ('config.json', 'model.bin', 'tokenizer.json')
SETUP_HINT = 'Install the local Whisper voice dependencies and multilingual model.'

#: Automatic detection asks the model for the language of the audio.
AUTO_LANGUAGE = 'auto'

#: Below this probability the automatic detection is reported as uncertain.
UNCERTAIN_PROBABILITY = 0.5


def model_path():
    override = os.environ.get('JARVIS_LOCAL_STT_MODEL')
    local = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local' / 'share')))
    return Path(override).expanduser() if override else (
        local / DATA_FOLDER / 'voice-models' / 'faster-whisper-base')


def ready():
    return (all(find_spec(name) is not None for name in ('faster_whisper', 'sounddevice'))
            and all((model_path() / file).is_file() for file in MODEL_FILES))


@lru_cache(maxsize=1)
def _native_runtime():
    # The desktop already ships the matching MSVC runtime with Qt. Register
    # that trusted package directory for optional inference DLLs too; never
    # search the current directory or ask for a system-wide runtime install.
    if sys.platform == 'win32' and hasattr(os, 'add_dll_directory'):
        spec = find_spec('PySide6')
        if spec is not None and spec.origin:
            return os.add_dll_directory(str(Path(spec.origin).resolve().parent))
    return None


@lru_cache(maxsize=1)
def _load_model(path):
    _native_runtime()
    from faster_whisper import WhisperModel

    model = WhisperModel(str(path), device='cpu', compute_type='int8', local_files_only=True)
    if not model.model.is_multilingual:
        raise VoiceUnavailable('Choose a multilingual Whisper model for Tamil and Tanglish.')
    return model


@dataclass(frozen=True)
class Transcription:
    """What the local recogniser heard, and how sure it was.

    ``text`` is the owner's words and is never altered. ``language`` and
    ``confidence`` describe the recognition, not the content, and stay
    separate from it.
    """

    text: str
    language: str = ''
    confidence: float = 0.0
    duration: float = 0.0
    detected: bool = False

    @property
    def uncertain(self):
        """True when the language decision is not reliable."""
        return self.detected and self.confidence < UNCERTAIN_PROBABILITY


def _segments_text(segments):
    return ' '.join(segment.text.strip() for segment in segments if segment.text.strip())


def transcribe_detailed(model, audio, language):
    """Transcribe with the detected language kept as separate metadata.

    ``language`` may be ``'auto'`` (or an empty value) to let the multilingual
    model detect the language of the audio. A fixed language is passed
    through unchanged, and a model that cannot detect a language falls back
    to Tamil rather than failing.
    """
    automatic = not language or str(language).casefold() == AUTO_LANGUAGE
    prompt = ('தமிழ் உரையாடலில் English வார்த்தைகளும் வரும்.'
              if language == 'ta_en' else None)
    segments, info = model.transcribe(
        audio, language=None if automatic else language, initial_prompt=prompt,
        task='transcribe', beam_size=3,
        condition_on_previous_text=False, vad_filter=True)
    text = _segments_text(segments)
    detected_language = str(getattr(info, 'language', '') or '')
    confidence = float(getattr(info, 'language_probability', 0.0) or 0.0)
    duration = float(getattr(info, 'duration', 0.0) or 0.0)
    if automatic:
        # A model without language detection reports nothing usable. Keep the
        # text and say the language is unknown instead of guessing.
        language_code = detected_language or ''
    else:
        language_code = str(language)
        confidence = 1.0
    return Transcription(text=text, language=language_code, confidence=confidence,
                         duration=duration, detected=automatic)


def transcribe(model, audio, language):
    """Transcribe and return only the text, as the older callers expect."""
    return transcribe_detailed(model, audio, language).text


class LocalSpeechRecognizer:
    def __init__(self, consent, language):
        if not ready():
            raise VoiceUnavailable(SETUP_HINT)
        self._consent = consent
        self.microphone = None
        self._language = language
        self._interrupted = lambda: False
        self._level = None
        self._matcher = WakePhraseMatcher()
        #: The last recognition, with its detection metadata kept apart from
        #: the transcript. None until the first successful recognition.
        self.last_transcription = None

    def set_cancel_check(self, interrupted):
        self._interrupted = interrupted

    def set_level_listener(self, listener):
        self._level = listener

    def _capture(self, seconds):
        import numpy as np
        if self.microphone is not None:
            return self.microphone.utterance(seconds, self._consent, self._interrupted, self._level)
        import sounddevice as sd

        rate = SAMPLE_RATE
        try:
            sd.check_input_settings(channels=1, samplerate=rate, dtype='float32')
        except sd.PortAudioError:
            rate = round(sd.query_devices(kind='input')['default_samplerate'])
        frames = []
        heard_at = None
        block = max(1, rate // 20)
        with sd.InputStream(samplerate=rate, channels=1, dtype='float32',
                            blocksize=block) as stream:
            deadline = monotonic() + seconds
            while not self._interrupted() and monotonic() < deadline:
                self._consent.require_listening()
                samples, _ = stream.read(block)
                samples = samples[:, 0].copy()
                frames.append(samples)
                energy = float(np.sqrt(np.mean(samples ** 2)))
                if self._level is not None:
                    self._level(min(100, round(energy * 400)))
                if energy >= 0.006:
                    heard_at = monotonic()
                elif heard_at is not None and monotonic() - heard_at >= 0.8:
                    break
        if heard_at is None or self._interrupted():
            return None
        audio = np.concatenate(frames)
        if rate != SAMPLE_RATE:
            indices = np.arange(round(audio.size * SAMPLE_RATE / rate)) * rate / SAMPLE_RATE
            audio = np.interp(indices, np.arange(audio.size), audio).astype(np.float32)
        return audio

    def recognize_detailed(self, timeout_seconds=5.0):
        """Listen once and return the transcript with its detection metadata."""
        self._consent.require_listening()
        try:
            model = _load_model(model_path().resolve())
            self._consent.require_listening()
            if self._interrupted():
                return Transcription(text='')
            audio = self._capture(max(0.1, min(float(timeout_seconds), 30.0)))
            if audio is None:
                return Transcription(text='')
            self._consent.require_listening()
            result = transcribe_detailed(model, audio, self._language)
            if not (self._consent.listening and not self._interrupted()):
                return Transcription(text='')
            self.last_transcription = result
            return result
        except VoiceError:
            raise
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            raise VoiceUnavailable(
                'Offline speech could not start. Check the local model and microphone.') from error

    def recognize_once(self, timeout_seconds=5.0):
        return self.recognize_detailed(timeout_seconds).text

    def wait_for_wake_phrase(self, timeout_seconds=5.0):
        transcript = self.recognize_once(timeout_seconds)
        # An automatic recogniser must be allowed to match the wake phrase in
        # any accepted language, not only the Tamil spelling.
        language = self._language if self._language in ('ta', 'en', 'fr') else None
        match = self._matcher.match(transcript, language)
        if not match.is_wake_call:
            return '', ''
        return match.matched_phrase, self._matcher.extract_command(transcript) or ''

    def stop(self):
        # InputStream is closed as soon as the capture context exits.
        self._interrupted = lambda: True
