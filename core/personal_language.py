"""Notifications and spoken replies in English, Tamil and Tanglish.

WHAT THIS IS
    The text the personal assistant shows and says. One table, three
    languages, so the owner can set a language once and every reminder,
    briefing and spoken answer follows it.

WHAT THIS IS NOT
    * It never changes what an action does. It only words it.
    * It never claims a notification was heard. The wording says what was
      shown or requested, and the runtime records that separately.
    * It never guesses a language. An unknown language is English, and the
      caller is told which language was used.
"""
from __future__ import annotations

import re

#: The languages the owner may choose.
LANGUAGES = ('en', 'ta', 'tanglish')

#: The language used when nothing else is known.
DEFAULT = 'en'

#: The Tamil script, used to tell Tamil from Tanglish.
_TAMIL = re.compile(r'[\u0B80-\u0BFF]')

#: Tanglish words that are not English, used to recognise a mixed sentence.
_TANGLISH_HINTS = ('naalai', 'innikku', 'naale', 'indru', 'solunga', 'pannunga', 'pannu',
                   'venum', 'kku', 'la ', 'kaalai', 'maalai', 'iravu', 'nalam', 'eppo')

#: The text of a scheduled notification, per kind, per language.
_NOTIFICATIONS = {
    'wake': {
        'en': 'Wake up',
        'ta': 'எழுங்கள்',
        'tanglish': 'Ezhunga',
    },
    'appointment': {
        'en': '{title} at {time}. {location} {link}',
        'ta': '{time} — {title}. {location} {link}',
        'tanglish': '{time} — {title}. {location} {link}',
    },
    'departure': {
        'en': 'Leave for {title}. Authorized journey estimate: {minutes} minutes.',
        'ta': '{title} க்கு புறக்கு. உரிய பயண நேரம்: {minutes} நிமிடங்கள்.',
        'tanglish': '{title} ku purrakku. Journey time: {minutes} minutes.',
    },
    'deadline': {
        'en': 'Task due today: {title}',
        'ta': 'இன்று முடிய வேலை: {title}',
        'tanglish': 'Innaiku mudiya velai: {title}',
    },
    'overdue': {
        'en': 'Overdue task: {title}',
        'ta': 'தாமதமான வேலை: {title}',
        'tanglish': 'Thaamathaana velai: {title}',
    },
    'email': {
        'en': 'Important email: {subject} from {sender}',
        'ta': 'முக்கிய மின்னஞ்சல்: {subject} — {sender}',
        'tanglish': 'Mukkiyamaana email: {subject} — {sender}',
    },
    'briefing': {
        'en': 'Today: {appointments} appointment(s).',
        'ta': 'இன்று: {appointments} சந்திப்பு.',
        'tanglish': 'Innaiku: {appointments} appointment(s).',
    },
    'evening': {
        'en': 'Tomorrow: {appointments} appointment(s).',
        'ta': 'நாளை: {appointments} சந்திப்பு.',
        'tanglish': 'Naalai: {appointments} appointment(s).',
    },
    'pending': {
        'en': 'Tasks pending: {count}.',
        'ta': 'நிலுவை பணிகள்: {count}.',
        'tanglish': 'Niluvai panigal: {count}.',
    },
    'verified': {
        'en': 'Verified personal actions recorded today: {count}.',
        'ta': 'இன்று பதிவுசெய்யப்பட்ட உறுதிப்படுத்தப்பட்ட செயல்கள்: {count}.',
        'tanglish': 'Innaiku nala verfied seyalgal: {count}.',
    },
    'briefing_line': {
        'en': '{title} at {time}',
        'ta': '{time} — {title}',
        'tanglish': '{time} — {title}',
    },
}

#: The spoken and shown answer to a command, per key, per language.
_REPLIES = {
    'scheduled': {
        'en': 'Scheduled {text} at {due}. ID {id}.',
        'ta': 'நினைவூட்டல் பதிவு செய்யப்பட்டது: {text}. நேரம்: {due}. அடையாளம்: {id}.',
        'tanglish': 'Nyabagam panni vachuten: {text}. Neram: {due}. ID: {id}.',
    },
    'reminder_state': {
        'en': 'Reminder {id}: {state} · {due}',
        'ta': 'நினைவூட்டல் {id}: {state} · {due}',
        'tanglish': 'Nyabagam {id}: {state} · {due}',
    },
    'no_appointments': {
        'en': 'No upcoming appointment is available.',
        'ta': 'எதிர்பார்க்கும் சந்திப்பு இல்லை.',
        'tanglish': 'Ethirpaarkkum saathippu illai.',
    },
    'no_reminders': {
        'en': 'No reminders.',
        'ta': 'நினைவூட்டல்கள் இல்லை.',
        'tanglish': 'Nyabagamgal illai.',
    },
    'no_pending': {
        'en': 'No pending tasks.',
        'ta': 'நிலுவை பணிகள் இல்லை.',
        'tanglish': 'Niluvai panigal illai.',
    },
    'no_actions': {
        'en': 'No verified actions completed today.',
        'ta': 'இன்று முடிக்கப்பட்ட உறுதிப்படுத்தப்பட்ட செயல்கள் இல்லை.',
        'tanglish': 'Innaiku mudiyakappa verfied seyalgal illai.',
    },
    'clarify_time': {
        'en': 'What time should I remind you? Say: remind me tomorrow at 9 AM to call the clinic.',
        'ta': 'எந்த நேரத்தில் நினைவூட்ட வேண்டும்? சொல்லுங்கள்: நாளை காலை 9 மணிக்கு clinic கு call பண்ண.',
        'tanglish': 'Enna nerathu nyabagam venum? Solunga: naalai kaalai 9 la clinic ku call pannu.',
    },
    'clarify_reminder': {
        'en': 'What should I remind you about? Say: remind me tomorrow at 9 AM to call the clinic.',
        'ta': 'எதை நினைவூட்ட வேண்டும்? சொல்லுங்கள்: நாளை காலை 9 மணிக்கு clinic கு call பண்ண எழுத்தி வையுங்கள்.',
        'tanglish': 'Enai nyabagam venum? Solunga: naalai kaalai 9 la clinic ku call pannu.',
    },
    'clarify_task': {
        'en': 'Which task ID should I complete? Say: mark task ID complete.',
        'ta': 'எந்த பணியை முடிக்க வேண்டும்? சொல்லுங்கள்: பணி ID முடி.',
        'tanglish': 'Entha paniyai mudi venum? Solunga: pani ID mudi.',
    },
    'clarify_email': {
        'en': 'Say: prepare email to ADDRESS subject SUBJECT body MESSAGE. Nothing will be sent.',
        'ta': 'சொல்லுங்கள்: மின்னஞ்சல் தயார் ADDRESS subject தலைப்பு body உரை. எதுவும் அனுப்பப்படாது.',
        'tanglish': 'Solunga: email ready ADDRESS subject SUBJECT body MESSAGE. Ennum anuppadathu.',
    },
}


def normalize(language) -> str:
    """The language to use, as one of the three."""
    if not isinstance(language, str):
        return DEFAULT
    value = language.strip().casefold()
    if value in ('ta', 'ta-in', 'ta-lk', 'tamil'):
        return 'ta'
    if value in ('tanglish', 'tang', 'ta-latn', 'tamlish'):
        return 'tanglish'
    if value in ('en', 'en-in', 'en-us', 'english'):
        return 'en'
    return DEFAULT


def detect(text: str) -> str:
    """The language an utterance is written in.

    Tamil script is Tamil. Latin letters with Tanglish words are Tanglish.
    Everything else is English.
    """
    if not isinstance(text, str) or not text.strip():
        return DEFAULT
    if _TAMIL.search(text):
        return 'ta'
    lowered = ' ' + text.casefold() + ' '
    if any(hint in lowered for hint in _TANGLISH_HINTS):
        return 'tanglish'
    return 'en'


def _render(table, key, language, fields):
    """One line of text from a table, with the fields it names."""
    words = table.get(key)
    if words is None:
        raise KeyError(key)
    template = words.get(normalize(language)) or words.get(DEFAULT)
    try:
        return template.format(**{k: ('' if v is None else str(v)) for k, v in fields.items()})
    except (KeyError, IndexError):
        return template


def notification(kind: str, language: str, **fields) -> str:
    """The text of a scheduled notification, in the owner's language."""
    try:
        return _render(_NOTIFICATIONS, kind, language, fields)
    except KeyError:
        return ''


def reply(key: str, language: str, **fields) -> str:
    """The answer to a command, in the owner's language."""
    try:
        return _render(_REPLIES, key, language, fields)
    except KeyError:
        return ''


def has_language(language: str) -> bool:
    """True when the language is one the owner may choose."""
    return normalize(language) in LANGUAGES


__all__ = ['DEFAULT', 'LANGUAGES', 'detect', 'has_language', 'normalize',
           'notification', 'reply']
