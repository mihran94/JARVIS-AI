"""The personal assistant's voice commands, in Tamil, Tanglish and English.

WHAT IS COVERED
    * "where am I" in all three languages,
    * "how long to my next appointment",
    * "what is next" and the daily briefing,
    * "show my tasks" and "show my calendar",
    * "connect <service>" and "disconnect <service>".

The rules are the ones the rest of the tree uses: a **complete**
utterance has to match, nothing is matched out of the middle of a
sentence, and a command that is not in this list is not a command.
"""
from __future__ import annotations

import re

from core.conversation import addressed_request
from core.google.accounts import GoogleService

#: The actions the voice can ask for.
LOCATION = 'location'
NEXT_APPOINTMENT = 'next_appointment'
TRAVEL_TIME = 'travel_time'
BRIEFING = 'briefing'
TASKS = 'tasks'
CALENDAR = 'calendar'
CONNECT = 'connect'
DISCONNECT = 'disconnect'

#: The service names the owner may say, in the three languages.
SERVICE_WORDS = {
    GoogleService.CALENDAR: ('calendar', 'நேல் முடிவு', 'காலெண்டர்', 'calender'),
    GoogleService.TASKS: ('tasks', 'பணிகள்', 'கோர்ப்பு', 'task'),
    GoogleService.GMAIL: ('gmail', 'ஜிமெயில்', 'மெயில்', 'mail'),
    GoogleService.CONTACTS: ('contacts', 'தொடர்புகள்', 'காந்தேக்ட்', 'contact'),
    GoogleService.DRIVE: ('drive', 'டிரைவ்', 'கோப்பு', 'file'),
    GoogleService.DOCS: ('docs', 'ஆவணங்கள்', 'டாக்ஸ்', 'doc'),
    GoogleService.SHEETS: ('sheets', 'ஷீட்கள்', 'சீட்டுகள்', 'sheet'),
    GoogleService.MEET: ('meet', 'மீட்ட்', 'மீட்டிங்', 'meet'),
    GoogleService.MAPS: ('maps', 'வரைபடங்கள்', 'மேப்ஸ்', 'map'),
}


def _service_in(text: str):
    """The service a word names, or nothing."""
    folded = text.casefold()
    for service, words in SERVICE_WORDS.items():
        for word in words:
            if word.casefold() in folded:
                return service
    return None


#: "where am I", in the three languages.
WHERE = re.compile(
    r'^(?:'
    r'where\s+(?:am\s+i|are\s+we)\b|'
    r'(?:what|which)\s+(?:is\s+)?my\s+location\b|'
    r'locate\s+me\b|'
    r'எங்கே\s+இருக்கிறேன்|எங்கே\s+இருக்கேன்|என்\s+இடம்\s+எங்க|'
    r'நான்\s+இப்ப\s+எங்க|நான்\s+இப்பு\s+எங்க|நான்\s+இப்ப\s+எங்க\s+இருக்கேன்|'
    r'எந்த\s+இடத்தில்\s+இருக்கிறேன்|'
    r'enna\s+location|enna\s+eppoi|eppoi\s+enna|naan\s+eppoi|'
    r'naan\s+eppoi\s+eppom|eppoi\s+eppom|where\s+is\s+my\s+location'
    r')$', re.IGNORECASE)

#: "what is next", in the three languages.
NEXT = re.compile(
    r'^(?:'
    r'(?:what|which)\s+is\s+(?:my\s+)?next\s+(?:appointment|meeting|event)|'
    r'next\s+(?:appointment|meeting)\b|'
    r'எடுத்த\s+சந்திப்பு|அடுத்த\s+சந்திப்பு|எடுத்த\s+ஆராம்பு|அடுத்த\s+ஆராம்பு|'
    r'எடுத்த\s+செயல்|அடுத்த\s+செயல்|'
    r'(?:eppura|enna)\s+(?:appointment|meeting|saathippu)'
    r')$', re.IGNORECASE)

#: "how long until the next appointment".
TRAVEL = re.compile(
    r'^(?:'
    r'how\s+long\s+(?:until|to|till|before)\s+(?:my\s+)?(?:next\s+)?(?:appointment|meeting)|'
    r'how\s+far\s+is\s+(?:my\s+)?next\s+(?:appointment|meeting)|'
    r'time\s+to\s+(?:my\s+)?next\s+(?:appointment|meeting)|'
    r'எடுத்த\s+சந்திப்புக்கு\s+எத்தனை|அடுத்த\s+சந்திப்புக்கு\s+எத்தனை|'
    r'எடுத்த\s+செயலுக்கு\s+எத்தனை|அடுத்த\s+செயலுக்கு\s+எத்தனை|'
    r'(?:eppura|enna)\s+(?:appointment|meeting|saathippu).{0,20}(?:epathu|eppoi|eppathu)'
    r')$', re.IGNORECASE)

#: "brief me".
BRIEFING = re.compile(
    r'^(?:'
    r'brief\s+me|daily\s+(?:brief|briefing|update)|give\s+me\s+(?:a\s+)?(?:the\s+)?brief|'
    r'summar(?:y|ise|ize)\s+my\s+day|what\s+is\s+on\s+today|'
    r'என்\s+நாள்\s+சுருக்கம்|இன்றைய\s+நாள்\s+சுருக்கம்|தின\s+சுருக்கம்|'
    r'brief\s+ennaku|naal\s+summary|ennakku\s+summary'
    r')$', re.IGNORECASE)

#: "show my tasks" and "show my calendar".
TASKS = re.compile(
    r'^(?:'
    r'(?:show|list|what\s+are)\s+my\s+(?:tasks|task|to-?dos?)|'
    r'open\s+(?:my\s+)?tasks|'
    r'என்\s+பணிகள்|எனது\s+பணிகள்|பணிகள்\s+என்|பணிகளை\s+காட்டு|'
    r'enna\s+(?:tasks|panigal)'
    r')$', re.IGNORECASE)

CALENDAR = re.compile(
    r'^(?:'
    r'(?:show|list|what\s+is)\s+(?:on\s+)?my\s+(?:calendar|schedule|agenda)|'
    r'open\s+(?:my\s+)?calendar|'
    r'என்\s+நாள்\s+வரவிரிபு|வரவிரிபு|என்\s+காலெண்டர்|காலெண்டர்|'
    r'enna\s+(?:calendar|schedule)|naal\s+varavirupu'
    r')$', re.IGNORECASE)

#: "connect google calendar" and "disconnect google calendar".
CONNECT = re.compile(r'^(?:connect|add|link|இணைக்கு|இணைக்க|ஜோடிக்க)\s+(.+)$', re.IGNORECASE)
DISCONNECT = re.compile(
    r'^(?:disconnect|remove|unlink|இணைப்பை\s+நீக்கு|தொடர்பை\s+நீக்கு|இணைக்காது)\s+(.+)$',
    re.IGNORECASE)


def parse_personal_command(text: str):
    """What the owner asked for, or None.

    The result is a ``(action, detail)`` pair. A complete utterance only:
    a phrase in the middle of a sentence is not a command.
    """
    if not isinstance(text, str):
        return None
    cleaned = re.sub(r'\s+', ' ', addressed_request(text).strip()).strip(' .!?,')
    if not cleaned:
        return None
    aliases = {
        'jarvis, enakku innikku enna velai irukku': BRIEFING,
        'enakku innikku enna velai irukku': BRIEFING,
        'எனக்கு இன்னைக்கு என்ன வேலை இருக்கு': BRIEFING,
        'என்னுடைய அடுத்த appointment எப்போது': NEXT_APPOINTMENT,
        'என் அடுத்த சந்திப்பு எப்போது': NEXT_APPOINTMENT,
    }
    if cleaned.casefold() in aliases:
        return (aliases[cleaned.casefold()], '')
    if WHERE.fullmatch(cleaned):
        return (LOCATION, '')
    if NEXT.fullmatch(cleaned):
        return (NEXT_APPOINTMENT, '')
    if TRAVEL.fullmatch(cleaned):
        return (TRAVEL_TIME, '')
    if BRIEFING.fullmatch(cleaned):
        return (BRIEFING, '')
    if TASKS.fullmatch(cleaned):
        return (TASKS, '')
    if CALENDAR.fullmatch(cleaned):
        return (CALENDAR, '')
    disconnect = DISCONNECT.fullmatch(cleaned)
    if disconnect:
        service = _service_in(disconnect.group(1))
        return (DISCONNECT, service) if service else None
    connect = CONNECT.fullmatch(cleaned)
    if connect:
        service = _service_in(connect.group(1))
        return (CONNECT, service) if service else None
    return None


__all__ = ['BRIEFING', 'CALENDAR', 'CONNECT', 'DISCONNECT', 'LOCATION', 'NEXT',
           'NEXT_APPOINTMENT', 'SERVICE_WORDS', 'TASKS', 'TRAVEL_TIME', 'WHERE',
           'parse_personal_command']
