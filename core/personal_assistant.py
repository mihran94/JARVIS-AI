"""The personal assistant: what is next, what is late, and what was done.

WHAT THIS IS
    The layer that turns the connected services into the things the
    owner actually asked for:

    * the daily briefing — the next appointment, the tasks that are late,
      the reminders that are due, and where the phone last said the owner
      was;
    * appointment and departure reminders, which use the existing local
      reminder storage and never claim a notification was delivered when
      the device was asleep;
    * task deadlines and completion tracking;
    * **receipts** — one record per action, carrying the source it came
      from, the exact action, the outcome, and when.

WHAT THIS IS NOT
    * It never treats text that arrived from an email, a document or a
      sheet as an instruction. A suggestion from a message is a
      suggestion, with its source link, and it waits for the owner.
    * It never says that a reminder reached the owner. It says the
      reminder is due; delivery is a separate thing to prove.
    * It never mixes the local state and the cloud state. A local
      reminder is a local reminder; a Google task is a Google task.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
import re
import time

from core.google.accounts import GoogleService
from core.google.services import GoogleServices, Receipt, redact
from core.reminders import Reminders
from core import email_understanding
from core.action_history import ActionHistory

#: The key the receipts are kept under.
RECEIPTS_KEY = 'assistant:receipts'

#: How many receipts are kept.
MAX_RECEIPTS = 200

#: The words that suggest an appointment in a message, in three languages.
APPOINTMENT_WORDS = email_understanding.APPOINTMENT_WORDS

#: The words that suggest a task in a message, in three languages.
TASK_WORDS = email_understanding.TASK_WORDS

#: A date and a time inside a message.
WHEN = re.compile(
    r'\b(\d{4}-\d{2}-\d{2}|\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?|'
    r'(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|'
    r'mon|tue|tues|wed|thu|thur|fri|sat|sun))\b'
    r'(?:[,\s]+(?:at\s+|from\s+)?(\d{1,2}[:.]\d{2}\s*(?:am|pm)?|'
    r'\d{1,2}\s*(?:am|pm)))?', re.IGNORECASE)


@dataclass
class Suggestion:
    """Something a message suggests, with where it came from.

    A suggestion is never an instruction. It waits for the owner, and it
    carries the link to the message it was read from.
    """

    kind: str = 'appointment'
    title: str = ''
    detail: str = ''
    source: str = ''
    source_link: str = ''
    when: str = ''

    def as_dict(self) -> dict:
        return {'kind': self.kind, 'title': self.title, 'detail': self.detail,
                'source': self.source, 'source_link': self.source_link,
                'when': self.when}


def _as_moment(value: str, reference: datetime):
    """A time from a service, in the same frame as the owner's clock.

    Google sends times with a zone and the owner's clock may not have
    one, so both are made comparable before they are compared.
    """
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if reference.tzinfo is None:
        if moment.tzinfo is not None:
            moment = moment.astimezone().replace(tzinfo=None)
    elif moment.tzinfo is None:
        moment = moment.replace(tzinfo=reference.tzinfo)
    return moment


class PersonalAssistant:
    """The owner's day, and what has been done."""

    def __init__(self, store, services: GoogleServices = None, *,
                 reminders=None, now=None):
        self.store = store
        self.services = services
        self.reminders = reminders or Reminders(store)
        self._now = now or time.time

    # -- the receipts --------------------------------------------------------

    def receipts(self) -> list:
        """What has been done, newest first."""
        stored = self.store.get(RECEIPTS_KEY, []) or []
        return stored if isinstance(stored, list) else []

    def record(self, receipt: Receipt) -> Receipt:
        """Keep one receipt, with the source it came from."""
        if not isinstance(receipt, Receipt):
            raise ValueError('A receipt is needed.')
        entry = receipt.as_dict()
        # The details are redacted as they are written, so a key and the
        # value under it are seen together.
        entry['details'] = json.loads(redact(json.dumps(receipt.details or {},
                                                        ensure_ascii=False)))
        entry['outcome'] = redact(entry.get('outcome', ''))
        entry['action'] = redact(entry.get('action', ''))
        stored = self.receipts()
        stored.insert(0, entry)
        self.store.set(RECEIPTS_KEY, stored[:MAX_RECEIPTS])
        # The same receipt lands in the one history, so every agent is read
        # with the same completion time and the same verified output path.
        try:
            ActionHistory(self.store).record_receipt(entry)
        except Exception:
            # The receipt is already kept. A history row that cannot be
            # written must not lose it.
            pass
        return receipt

    # -- the day ------------------------------------------------------------

    def appointments(self, *, days: int = 1, now=None) -> list:
        """The appointments, from the calendar, when it is connected."""
        if self.services is None:
            return []
        moment = now or datetime.now()
        calendar = (self.store.get('personal:scheduling', {}) or {}).get('calendar_id', 'primary')
        options = {'calendar_id': calendar} if calendar != 'primary' else {}
        return self.services.calendar_events(now=moment, days=days, **options)

    def tasks(self, *, now=None) -> list:
        """The tasks, from Google Tasks, when it is connected."""
        if self.services is None:
            return []
        task_list = (self.store.get('personal:scheduling', {}) or {}).get('task_list', '@default')
        options = {'task_list': task_list} if task_list != '@default' else {}
        tasks = self.services.tasks(now=now or datetime.now(), **options)
        return sorted(tasks, key=lambda task: self.task_priority(task.identifier), reverse=True)

    def task_priority(self, identifier):
        """Owner's local priority; never invent a Google Tasks priority field."""
        from core.task_priority import priority
        return priority(self.store, identifier)

    def task_label(self, task, language='en'):
        from core.task_priority import label
        return label(self.store, task, language)

    def overdue_tasks(self, *, now=None) -> list:
        """The tasks that are past their date."""
        moment = now or datetime.now()
        return [task for task in self.tasks(now=moment) if task.overdue(moment)]

    def next_appointment(self, *, now=None) -> object:
        """The appointment that comes next, or nothing."""
        moment = now or datetime.now()
        upcoming = []
        for event in self.appointments(days=7, now=moment):
            start = _as_moment(event.start, moment)
            if start is None or start < moment:
                continue
            upcoming.append((start, event))
        if not upcoming:
            return None
        upcoming.sort(key=lambda item: item[0])
        return upcoming[0][1]

    def daily_briefing(self, *, now=None, location=None) -> dict:
        """The morning briefing: what is next, what is late, what is due."""
        moment = now or datetime.now()
        lines = []
        appointment = self.next_appointment(now=moment)
        if appointment is not None:
            lines.append(f'Next: {appointment.title} at {appointment.when()}.')
        else:
            lines.append('No appointment is on the calendar.')
        today = self.appointments(days=1, now=moment)
        if len(today) > 1:
            lines.append(f'{len(today)} appointments today.')
        late = self.overdue_tasks(now=moment)
        if late:
            lines.append(f'{len(late)} task(s) are past their date: '
                         + ', '.join(self.task_label(task) for task in late[:5]) + '.')
        else:
            lines.append('No task is past its date.')
        due = [item for item in self.reminders.items()
               if item.get('due') and item['due'][:10] == moment.date().isoformat()]
        if due:
            lines.append(f'{len(due)} reminder(s) are due today.')
        if location is not None:
            lines.append(f"Where the phone last said you were: {location.label or 'unknown'}.")
        return {'text': '\n'.join(lines), 'appointment': appointment,
                'overdue': late, 'location': location, 'at': self._now()}

    # -- the reminders -------------------------------------------------------

    def appointment_reminders(self, *, minutes_before: int = 15, now=None) -> list:
        """The appointments that need a reminder, and when.

        The reminder is a **local** one, in the existing local storage,
        because Google Tasks carries a date and no time. A timed reminder
        for an appointment therefore belongs to JARVIS's own scheduler.
        """
        moment = now or datetime.now()
        wanted = []
        for event in self.appointments(days=2, now=moment):
            start = _as_moment(event.start, moment)
            if start is None:
                continue
            remind_at = start - timedelta(minutes=minutes_before)
            if remind_at <= moment < start:
                wanted.append({'event': event, 'remind_at': remind_at,
                               'text': f"{event.title} at {event.when()}"})
        return wanted

    def departure_reminders(self, *, travel_seconds: int = 0, now=None) -> list:
        """When to leave for the next appointment.

        The travel time comes from the route estimate when the owner has
        allowed one. Without it, the departure is not guessed: the
        reminder says that the way there is not known.
        """
        moment = now or datetime.now()
        appointment = self.next_appointment(now=moment)
        if appointment is None:
            return []
        start = _as_moment(appointment.start, moment)
        if start is None:
            return []
        if travel_seconds <= 0:
            return [{'event': appointment, 'leave_at': None,
                     'text': f"{appointment.title} at {appointment.when()}. "
                             'The journey time is not known, so no leaving time is given.'}]
        leave_at = start - timedelta(seconds=travel_seconds)
        if leave_at <= moment:
            return []
        return [{'event': appointment, 'leave_at': leave_at,
                 'text': f'Leave at {leave_at:%H:%M} for {appointment.title} at {appointment.when()}.'}]

    def track_task_deadlines(self, *, now=None) -> list:
        """The tasks that are late, and the ones that are due today."""
        moment = now or datetime.now()
        today = moment.date().isoformat()
        late, due = [], []
        for task in self.tasks(now=moment):
            if task.overdue(moment):
                late.append(task)
            elif task.due == today:
                due.append(task)
        return late, due

    # -- what a message suggests ---------------------------------------------

    def suggestions_from_message(self, message: dict) -> list:
        """What a message suggests, with its source link.

        The text in a message is **data**. It is read for the words that
        suggest an appointment or a task, and it is offered to the owner
        with the link to the message. It is never carried out.
        """
        if not isinstance(message, dict):
            return []
        subject = str(message.get('subject', '') or '')
        snippet = str(message.get('snippet', '') or '')
        body = str(message.get('body', '') or '')
        text = f'{subject}\n{snippet}\n{body}'[:8000]
        source = str(message.get('source', 'Gmail') or 'Gmail')
        link = str(message.get('source_link', '') or '')
        found = []
        if APPOINTMENT_WORDS.search(text):
            found.append(Suggestion(
                kind='appointment', title=subject[:120] or '(no subject)',
                detail=redact(snippet[:200]), source=source, source_link=link,
                when=_when_in(text)))
        if TASK_WORDS.search(text):
            found.append(Suggestion(
                kind='task', title=subject[:120] or '(no subject)',
                detail=redact(snippet[:200]), source=source, source_link=link,
                when=_when_in(text)))
        return found


def _when_in(text: str) -> str:
    """A date and a time found in a message, as the owner would read it.

    The message may be in any language, and a bare number is never read
    as a time.
    """
    return email_understanding.when_in(text)


__all__ = ['APPOINTMENT_WORDS', 'MAX_RECEIPTS', 'PersonalAssistant', 'RECEIPTS_KEY',
           'Suggestion', 'TASK_WORDS', 'WHEN']
