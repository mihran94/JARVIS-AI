"""Windows speech recognition through System.Speech with explicit microphone consent.

This adapter needs Windows and the optional `pythonnet` package. It uses the
Windows System.Speech recogniser; no cloud STT API is called. It has **not**
been executed in the Linux environment where it was written and must be
exercised on the owner's Windows machine before it is trusted.

The microphone is opened only after `voice.consent.VoiceConsent` has granted
permission, and `stop()` closes it.
"""
import sys
from pathlib import Path

from voice.consent import VoiceConsent
from voice.errors import VoiceUnavailable
WAKE_PHRASE = "Hey Jarvis"
ALTERNATE_WAKE_PHRASE = "Hi Jarvis"

#: System.Speech language identifiers for the languages JARVIS speaks.
SPEECH_LANGUAGES = {
    'en': 'en-US',
    'ta': 'ta-IN',
    'fr': 'fr-FR',
}
FRAMEWORK_SPEECH_ASSEMBLY = (
    'System.Speech, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35'
)


def load_system_speech():
    """Load Windows System.Speech, falling back to the official bundled DLL.

    The PyInstaller build includes the Microsoft NuGet netstandard2.0 binary
    because Windows Server build images may not have System.Speech installed.
    Never fetch code or assemblies at runtime.
    """
    import clr
    try:
        clr.AddReference('System.Speech')
        return
    except Exception:
        pass
    # On Windows the .NET Framework GAC can require the full assembly identity.
    try:
        clr.AddReference(FRAMEWORK_SPEECH_ASSEMBLY)
        return
    except Exception:
        pass
    # PyInstaller uses _MEIPASS for bundled data on Windows; avoid searching
    # arbitrary relative directories or trusting a DLL from the current cwd.
    base = getattr(sys, '_MEIPASS', None)
    if base is None:
        raise VoiceUnavailable(
            'System.Speech is not installed in this Windows runtime.'
        ) from None
    assembly = Path(base) / 'System.Speech.dll'
    if not assembly.is_file():
        raise VoiceUnavailable('The packaged System.Speech assembly is missing.')
    try:
        clr.AddReference(str(assembly.resolve()))
    except Exception:
        raise VoiceUnavailable(
            'The packaged System.Speech assembly could not be loaded.'
        ) from None


class WindowsSpeechRecognizer:
    """Offline speech recognition with the Windows recogniser."""

    def __init__(self, consent: VoiceConsent | None = None, language: str = 'en'):
        if sys.platform != 'win32':
            raise VoiceUnavailable('Windows speech recognition needs Windows.')
        self.allow_bare_wake = False
        try:
            load_system_speech()
            from System.Speech.Recognition import (  # noqa: F401 - imported for the side effect
                DictationGrammar, GrammarBuilder, SpeechRecognitionEngine,
            )
        except ImportError:
            raise VoiceUnavailable(
                'Install the optional pythonnet package to use Windows speech recognition.'
            ) from None
        except VoiceUnavailable:
            raise
        except Exception:
            raise VoiceUnavailable('Windows speech recognition could not be started.') from None
        self._consent = consent if consent is not None else VoiceConsent()
        self._language = language
        self._engine = None
        self._engine_kind = None
        self._level_listener = None
        self.microphone = None
        self._cancelled = lambda: False

    def set_cancel_check(self, check):
        self._cancelled = check

    def set_level_listener(self, listener):
        self._level_listener = listener

    def _emit_level(self, _engine, event):
        if self._level_listener is not None and self._consent.listening:
            self._level_listener(int(event.AudioLevel))

    def _culture(self):
        from System.Globalization import CultureInfo
        return CultureInfo(SPEECH_LANGUAGES.get(self._language, 'en-US'))

    def _build_engine(self, grammar_kind: str):
        from System.Speech.Recognition import (Choices, DictationGrammar, Grammar,
                                               GrammarBuilder, SpeechRecognitionEngine)
        # Windows requires a recognizer installed for the selected language.
        engine = None
        try:
            culture = self._culture()
            engine = SpeechRecognitionEngine(culture)
            if grammar_kind == 'wake':
                choices = Choices()
                choices.Add(WAKE_PHRASE)
                choices.Add(ALTERNATE_WAKE_PHRASE)
                if self.allow_bare_wake:
                    choices.Add('Jarvis')
                builder = GrammarBuilder()
                builder.Culture = culture
                builder.Append(choices)
                engine.LoadGrammar(Grammar(builder))
            else:
                engine.LoadGrammar(DictationGrammar())
            # Loading the grammar does not select the microphone.
            if self.microphone is None:
                engine.SetInputToDefaultAudioDevice()
            if self._level_listener is not None:
                try:
                    engine.AudioLevelUpdated += self._emit_level
                except (AttributeError, TypeError):
                    pass  # Meter availability must not prevent speech recognition.
            return engine
        except Exception:
            if engine is not None:
                try:
                    engine.Dispose()
                except Exception:
                    pass
            raise VoiceUnavailable(
                'Windows speech recognition needs a microphone and an '
                'installed recognizer for the selected language.'
            ) from None

    def _ensure_engine(self, grammar_kind: str):
        """Switch wake and dictation grammars without reusing the wrong one."""
        self._consent.require_listening()
        if self._engine is not None and self._engine_kind != grammar_kind:
            engine, self._engine = self._engine, None
            self._engine_kind = None
            engine.Dispose()
        if self._engine is None:
            self._engine = self._build_engine(grammar_kind)
            self._engine_kind = grammar_kind

    def _recognize(self, timeout_seconds: float):
        from System import TimeSpan
        seconds = max(0.1, min(float(timeout_seconds), 30.0))
        if self.microphone is not None:
            import numpy as np
            from System import Array, Byte
            from System.IO import MemoryStream
            from System.Speech.AudioFormat import AudioBitsPerSample, AudioChannel, SpeechAudioFormatInfo
            samples = self.microphone.utterance(seconds, self._consent, self._cancelled, self._level_listener)
            if samples is None or self._cancelled():
                return None
            self._consent.require_listening()
            pcm = (np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes()
            audio = MemoryStream(Array[Byte](pcm))
            try:
                fmt = SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono)
                self._engine.SetInputToAudioStream(audio, fmt)
                result = self._engine.Recognize(TimeSpan.FromSeconds(seconds))
                return result if self._consent.listening and not self._cancelled() else None
            finally:
                self._engine.SetInputToNull()
                audio.Dispose()
        # Recognize(TimeSpan) is the supported .NET API overload.
        return self._engine.Recognize(TimeSpan.FromSeconds(seconds))

    def recognize_once(self, timeout_seconds: float = 5.0) -> str:
        """Listen once and return the transcript.

        Raises `VoiceError` when the microphone is not allowed.
        """
        self._consent.require_listening()
        self._ensure_engine('dictation')
        result = self._recognize(timeout_seconds)
        if result is None:
            return ''
        return str(result.Text)

    def wait_for_wake_phrase(self, timeout_seconds: float = 5.0) -> tuple[str, str]:
        """Listen for the wake phrase. Returns the phrase and the instruction."""
        self._consent.require_listening()
        self._ensure_engine('wake')
        result = self._recognize(timeout_seconds)
        if result is None:
            return '', ''
        accepted = {WAKE_PHRASE.casefold(), ALTERNATE_WAKE_PHRASE.casefold()}
        if self.allow_bare_wake:
            accepted.add('jarvis')
        if (str(result.Text).strip().casefold() not in accepted
                or float(result.Confidence) < 0.80):
            return '', ''
        return WAKE_PHRASE, ''

    def stop(self) -> None:
        """Close the microphone and release the recogniser."""
        # Releasing a one-shot recognizer must NOT cancel the user's consent.
        # Only the explicit Stop/permission toggle in VoicePanel revokes it.
        engine, self._engine = self._engine, None
        self._engine_kind = None
        if engine is not None:
            try:
                engine.Dispose()
            except Exception:
                pass
