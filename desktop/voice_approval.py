"""Exact spoken decision grammar; action identity and consent belong to the caller.

This module only parses a complete utterance. A parsed phrase is not itself
an approval, and it does not establish that text came from the owner's voice.

The supported languages are declared here, in one place, so the desktop can
show the owner exactly which words work:

    English   "approve action 1 2 3 4 5 6"
    Tamil     "அனுமதி action 1 2 3 4 5 6"
    French    "approuve action 1 2 3 4 5 6"

    English   "decline action 1 2 3 4 5 6"
    Tamil     "நிராகரி action 1 2 3 4 5 6"
    French    "refuse action 1 2 3 4 5 6"

    English   "review down" / "review up"
    Tamil     "விமர்சனம் கீழே" / "விமர்சனம் மேலே"
    French    "revue bas" / "revue haut"

A bare "yes", "okay" or "oui" is never an approval. Only the complete
utterance, with the exact six-digit code of the current review, is.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class VoiceDecision:
    approved: bool
    code: str


_ADDRESS = re.compile(
    r'^(?:(?:hey\s+)?jarvis(?:\s+m)?|ஜார்விஸ்(?:\s+எம்)?)'
    r'(?:\s*[,!:]\s*|\s+)', re.IGNORECASE)
_VERBS = {
    'approve': True,
    'approve pannu': True,
    'அனுமதி': True,
    'approuve': True,
    'approuver': True,
    'valide': True,
    'valider': True,
    'accepte': True,
    'accepter': True,
    'decline': False,
    'decline pannu': False,
    'நிராகரி': False,
    'refuse': False,
    'refuser': False,
    'rejette': False,
    'rejeter': False,
    'annule': False,
}
_PREFIX = re.compile(
    r'^(?P<verb>approve(?: pannu)?|decline(?: pannu)?|அனுமதி|நிராகரி|'
    r'approuve(?:r)?|valide(?:r)?|accepte(?:r)?|refuse(?:r)?|rejette(?:r)?|annule)'
    r' action(?= |$)')

#: The review paging words, per language.
_NAVIGATION = {
    'review down': 'down', 'review up': 'up',
    'page down': 'down', 'page up': 'up',
    'next review': 'down', 'previous review': 'up',
    'விமர்சனம் கீழே': 'down', 'விமர்சனம் மேலே': 'up',
    'அடுத்த விமர்சனம்': 'down', 'முந்தைய விமர்சனம்': 'up',
    'revue bas': 'down', 'revue haut': 'up',
    'page suivante': 'down', 'page précédente': 'up',
    'suivant': 'down', 'precedent': 'up', 'précédent': 'up',
}

_DIGITS = {str(value): str(value) for value in range(10)}
for vocabulary in (
        'zero one two three four five six seven eight nine',
        'பூஜ்யம் ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு ஏழு எட்டு ஒன்பது'):
    _DIGITS.update({word: str(value) for value, word in enumerate(vocabulary.split())})


def _utterance(text):
    if not isinstance(text, str) or not 1 <= len(text) <= 240:
        return ''
    # Do not join multiple lines or strip quotes into an executable command.
    if '\n' in text or '\r' in text:
        return ''
    value = ' '.join(text.casefold().split())
    value = _ADDRESS.sub('', value, count=1)
    # Recognizers commonly add a sentence-ending stop or exclamation mark.
    # A question mark, quotation, or other trailing content stays invalid.
    return value.removesuffix('.').removesuffix('!').rstrip()


def is_voice_decision_attempt(text):
    """Recognize an explicit decision prefix, including an invalid/missing code.

    The UI can refuse these attempts locally instead of treating them as a
    fresh provider request. This helper never authorizes an action.
    """
    return _PREFIX.match(_utterance(text)) is not None


def parse_voice_review_navigation(text):
    """Page a displayed review without deciding or changing its action."""
    return _NAVIGATION.get(_utterance(text))


def parse_voice_decision(text):
    """Return an exact approve/decline decision with a six-ASCII-digit code.

    The code must be six contiguous ASCII digits or six individual digit
    tokens (ASCII, English words, or Tamil words). Compound numbers such as
    "forty two" and extra instructions are intentionally unsupported.
    """
    value = _utterance(text)
    prefix = _PREFIX.match(value)
    if prefix is None:
        return None
    raw_code = value[prefix.end():].strip()
    if re.fullmatch(r'[0-9]{6}', raw_code):
        code = raw_code
    else:
        tokens = raw_code.split()
        if len(tokens) != 6 or any(token not in _DIGITS for token in tokens):
            return None
        code = ''.join(_DIGITS[token] for token in tokens)
    return VoiceDecision(_VERBS[prefix['verb']], code)


def supported_decision_words():
    """The exact words the owner may say, for the spoken guidance."""
    return {
        'approve': ('approve action', 'அனுமதி action', 'approuve action'),
        'decline': ('decline action', 'நிராகரி action', 'refuse action'),
        'navigate': ('review down', 'review up', 'விமர்சனம் கீழே',
                     'விமர்சனம் மேலே', 'revue bas', 'revue haut'),
    }
