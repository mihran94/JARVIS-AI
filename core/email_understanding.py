"""Reading an email body: HTML or plain text, in any language.

WHAT THIS IS
    * Turning an HTML-only message into readable text, with no browser and
      nothing to install.
    * Finding the words that suggest an appointment or a task in English,
      Tamil and Tanglish, and the date and time they name.

WHAT THIS IS NOT
    * It never treats the text of a message as an instruction. A message
      is data; everything found here waits for the owner.
    * It never fetches anything. The body it reads is the body the mail
      service already returned.
    * It never reads a bare number as a time. A clock time is only read
      next to a day, or with an hour marker of its own.
"""
from __future__ import annotations

import base64
import html as html_module
import re

from core import time_words

#: The parts of an HTML body that are never read.
_DROPPED = re.compile(r'<(script|style|head|title)\b.*?</\1\s*>', re.IGNORECASE | re.DOTALL)

#: A line break in HTML.
_BREAK = re.compile(r'<br\s*/?>', re.IGNORECASE)

#: The end of a block, which is a line break in plain text.
_BLOCK_END = re.compile(r'</(p|div|tr|li|h[1-6]|blockquote|table|section)>', re.IGNORECASE)

#: Any remaining tag.
_TAG = re.compile(r'<[^>]{1,400}>')

#: The words that suggest an appointment, in the three languages.
APPOINTMENT_WORDS = re.compile(
    r'(?:\b(?:meeting|call|appointment|interview|conference|webinar|dentist|doctor|'
    r'flight|reservation|visit|session|lesson|review|follow\s*up)\b|'
    r'(?:சந்திப்பு|சந்திப்புக்கு|மருத்துவர்|மருத்துவகம்|டாக்டர்|விமான|பயணம்|வரவு|'
    r'பார்க்க|ஆலோசனை|வருகை|நேரம்)|'
    r'(?:saathippu|doctor|clinic|flight|reservation|vaari|varaipadu))',
    re.IGNORECASE)

#: The words that suggest a task, in the three languages.
TASK_WORDS = re.compile(
    r'(?:\b(?:remind|reminder|reminders|reminding|todo|to-do|task|deadline|due|'
    r'action\s*item|follow\s*up|required|'
    r'please\s+(?:send|reply|finish|submit|complete|prepare))\b|'
    r'(?:நினைவூட்டு|நினைவூட்டல்|முடிக்க|தேவை|செய்யவேண்டும்|உரிய|பணி|கடை)|'
    r'(?:nyabagam|mudi\s*pannu|thevai|pani\b|venum|pannunga\s*solunga))',
    re.IGNORECASE)

#: A day, in the three languages.
DATE = re.compile(
    r'(?<![\w])(?:'
    r'\d{4}-\d{2}-\d{2}|'
    r'\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?|'
    r'today|tomorrow|yesterday|tonight|'
    r'monday|tuesday|wednesday|thursday|friday|saturday|sunday|'
    r'mon|tue|tues|wed|thu|thur|fri|sat|sun|'
    r'இன்று|நாளை|நேற்று|நாளுக்கு|காலை|மாலை|இரவு|'
    r'innikku|naalai|naaler|kaalai|maalai|iravu'
    r')(?![\w])', re.IGNORECASE)

#: A clock time, with the marker that says it really is a time.
_CLOCK_NEAR = re.compile(
    r'(?<![\w])(?:(at|க்கு)\s*)?(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)'
    r'\s*(மணிக்கு|la|o.clock|hrs)?(?![\w])',
    re.IGNORECASE)


def html_to_text(html: str) -> str:
    """The readable text of an HTML body.

    The markup is removed, the entities are decoded, and the block
    structure becomes line breaks, so a table cell is still readable.
    """
    if not isinstance(html, str) or not html.strip():
        return ''
    text = _DROPPED.sub(' ', html)
    text = _BREAK.sub('\n', text)
    text = _BLOCK_END.sub('\n', text)
    text = _TAG.sub(' ', text)
    text = html_module.unescape(text)
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'[ \t\xa0\u200b]+', ' ', text)
    text = re.sub(r' *\n *', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _decoded(part) -> str:
    """The decoded text of one MIME part."""
    raw = (part.get('body') or {}).get('data', '')
    if not raw:
        return ''
    try:
        return base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)).decode('utf-8', errors='replace')
    except (ValueError, TypeError):
        return ''


def _collect(part, mime: str) -> str:
    """Every part of a message body with one MIME type."""
    if not isinstance(part, dict):
        return ''
    found = []
    if part.get('mimeType') == mime:
        text = _decoded(part)
        if text:
            found.append(text)
    for child in part.get('parts', []) or []:
        text = _collect(child, mime)
        if text:
            found.append(text)
    return '\n'.join(found)


def body_text(payload) -> str:
    """The readable body of a mail message.

    A plain text part is preferred. An HTML-only message is converted to
    text, so the owner can read it and the suggestions can read it too.
    """
    if not isinstance(payload, dict):
        return ''
    plain = _collect(payload, 'text/plain').strip()
    if plain:
        return plain
    return html_to_text(_collect(payload, 'text/html'))


def when_in(text: str) -> str:
    """The date and time a message names, as the owner would read it.

    A bare number is not a time. Only a clock time next to a day, or one
    that carries an hour marker of its own, is read.
    """
    text = text or ''
    match = DATE.search(text)
    if not match:
        return ''
    found = [match.group(0)]
    tail = text[match.end():match.end() + 28].strip()
    clock = _CLOCK_NEAR.match(tail)
    if clock and (clock.group(1) or clock.group(3) or ':' in clock.group(2)
                  or re.search(r'\b(am|pm)\b', clock.group(2), re.IGNORECASE)):
        found.append(clock.group(2).strip())
    else:
        part = time_words.part_match(text)
        if part:
            found.append(part)
    return ' '.join(part for part in found if part)[:80]


__all__ = ['APPOINTMENT_WORDS', 'DATE', 'TASK_WORDS', 'body_text', 'html_to_text', 'when_in']
