"""Automatic conversation-language policy for JARVIS.

WHAT THIS IS
    The place that decides, for one completed user turn, which language the
    reply should be in. It replaces the old fixed "Tamil unless told
    otherwise" default with a real automatic policy:

    * the interface is always English (the policy never touches it),
    * the *conversation* language follows the owner, turn by turn,
    * a spoken "answer this in English" overrides that for this turn or
      permanently, and a spoken "back to automatic" restores it,
    * the *narration*, *caption*, *document* and *website* languages stay
      independent of the conversation language, so a Tamil conversation can
      still ask for an English narration and French captions.

WHY IT IS SEPARATE
    The rule has to be usable without Qt, without a provider key and without a
    microphone, because the same decision is needed by the text chat, the Live
    Voice session, the local recognizer, the offline speech worker and the
    task-result readout. Keeping it here means every one of those paths makes
    the same decision instead of each having its own idea.

WHAT THIS IS NOT
    * It does not translate anything. It only chooses the language of the
      next reply and describes that choice to the model.
    * It never touches user content. A Tamil transcript, a Tamil filename or
      a Tamil document stays exactly as the owner wrote it (LANG-02).
    * It never grants approval. A language decision is not an action.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

#: The conversation languages JARVIS can reply in.
AUTO = 'auto'
LANGUAGE_CODES = ('en', 'ta', 'fr')

#: The languages the owner can choose as the standing reply language.
#: Tanglish is Tamil written in Latin script, so it is a choice of its own.
SELECTABLE_LANGUAGES = ('auto', 'en', 'ta', 'tanglish', 'fr')

#: Interface language is fixed. It is never negotiated with the owner.
INTERFACE_LANGUAGE = 'en'

#: The language a reply is written in when nothing else is known.
FALLBACK_LANGUAGE = 'en'

#: How confident a detection has to be before it may replace the recent
#: confident context. A short ambiguous word must not flip the language.
CONFIDENCE_THRESHOLD = 0.6

#: A turn shorter than this (in letters) is treated as ambiguous unless a
#: script or an explicit phrase decided it.
AMBIGUOUS_LENGTH = 12

# ── Script and marker signals ────────────────────────────────────────────────

_TAMIL_SCRIPT = re.compile(r'[\u0B80-\u0BFF]')

#: Characters that only French uses in practice.
_FRENCH_CHARACTERS = re.compile(
    r'[àâäçéèêëîïôöùûüœæÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŒ]')

#: Whole words that are French function words. "la" alone is far too common
#: to be used, so it is not in this list.
_FRENCH_WORDS = frozenset({
    'le', 'les', 'des', 'une', 'des', 'du', 'de', 'et', 'est', 'sont',
    'pour', 'avec', 'dans', 'sur', 'nous', 'vous', 'je', 'tu', 'ils',
    'elles', 'bonjour', 'bonsoir', 'merci', 'comment', 'pourquoi', 'quel',
    'quelle', 'quels', 'quelles', 'faire', 'donne', 'ouvre', 'crée',
    'résume', 'traduis', 'svp', "s'il", 'plutôt', 'aussi', 'très',
})

#: Whole words that are English function words.
_ENGLISH_WORDS = frozenset({
    'the', 'and', 'is', 'are', 'was', 'were', 'to', 'of', 'in', 'on',
    'for', 'with', 'please', 'open', 'make', 'give', 'show', 'summarize',
    'translate', 'write', 'tell', 'answer', 'what', 'how', 'can', 'you',
    'hello', 'thanks', 'thank', 'close', 'search', 'find', 'create',
})

#: Romanised Tamil markers. They are strong evidence of Tanglish, but a
#: sentence full of them can still be ordinary English with a Tamil name.
_TANGLISH_WORDS = frozenset({
    'pannu', 'pannunga', 'pannunga', 'sollu', 'sollu', 'solla', 'sol',
    'epdi', 'enna', 'naan', 'naal', 'namakku', 'mudiyum', 'mudiyuma',
    'illai', 'illa', 'irukku', 'irukkenal', 'vanakkam', 'nikka', 'rendu',
    'kaanu', 'aanu', 'thaani', 'naalu', 'engal', 'namma', 'unna', 'appa',
    'thambi', 'machan', 'bro', 'la', 'nu', 'va', 'na', 'pan', 'kondu',
})

#: Whole words that only mean something in French when they are together.
_FRENCH_PHRASES = (
    's il vous plait', 's il vous plaît', 'il vous plait', 'il vous plaît',
)


def _words(text):
    return [word.strip('.,!?;:¡¿"\'()[]{}…—–-') for word in text.split()]


def _alpha_length(text):
    return sum(1 for char in text if char.isalpha())


@dataclass(frozen=True)
class Detection:
    """The result of looking at one completed user turn."""

    code: str
    confidence: float
    reason: str
    #: The script the turn was written in: 'tamil', 'latin' or ''.
    script: str = ''

    @property
    def confident(self):
        return self.code in LANGUAGE_CODES and self.confidence >= CONFIDENCE_THRESHOLD


def detect_language(text):
    """Look at one turn and say which language it is in.

    Returns a `Detection`. A `confident` detection may replace the recent
    context; anything else keeps it (LANG-04).
    """
    if not isinstance(text, str) or not text.strip():
        return Detection('', 0.0, 'empty turn')
    value = text.strip()
    lowered = value.casefold()

    # An explicit phrase beats every other signal.
    explicit = explicit_language_request(value)
    if explicit:
        return Detection(explicit, 0.99, 'explicit request')

    if _TAMIL_SCRIPT.search(value):
        # Tamil script is decisive. A Tamil sentence may contain English
        # words; the script still decides the reply language (LANG-03).
        return Detection('ta', 0.95, 'Tamil script', 'tamil')

    french_words = {word.casefold() for word in _words(value)} & _FRENCH_WORDS
    if _FRENCH_CHARACTERS.search(value) and french_words:
        return Detection('fr', 0.92, 'French characters and words')
    if french_words and any(phrase in lowered for phrase in _FRENCH_PHRASES):
        return Detection('fr', 0.9, 'French phrase')
    if french_words and len(french_words) >= 2:
        return Detection('fr', 0.72, 'French function words')

    tanglish = {word.casefold() for word in _words(value)} & _TANGLISH_WORDS
    english_words = {word.casefold() for word in _words(value)} & _ENGLISH_WORDS
    if tanglish and len(english_words) < 2:
        # Romanised Tamil. A couple of English words may sit in the same
        # sentence, but a sentence that is mostly English function words is
        # an English sentence that happens to name something in Tamil.
        return Detection('ta', 0.72 if len(tanglish) == 1 else 0.78,
                         'Romanised Tamil markers', 'latin')
    if english_words:
        return Detection('en', 0.72, 'English function words')

    if _alpha_length(value) < AMBIGUOUS_LENGTH:
        return Detection('', 0.0, 'short ambiguous turn')
    return Detection('', 0.0, 'no language signal')


# ── Explicit requests ────────────────────────────────────────────────────────

#: "Answer this in English" and its many spellings.
_OVERRIDE_MARKERS = {
    'en': (
        'in english', 'english please', 'answer in english', 'reply in english',
        'respond in english', 'speak in english', 'write in english',
        'english-la', 'english la', 'in eng', 'switch to english',
        'use english', 'give it in english', 'do it in english',
    ),
    'fr': (
        'in french', 'french please', 'answer in french', 'reply in french',
        'respond in french', 'speak in french', 'write in french',
        'french-la', 'french la', 'en francais', 'en français',
        'switch to french', 'use french', 'donne en francais', 'réponds en français',
    ),
    'ta': (
        'in tamil', 'tamil please', 'answer in tamil', 'reply in tamil',
        'respond in tamil', 'speak in tamil', 'write in tamil',
        'tamil-la', 'tamil la', 'தமிழ்ல', 'தமிழாக', 'switch to tamil',
        'use tamil', 'sollu in tamil', 'in tamil please',
    ),
}

#: "Go back to matching my language."
_AUTO_MARKERS = (
    'automatic', 'automatically', 'match my language', 'match my message',
    'same language as me', 'my usual language', 'default language',
    'back to normal', 'as usual', 'auto language', 'like before',
    'whatever language', 'same as before',
)

#: Words that make an override permanent rather than for this turn only.
_PERSISTENT_MARKERS = (
    'always', 'from now on', 'by default', 'permanently', 'going forward',
    'henceforth', 'in future', 'save this', 'remember this',
)


def _contains_marker(text, markers):
    lowered = f' {text.casefold()} '
    return any(f' {marker} ' in lowered or lowered.strip().endswith(marker)
               for marker in markers)


def explicit_language_request(text):
    """The language the owner explicitly asked for, or '' when they did not."""
    if not isinstance(text, str) or not text.strip():
        return ''
    for code, markers in _OVERRIDE_MARKERS.items():
        if _contains_marker(text, markers):
            return code
    return ''


def is_auto_request(text):
    """True when the owner asked to return to automatic matching."""
    if not isinstance(text, str) or not text.strip():
        return False
    return _contains_marker(text, _AUTO_MARKERS)


def override_scope(text):
    """'persistent', 'temporary' or '' for an explicit language request."""
    code = explicit_language_request(text)
    if not code:
        return ''
    if _contains_marker(text, _PERSISTENT_MARKERS):
        return 'persistent'
    return 'temporary'


# ── The policy ───────────────────────────────────────────────────────────────

@dataclass
class ResolvedLanguage:
    """The reply language chosen for one turn."""

    code: str
    mode: str
    source: str
    temporary: bool = False
    persistent: bool = False
    detection: Detection = field(default_factory=lambda: Detection('', 0.0, ''))

    @property
    def tanglish(self):
        """True when the turn was Tamil written in Latin script."""
        return self.code == 'tanglish' or (self.code == 'ta'
                                           and self.detection.script == 'latin')

    @property
    def automatic(self):
        return self.mode == AUTO


class ReplyLanguagePolicy:
    """Keeps the reply language and the explicit overrides.

    The policy is deliberately small and holds no Qt state, so the same
    object can be used by the chat window, the Live Voice session, the
    offline worker and the tests.
    """

    def __init__(self, mode=AUTO, *, recent=None):
        self.mode = mode if mode in SELECTABLE_LANGUAGES else AUTO
        self._override = None            # (code, scope)
        self._temporary = None           # code for the current turn only
        self._recent = list(recent or [])  # recent confident codes

    # -- reading the state ---------------------------------------------------

    @property
    def override(self):
        """The persistent override code, or ''."""
        return self._override[0] if self._override else ''

    @property
    def effective_mode(self):
        """What the interface should show: the override, else the mode."""
        return self.override or self.mode

    def recent_language(self):
        """The last confident language, or '' when there is none."""
        return self._recent[-1] if self._recent else ''

    # -- changing the state --------------------------------------------------

    def set_mode(self, mode):
        """Set the standing mode. A persistent override wins over it."""
        self.mode = mode if mode in SELECTABLE_LANGUAGES else AUTO
        return self.mode

    def set_override(self, code, *, persistent=False):
        """Apply an explicit override for this turn, or permanently."""
        if code not in LANGUAGE_CODES:
            raise ValueError('Choose English, Tamil or French.')
        if persistent:
            self._override = (code, 'persistent')
            self._temporary = None
        else:
            self._temporary = code
        return code

    def clear_override(self):
        """Return to automatic matching and forget any override."""
        self._override = None
        self._temporary = None
        return AUTO

    def restore_automatic(self):
        """The spoken "back to automatic" action."""
        self.mode = AUTO
        return self.clear_override()

    # -- resolving one turn --------------------------------------------------

    def resolve(self, text, *, default=None):
        """Choose the reply language for one completed user turn.

        Order: a temporary override, then a persistent override, then the
        explicit request inside the turn, then automatic detection with the
        recent confident context, then the fallback.
        """
        if self._temporary:
            code, self._temporary = self._temporary, None
            return ResolvedLanguage(code, self.effective_mode, 'temporary override',
                                    temporary=True)
        if self._override:
            code = self._override[0]
            return ResolvedLanguage(code, self.effective_mode, 'persistent override',
                                    persistent=True)

        if self.mode != AUTO:
            # The owner chose this language in Settings. That choice wins
            # over a phrase inside a turn, so a standing Tanglish session
            # is not switched to Tamil by an ordinary Tanglish sentence.
            # A spoken "answer this in English" is a separate override and
            # is handled above.
            return ResolvedLanguage(self.mode, self.mode, 'selected language')

        explicit = explicit_language_request(text)
        if explicit:
            scope = override_scope(text)
            if scope == 'persistent':
                self._override = (explicit, 'persistent')
            return ResolvedLanguage(explicit, self.effective_mode,
                                    'explicit request in turn',
                                    temporary=(scope != 'persistent'),
                                    persistent=(scope == 'persistent'))

        detection = detect_language(text)
        if detection.confident:
            self._remember(detection.code)
            return ResolvedLanguage(detection.code, AUTO, detection.reason,
                                    detection=detection)

        recent = self.recent_language()
        if recent:
            return ResolvedLanguage(recent, AUTO, 'kept recent language',
                                    detection=detection)
        fallback = default or FALLBACK_LANGUAGE
        return ResolvedLanguage(fallback, AUTO, 'fallback', detection=detection)

    def _remember(self, code):
        self._recent.append(code)
        if len(self._recent) > 8:
            self._recent = self._recent[-8:]

    # -- describing the decision to the model --------------------------------

    @staticmethod
    def instruction(code, *, tanglish=False):
        """The language instruction handed to the model for one reply."""
        if code == 'tanglish' or (code == 'ta' and tanglish):
            return ('Reply in natural Tamil written in Latin script (Tanglish), '
                    'the way the owner writes it. Keep app names, numbers and '
                    'technical terms in their original form.')
            return ('Reply in natural, conversational Tamil in Tamil script. Keep '
                    'app names, numbers and familiar English technical words exactly '
                    'as they are.')
        if code == 'fr':
            return ('Reply in natural French. Keep app names, numbers and technical '
                    'terms exactly as they are.')
        return ('Reply in English. Keep app names, numbers, filenames and technical '
                'terms exactly as they are.')


# ── Independent output languages (LANG-06) ──────────────────────────────────

#: The output channels that stay independent of the conversation language.
ARTIFACT_CHANNELS = ('narration', 'caption', 'document', 'website')

#: The channel that carries the "விடை 391" style calculation note.
CALCULATION_NOTE_LANGUAGE = 'ta'


@dataclass
class ArtifactLanguages:
    """The languages of the artifacts a task produces.

    Each channel is independent. A Tamil conversation may ask for an English
    narration and French captions while the interface stays English.
    """

    narration: str = ''
    caption: str = ''
    document: str = ''
    website: str = ''

    def resolved(self, conversation_language, **overrides):
        """Fill the unset channels from the conversation language."""
        values = {
            'narration': self.narration,
            'caption': self.caption,
            'document': self.document,
            'website': self.website,
        }
        for key, value in overrides.items():
            if key in values and value:
                values[key] = value
        return {
            key: (value or conversation_language or FALLBACK_LANGUAGE)
            for key, value in values.items()
        }


def artifact_instruction(languages, conversation_language):
    """Describe the requested output languages to the model."""
    resolved = ArtifactLanguages(**languages).resolved(conversation_language)
    parts = []
    for channel in ARTIFACT_CHANNELS:
        code = resolved[channel]
        if code == conversation_language:
            continue
        parts.append(f'{channel}: {ReplyLanguagePolicy.instruction(code)}')
    if not parts:
        return ''
    return ('Requested output languages. Each one is a separate requirement and '
            'does not change the language of the conversation itself. '
            + ' '.join(parts))


# ── Capability matrix (LANG-10) ─────────────────────────────────────────────

#: One row per language and capability. ``tested`` records what this source
#: tree actually exercises; ``status`` is the honest state of the runtime.
CAPABILITY_MATRIX = (
    {
        'capability': 'online_recognition',
        'language': 'ta',
        'backend': 'Gemini Live API (models/gemini-2.0-flash-live-001)',
        'model': 'models/gemini-2.0-flash-live-001',
        'supported': 'yes',
        'tested': 'no-live-credential',
        'limitations': 'Requires a configured Gemini API key and a real microphone.',
    },
    {
        'capability': 'online_recognition',
        'language': 'en',
        'backend': 'Gemini Live API (models/gemini-2.0-flash-live-001)',
        'model': 'models/gemini-2.0-flash-live-001',
        'supported': 'yes',
        'tested': 'no-live-credential',
        'limitations': 'Requires a configured Gemini API key and a real microphone.',
    },
    {
        'capability': 'online_recognition',
        'language': 'fr',
        'backend': 'Gemini Live API (models/gemini-2.0-flash-live-001)',
        'model': 'models/gemini-2.0-flash-live-001',
        'supported': 'yes',
        'tested': 'no-live-credential',
        'limitations': 'Requires a configured Gemini API key and a real microphone.',
    },
    {
        'capability': 'online_speech',
        'language': 'ta',
        'backend': 'Azure Speech',
        'model': 'ta-IN-SaraNeural',
        'supported': 'yes',
        'tested': 'no-live-credential',
        'limitations': 'Needs Azure Speech in the configured region.',
    },
    {
        'capability': 'online_speech',
        'language': 'en',
        'backend': 'Azure Speech',
        'model': 'en-US-JennyNeural',
        'supported': 'yes',
        'tested': 'no-live-credential',
        'limitations': 'Needs Azure Speech in the configured region.',
    },
    {
        'capability': 'online_speech',
        'language': 'fr',
        'backend': 'Azure Speech',
        'model': 'fr-FR-DeniseNeural',
        'supported': 'yes',
        'tested': 'no-live-credential',
        'limitations': 'Needs Azure Speech in the configured region.',
    },
    {
        'capability': 'offline_recognition',
        'language': 'ta',
        'backend': 'faster-whisper (local)',
        'model': 'faster-whisper-base (multilingual)',
        'supported': 'yes',
        'tested': 'unit-test-only',
        'limitations': 'Needs the optional local voice package and a downloaded '
                       'multilingual model. Automatic detection needs a multilingual '
                       'model; the Latin-only model cannot detect a language.',
    },
    {
        'capability': 'offline_recognition',
        'language': 'en',
        'backend': 'faster-whisper (local)',
        'model': 'faster-whisper-base (multilingual)',
        'supported': 'yes',
        'tested': 'unit-test-only',
        'limitations': 'Same optional local package and model as Tamil.',
    },
    {
        'capability': 'offline_recognition',
        'language': 'fr',
        'backend': 'faster-whisper (local)',
        'model': 'faster-whisper-base (multilingual)',
        'supported': 'yes',
        'tested': 'unit-test-only',
        'limitations': 'Same optional local package and model as Tamil.',
    },
    {
        'capability': 'offline_speech',
        'language': 'ta',
        'backend': 'Windows System.Speech',
        'model': 'System.Speech ta-IN',
        'supported': 'yes',
        'tested': 'not-run-windows-only',
        'limitations': 'Windows only, needs an installed ta-IN recognizer and voice.',
    },
    {
        'capability': 'offline_speech',
        'language': 'en',
        'backend': 'Windows System.Speech',
        'model': 'System.Speech en-US',
        'supported': 'yes',
        'tested': 'not-run-windows-only',
        'limitations': 'Windows only, needs an installed en-US recognizer and voice.',
    },
    {
        'capability': 'offline_speech',
        'language': 'fr',
        'backend': 'Windows System.Speech',
        'model': 'System.Speech fr-FR',
        'supported': 'yes',
        'tested': 'not-run-windows-only',
        'limitations': 'Windows only, needs an installed fr-FR recognizer and voice.',
    },
    {
        'capability': 'action_commands',
        'language': 'ta',
        'backend': 'voice.approval / voice.text_tools',
        'model': 'deterministic grammar',
        'supported': 'partial',
        'tested': 'unit-test-only',
        'limitations': 'Approve, decline, cancel and review paging are defined in '
                       'Tamil and English. Other action verbs are English only.',
    },
    {
        'capability': 'action_commands',
        'language': 'en',
        'backend': 'voice.approval / voice.text_tools',
        'model': 'deterministic grammar',
        'supported': 'yes',
        'tested': 'unit-test-only',
        'limitations': 'The complete action grammar lives here.',
    },
    {
        'capability': 'action_commands',
        'language': 'fr',
        'backend': 'voice.approval / voice.text_tools',
        'model': 'deterministic grammar',
        'supported': 'partial',
        'tested': 'unit-test-only',
        'limitations': 'Approve, decline and cancel are defined in French. Other '
                       'action verbs are English only.',
    },
)


def capability_rows():
    """The capability matrix as plain rows, for the review CSV."""
    return tuple(dict(row) for row in CAPABILITY_MATRIX)
