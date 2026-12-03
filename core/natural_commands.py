"""Natural voice commands in English, Tamil and Tanglish.

WHAT THIS IS
    The part of the grammar a person actually speaks: the subject may
    come before or after the time, politeness may be wrapped around the
    whole thing, and the time may be "tomorrow at 9", "நாளை காலை 9 மணிக்கு"
    or "naalai 9 la".

WHAT THIS IS NOT
    * It never executes anything. It returns slots; the caller reviews them.
    * It never guesses a missing subject. An empty subject is a request to
      ask the owner, not a guess about what they meant.
    * It never reads a number that is not part of a time as a time.
    * It never treats an English sentence without a verb as a reminder.
"""
from __future__ import annotations

import re

from core import time_words

#: Wrappers a person puts around a request, in the three languages.
POLITENESS = (
    'jarvis', 'hey jarvis', 'ok jarvis', 'please', 'pls', 'plz', 'can you', 'could you',
    'would you', 'kindly', 'i want you to', 'you have to', 'i need you to',
    'தயவுசெய்து', 'தயவுசெய்து செய்',
)

#: The verbs that ask for a reminder.
REMINDER_VERBS = ('remind me', 'remind', 'நினைவூட்டு', 'நினைவூட்ட',
                  'nyabagam pannu', 'nyabagam pannunga', 'enakku sollunga')

#: The verbs that ask for a wake alarm.
WAKE_VERBS = ('wake me up', 'wake me', 'wake up', 'alarm', 'அலாரம்',
              'என்னை எழுப்பு', 'எழுப்பு', 'eazhutha', 'wake up ')

#: The verbs that ask for a task to be added.
TASK_VERBS = ('add task', 'add a task', 'add new task', 'add a new task', 'create task',
              'task add pannu', 'புதிய பணி சேர்', 'பணி சேர்')

#: Words that join a time to the rest of the sentence.
_CONNECTOR = re.compile(
    r'(?<![\w])(at|on|by|around|for|due|la|க்கு|இல்|நாளுக்காக)(?![\w])', re.IGNORECASE)

#: Words that only say what to do, and carry no subject of their own.
_LEADING_FILLER = (
    'to', 'about', 'regarding', 'that i should', 'that i have to', 'that i need to',
    'பற்றி', 'குறித்து', 'எழுத்தி', 'பண்ண', 'ku', 'pannunga', 'pannu', 'solunga',
    'venum', 'eppo', 'kolusu',
)

#: Words that end a phrase without naming anything.
_TRAILING_FILLER = (
    'பண்ண', 'எழுத்து', 'பண்ணு', 'pannunga', 'pannu', 'solunga', 'venum', 'eppo',
    'kolusu', 'ku', 'sollu',
)

#: The markers that introduce the subject line of an email draft.
_SUBJECT_MARKERS = ('with subject', 'subject', 'sub', 'விஷயம்', 'தலைப்பு', 'subjectu')

#: The markers that introduce the body of an email draft.
_BODY_MARKERS = ('with body', 'body', 'saying', 'message', 'text', 'content',
                 'கூறு', 'சொல்', 'உரை', 'bodytext')


def strip_politeness(text: str) -> str:
    """The request without the words that only wrap it."""
    if not isinstance(text, str):
        return ''
    value = text.strip()
    changed = True
    while changed:
        changed = False
        lowered = value.casefold()
        for word in POLITENESS:
            if lowered.startswith(word + ' '):
                value = value[len(word):].strip()
                changed = True
                break
            if lowered == word:
                return ''
    return value.strip(' ,.!')


def strip_prefix(text: str, prefixes) -> str:
    """The request without the verb that named what it wanted."""
    value = (text or '').strip()
    lowered = value.casefold()
    for word in sorted(prefixes, key=len, reverse=True):
        if lowered.startswith(word + ' '):
            return value[len(word):].strip()
        if lowered == word:
            return ''
    return value


def _merged(spans):
    """Overlapping spans, as one span each."""
    ordered = sorted(spans)
    result = []
    for start, end in ordered:
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], end))
        else:
            result.append((start, end))
    return result


def strip_time(text: str):
    """The text without its time, and the time it named.

    The result is ``(remaining, found)`` where ``found`` is the
    ``core.time_words.find_when`` result, or None when the text named no
    time at all.
    """
    if not isinstance(text, str) or not text.strip():
        return (text or '', None)
    found = time_words.find_when(text)
    if not found:
        return (text, None)
    grown = []
    for start, end in _merged(time_words.spans(text)):
        before = text[:start]
        after = text[end:]
        stripped = before.rstrip()
        match = _CONNECTOR.search(stripped)
        if match and match.end() == len(stripped):
            start = match.start()
        match = _CONNECTOR.match(after)
        if match:
            end = end + match.end()
        grown.append((start, end))
    pieces = []
    cursor = 0
    for start, end in grown:
        pieces.append(text[cursor:start])
        cursor = end
    pieces.append(text[cursor:])
    remaining = re.sub(r'\s+', ' ', ' '.join(pieces)).strip()
    return (remaining, found)


def clean_subject(text: str) -> str:
    """The subject of a request, without the words that only frame it."""
    value = re.sub(r'\s+', ' ', (text or '')).strip()
    changed = True
    while changed:
        changed = False
        lowered = value.casefold()
        for word in _LEADING_FILLER:
            if lowered.startswith(word + ' '):
                value = value[len(word):].strip()
                changed = True
                break
    changed = True
    while changed:
        changed = False
        lowered = value.casefold()
        for word in _TRAILING_FILLER:
            if lowered.endswith(' ' + word):
                value = value[:-(len(word) + 1)].strip()
                changed = True
                break
    return value.strip(' ,.!')


def _first_marker(text: str, markers):
    """The earliest marker in the text and its length, or None."""
    lowered = text.casefold()
    best = None
    for marker in markers:
        found = lowered.find(marker)
        if found >= 0 and (best is None or found < best[0]):
            best = (found, marker)
    return best


def split_email(text: str):
    """The recipient, subject and body of an email request, or None.

    The text is what came after "prepare email to". The markers may be
    the English ones or the Tamil ones.
    """
    if not isinstance(text, str):
        return None
    subject_at = _first_marker(text, _SUBJECT_MARKERS)
    body_at = _first_marker(text, _BODY_MARKERS)
    if subject_at is None or body_at is None:
        return None
    if body_at[0] < subject_at[0]:
        return None
    recipient = text[:subject_at[0]].strip()
    subject = text[subject_at[0] + len(subject_at[1]):body_at[0]].strip()
    body = text[body_at[0] + len(body_at[1]):].strip()
    if not recipient or not body:
        return None
    return {'to': recipient, 'subject': subject, 'body': body}


def slots(text: str, prefixes=()):
    """The subject and the time a request names, or None.

    The result is ``{'subject': str, 'when': dict|None}``. ``when`` is the
    ``core.time_words.find_when`` result and is None when the request named
    no time.
    """
    cleaned = strip_politeness(text)
    if prefixes:
        cleaned = strip_prefix(cleaned, prefixes)
    if not cleaned:
        return None
    remaining, found = strip_time(cleaned)
    subject = clean_subject(remaining)
    return {'subject': subject, 'when': found}


__all__ = ['BODY_MARKERS', 'POLITENESS', 'REMINDER_VERBS', 'SUBJECT_MARKERS',
           'TASK_VERBS', 'WAKE_VERBS', 'clean_subject', 'slots', 'split_email',
           'strip_politeness', 'strip_prefix', 'strip_time']
