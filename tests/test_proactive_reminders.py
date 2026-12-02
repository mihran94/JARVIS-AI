"""The five things JARVIS says without being asked.

WHAT IS COVERED
    * A reminder, an alarm and a daily briefing are kept as three
      different things, and the briefing is repeated the next day.
    * A reminder that is due is delivered once, and the daily briefing
      moves on to tomorrow instead of firing again.
    * An appointment reminder is due when the lead time has passed, and
      not before.
    * A departure alert needs a route estimate: without one, the leaving
      time is not invented.
    * The daily briefing says what is next and what is late.

Everything here is Qt-free on purpose: these rules have to hold on a
machine with no display.
"""
from datetime import datetime, timedelta, timezone

import pytest

from core.google.services import GoogleEvent, GoogleTask
from core.personal_assistant import PersonalAssistant
from core.reminders import Reminders


@pytest.fixture
def store(tmp_path):
    from core.store import Store

    return Store(tmp_path / 'history.sqlite3')


@pytest.fixture
def reminders(store):
    return Reminders(store)


class StubServices:
    """The Google services, with two appointments and two tasks."""

    def __init__(self):
        self.events = [
            GoogleEvent(identifier='e1', title='Dentist',
                        start='2026-12-02T09:00:00Z', end='2026-12-02T10:00:00Z',
                        location='Room 2', source='Google Calendar'),
            GoogleEvent(identifier='e2', title='Stand-up',
                        start='2026-12-02T11:00:00Z', end='2026-12-02T11:30:00Z',
                        source='Google Calendar'),
        ]
        self.task_list = [
            GoogleTask(identifier='t1', title='Call the bank', due='2026-11-01',
                       source='Google Tasks'),
            GoogleTask(identifier='t2', title='Send the form', due='2026-12-02',
                       source='Google Tasks'),
        ]

    def calendar_events(self, *, now=None, days=1):
        return self.events

    def tasks(self, *, now=None):
        return self.task_list


@pytest.fixture
def assistant(store):
    person = PersonalAssistant(store)
    person.services = StubServices()
    return person


# -- reminders, alarms and the daily briefing --------------------------------

def test_a_reminder_is_kept(reminders):
    answer = reminders.command('remind me at 18:00 call the clinic',
                                now=datetime(2026, 12, 2, 9, 0))
    assert 'call the clinic' in answer
    assert len(reminders.items()) == 1


def test_an_alarm_is_a_thing_of_its_own(reminders):
    reminders.command('set an alarm at 06:30', now=datetime(2026, 12, 2, 9, 0))
    kinds = [item['kind'] for item in reminders.items()]
    assert kinds == ['alarm']
    assert reminders.items()[0]['text'] == 'Wake up'


def test_the_daily_briefing_is_kept_as_its_own_kind(reminders):
    reminders.command('daily update at 07:00', now=datetime(2026, 12, 2, 9, 0))
    assert reminders.items()[0]['kind'] == 'briefing'


def test_a_reminder_that_is_due_is_delivered(reminders):
    reminders.command('remind me at 18:00 call the clinic',
                      now=datetime(2026, 12, 2, 9, 0))
    ready = reminders.due(now=datetime(2026, 12, 2, 18, 0))
    assert ready and 'call the clinic' in ready[0]
    # It is delivered once, not every second.
    assert reminders.due(now=datetime(2026, 12, 2, 18, 1)) == []


def test_the_daily_briefing_moves_on_to_the_next_day(reminders):
    reminders.command('daily update at 07:00', now=datetime(2026, 12, 2, 9, 0))
    ready = reminders.due(now=datetime(2026, 12, 3, 7, 0))
    assert len(ready) == 1
    tomorrow = [item for item in reminders.items() if item['kind'] == 'briefing']
    assert tomorrow and tomorrow[0]['due'][:10] == '2026-12-04'


# -- the appointment reminder -------------------------------------------------

def test_the_appointment_reminder_is_not_due_too_early(assistant):
    ready = assistant.appointment_reminders(
        minutes_before=15, now=datetime(2026, 12, 2, 8, 40, tzinfo=timezone.utc))
    assert ready == []


def test_the_appointment_reminder_is_due_when_the_lead_time_has_passed(assistant):
    ready = assistant.appointment_reminders(
        minutes_before=15, now=datetime(2026, 12, 2, 8, 50, tzinfo=timezone.utc))
    assert ready and 'Dentist' in ready[0]['text']
    assert ready[0]['remind_at'] == datetime(2026, 12, 2, 8, 45, tzinfo=timezone.utc)


def test_the_appointment_reminder_is_not_given_after_the_appointment(assistant):
    ready = assistant.appointment_reminders(
        minutes_before=15, now=datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc))
    assert ready == []


# -- the departure alert ------------------------------------------------------

def test_the_departure_time_is_not_guessed_without_a_route(assistant):
    ready = assistant.departure_reminders(now=datetime(2026, 12, 2, 8, 0))
    assert ready and ready[0]['leave_at'] is None
    assert 'not known' in ready[0]['text']


def test_the_departure_time_uses_the_route_estimate(assistant):
    ready = assistant.departure_reminders(travel_seconds=1800,
                                           now=datetime(2026, 12, 2, 8, 0))
    assert ready and ready[0]['leave_at'] is not None
    assert 'Leave now' not in ready[0]['text']
    assert ready[0]['leave_at'].strftime('%H:%M') in ready[0]['text']


def test_no_departure_is_given_when_the_time_has_already_passed(assistant):
    ready = assistant.departure_reminders(travel_seconds=7200,
                                           now=datetime(2026, 12, 2, 8, 0))
    assert ready == []


# -- the daily briefing -------------------------------------------------------

def test_the_briefing_says_what_is_next_and_what_is_late(assistant):
    briefing = assistant.daily_briefing(now=datetime(2026, 12, 2, 8, 0))
    assert 'Dentist' in briefing['text']
    assert 'past their date' in briefing['text']
    assert 'Call the bank' in briefing['text']


def test_the_briefing_counts_the_reminders_that_are_due_today(assistant, reminders):
    reminders.command('remind me at 18:00 call the clinic',
                      now=datetime(2026, 12, 2, 9, 0))
    briefing = assistant.daily_briefing(now=datetime(2026, 12, 2, 8, 0))
    assert '1 reminder(s) are due today.' in briefing['text']
