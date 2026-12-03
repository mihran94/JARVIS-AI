"""Dates and times in English, Tamil and Tanglish.

WHAT THIS IS
    One recogniser for "tomorrow at 9", "நாளை காலை 9 மணிக்கு" and
    "naalai 9 la", so the voice commands and the email suggestions read
    the owner's own words instead of an English-only grammar.

WHAT THIS IS NOT
    * It never guesses. A phrase it cannot read is simply not read.
    * It never carries anything out. It only finds a day and a clock time.
    * It never reads a number in a message as an instruction. The caller
      decides what a found time means.
"""
from __future__ import annotations

import re

#: Words that name a day relative to today.
DAY_WORDS = {
    'today': 0, 'todays': 0, 'tonight': 0, 'tomorrow': 1, 'tomorrows': 1,
    'yesterday': -1,
    'இன்று': 0, 'இன்றை': 0, 'நாளை': 1, 'நாளுக்கு': 1, 'நேற்று': -1,
    'innikku': 0, 'indikku': 0, 'naalai': 1, 'naalaikku': 1, 'naaler': -1,
}

#: The hours a part of the day covers. A clock time inside the part keeps
#: its own hour; one outside it moves into the part.
PART_RANGES = {
    'morning': (4, 11), 'noon': (11, 13), 'afternoon': (13, 16),
    'evening': (17, 19), 'night': (20, 23),
}

#: The words that name a part of the day, in the three languages.
PART_WORDS = {
    'morning': ('morning', 'kaalai', 'காலை'),
    'noon': ('noon', 'midday', 'madhiyam', 'மதியநேரம்', 'மதிய நேரம்'),
    'afternoon': ('afternoon', 'mattum', 'பிற்பு'),
    'evening': ('evening', 'maalai', 'மாலை'),
    'night': ('night', 'iravu', 'இரவு'),
}

#: The weekday names, in the three languages.
WEEKDAYS = {
    'monday': 0, 'mon': 0, 'tuesday': 1, 'tue': 1, 'tues': 1, 'wednesday': 2,
    'wed': 2, 'thursday': 3, 'thu': 3, 'thur': 3, 'friday': 4, 'fri': 4,
    'saturday': 5, 'sat': 5, 'sunday': 6, 'sun': 6,
    'திங்கள்': 0, 'செவ்வாய்': 1, 'புதன்': 2, 'வியாழன்': 3, 'வெள்ளி': 4,
    'சனி': 5, 'ஞாயிறு': 6,
}

#: A clock time: 9, 9:30, 9.30, "9 AM", "9 pm", "9 மணிக்கு", "9 la".
_CLOCK = re.compile(
    r'(?<![\w:.\-/])(\d{1,2})(?!\d)(?::(\d{2})|\.(\d{2}))?'
    r'(?!\s*[/.]\d)'
    r'\s*(a\.?m\.?|p\.?m\.?)?'
    r'(?:\s*(?:மணிக்கு|ல|la\b))?',
    re.IGNORECASE)

#: The part-of-day words, matched as whole words.
_PART_PATTERN = re.compile(
    r'(?<![\w])(?:'
    + '|'.join(re.escape(word) for words in PART_WORDS.values() for word in words)
    + r')(?![\w])',
    re.IGNORECASE)

#: An ISO date.
_ISO = re.compile(r'\b(\d{4}-\d{2}-\d{2})\b')

#: A plain date, 3/12/2026 or 12-03-2026.
_PLAIN_DATE = re.compile(r'(?<![\d.])(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?(?![\d.])')


def _word_set(mapping):
    """A regex that finds any of the words as a whole word."""
    words = sorted(set(mapping), key=len, reverse=True)
    return re.compile(r'(?<![\w])(?:'
                      + '|'.join(re.escape(word) for word in words)
                      + r')(?![\w])', re.IGNORECASE)


_DAY_PATTERN = _word_set(DAY_WORDS)
_WEEKDAY_PATTERN = _word_set(WEEKDAYS)


def day_offset(text: str):
    """How many days from today a word names, or None."""
    match = _DAY_PATTERN.search(text or '')
    if not match:
        return None
    return DAY_WORDS[match.group(0).casefold()]


def part_of_day(text: str):
    """The part of the day a word names, or None."""
    match = _PART_PATTERN.search(text or '')
    if not match:
        return None
    word = match.group(0).casefold()
    for part, words in PART_WORDS.items():
        if word in words:
            return part
    return None


def clock_time(text: str):
    """The clock time a phrase names, or None.

    Returns ``(hour, minute, meridiem)`` where meridiem is ``'am'``,
    ``'pm'`` or None.
    """
    match = _CLOCK.search(text or '')
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or match.group(3) or 0)
    meridiem = match.group(4)
    if meridiem:
        meridiem = meridiem.replace('.', '').lower()
    if minute > 59 or hour > 23:
        return None
    if meridiem and not 1 <= hour <= 12:
        return None
    return (hour, minute, meridiem)


def _apply_part(hour: int, part: str) -> int:
    """Place a 12-hour clock inside the part of the day it was named with."""
    low, high = PART_RANGES[part]
    if low <= hour <= high:
        return hour
    if part == 'noon':
        return 12
    if part == 'morning':
        return hour
    return (hour + 12) % 24


def resolve_hour(hour: int, meridiem, part):
    """The 24-hour clock, with the meridiem or the part of the day applied."""
    if meridiem == 'am':
        return 0 if hour == 12 else hour
    if meridiem == 'pm':
        return 12 if hour == 12 else hour + 12
    if part:
        return _apply_part(hour, part)
    return hour


#: The English weekday names, by the index the calendar uses.
WEEKDAY_NAMES = {index: name for name, index in WEEKDAYS.items()
                  if name in ('monday', 'tuesday', 'wednesday', 'thursday', 'friday',
                              'saturday', 'sunday')}


def weekday_index(text: str):
    """The weekday a word names, or None."""
    match = _WEEKDAY_PATTERN.search(text or '')
    if not match:
        return None
    return WEEKDAYS[match.group(0).casefold()]


def iso_date(text: str):
    """An ISO date a phrase names, or None."""
    match = _ISO.search(text or '')
    return match.group(1) if match else None


def plain_date(text: str):
    """A plain numeric date a phrase names, as an ISO string, or None.

    ``3/12/2026`` is read as the 3rd of December, because that is the
    order the owner's own calendar uses.
    """
    match = _PLAIN_DATE.search(text or '')
    if not match:
        return None
    first, second = int(match.group(1)), int(match.group(2))
    year = int(match.group(3) or 0)
    if not year:
        # Without a year the date is ambiguous, and it is not guessed.
        return None
    if year < 100:
        year += 2000
    day, month = first, second
    if first > 12 and second <= 12:
        day, month = second, first
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        return None
    return f'{year:04d}-{month:02d}-{day:02d}'


def find_when(text: str):
    """The day and the clock time a phrase names, or None.

    The result is ``{'day_offset': int|None, 'clock': 'HH:MM'|None,
    'part': str|None, 'date': 'YYYY-MM-DD'|None, 'weekday': int|None}``. A field
    is None when the phrase did not name it; nothing is invented.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    if not (_CLOCK.search(text) or _PART_PATTERN.search(text) or _DAY_PATTERN.search(text)
            or _WEEKDAY_PATTERN.search(text)):
        return None
    clock = clock_time(text)
    part = part_of_day(text)
    date = iso_date(text) or plain_date(text)
    hour, minute, meridiem = clock if clock else (None, None, None)
    if clock:
        hour = resolve_hour(hour, meridiem, part)
        clock_text = f'{hour:02d}:{minute:02d}'
    else:
        clock_text = None
    return {'day_offset': day_offset(text), 'clock': clock_text, 'part': part,
            'date': date, 'weekday': weekday_index(text)}


def spans(text: str):
    """Every time-ish token in the text, as (start, end) character spans.

    Used to take a time phrase out of a sentence without taking any other
    words with it.
    """
    found = []
    for pattern in (_ISO, _PLAIN_DATE, _CLOCK, _DAY_PATTERN, _WEEKDAY_PATTERN,
                    _PART_PATTERN):
        for match in pattern.finditer(text or ''):
            found.append((match.start(), match.end()))
    return sorted(found)


__all__ = ['DAY_WORDS', 'PART_RANGES', 'PART_WORDS', 'WEEKDAYS', 'clock_time',
           'day_offset', 'find_when', 'iso_date', 'part_of_day', 'plain_date',
           'resolve_hour', 'spans', 'weekday_index', 'WEEKDAY_NAMES']


def part_match(text: str):
    """The part-of-day word as it was written, or None."""
    match = _PART_PATTERN.search(text or '')
    return match.group(0) if match else None
