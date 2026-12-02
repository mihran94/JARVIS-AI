"""The personal assistant: the day ahead, the receipts, and the voice.

WHAT IS COVERED
    * The voice commands, in English, in Tamil and in Tanglish.
    * A command has to be a complete utterance.
    * The daily briefing says what is next and what is late.
    * A receipt carries the source, the exact action, the outcome and the
      time, and never a secret.
    * Text that arrived in a message is a suggestion with a source link,
      never an instruction.
    * The Personal Assistant view is compact, in English, and lives with
      the other panels in the existing conversation — not as a new page.
"""
import json

import pytest

from core.google.accounts import GoogleService
from core.google.services import GoogleEvent, GoogleTask, Receipt
from core.personal_assistant import PersonalAssistant, Suggestion
from desktop.personal_assistant_commands import (
    BRIEFING, CALENDAR, CONNECT, DISCONNECT, LOCATION, NEXT_APPOINTMENT, TASKS,
    TRAVEL_TIME, parse_personal_command,
)


@pytest.fixture
def assistant(tmp_path):
    from core.store import Store

    store = Store(tmp_path / 'history.sqlite3')
    return PersonalAssistant(store)


class StubServices:
    """The Google services, with two appointments and two tasks."""

    def __init__(self):
        self.events = [
            GoogleEvent(identifier='e1', title='Dentist',
                        start='2026-12-02T09:00:00Z', end='2026-12-02T10:00:00Z',
                        source='Google Calendar'),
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


# -- the voice ----------------------------------------------------------------

@pytest.mark.parametrize('phrase', [
    'where am I',
    'Where am I?',
    'Hey Jarvis, where am I?',
    'நான் இப்ப எங்க இருக்கேன்?',
    'எங்கே இருக்கிறேன்?',
    'enna location?',
    'naan eppoi eppom?',
])
def test_where_am_i_is_understood_in_three_languages(phrase):
    assert parse_personal_command(phrase) == (LOCATION, '')


@pytest.mark.parametrize('phrase', [
    'what is my next appointment',
    'next appointment',
    'எடுத்த சந்திப்பு',
    'அடுத்த சந்திப்பு',
    'eppura appointment',
])
def test_the_next_appointment_is_understood(phrase):
    assert parse_personal_command(phrase) == (NEXT_APPOINTMENT, '')


@pytest.mark.parametrize('phrase', [
    'how long until my next appointment',
    'how long to my next meeting',
    'எடுத்த சந்திப்புக்கு எத்தனை',
    'eppura appointment eppoi eppathu',
])
def test_the_travel_time_is_understood(phrase):
    assert parse_personal_command(phrase) == (TRAVEL_TIME, '')


@pytest.mark.parametrize('phrase', [
    'brief me',
    'daily briefing',
    'என் நாள் சுருக்கம்',
    'brief ennaku',
])
def test_the_briefing_is_understood(phrase):
    assert parse_personal_command(phrase) == (BRIEFING, '')


@pytest.mark.parametrize('phrase', [
    'show my tasks',
    'என் பணிகள்',
    'enna tasks',
])
def test_the_tasks_are_understood(phrase):
    assert parse_personal_command(phrase) == (TASKS, '')


@pytest.mark.parametrize('phrase', [
    'show my calendar',
    'என் நாள் வரவிரிபு',
    'enna calendar',
])
def test_the_calendar_is_understood(phrase):
    assert parse_personal_command(phrase) == (CALENDAR, '')


@pytest.mark.parametrize('phrase', [
    'connect google calendar',
    'இணைக்கு calendar',
    'connect gmail',
])
def test_connecting_a_service_is_understood(phrase):
    action, service = parse_personal_command(phrase)
    assert action == CONNECT
    assert service in (GoogleService.CALENDAR, GoogleService.GMAIL)


@pytest.mark.parametrize('phrase', [
    'disconnect google calendar',
    'இணைப்பை நீக்கு gmail',
])
def test_disconnecting_a_service_is_understood(phrase):
    action, service = parse_personal_command(phrase)
    assert action == DISCONNECT
    assert service in (GoogleService.CALENDAR, GoogleService.GMAIL)


@pytest.mark.parametrize('phrase', [
    'where am I in the meeting room',
    'please show my tasks and also the calendar',
    'connect to the internet',
    'I wonder where am I',
])
def test_something_that_is_not_a_command_is_not_a_command(phrase):
    assert parse_personal_command(phrase) is None


# -- the day ------------------------------------------------------------------

def test_the_briefing_says_what_is_next_and_what_is_late(assistant):
    assistant.services = StubServices()
    from datetime import datetime

    briefing = assistant.daily_briefing(now=datetime(2026, 12, 2, 8, 0))
    assert 'Dentist' in briefing['text']
    assert 'past their date' in briefing['text']
    assert 'Call the bank' in briefing['text']


def test_the_next_appointment_is_the_soonest_one(assistant):
    assistant.services = StubServices()
    from datetime import datetime

    appointment = assistant.next_appointment(now=datetime(2026, 12, 2, 8, 0))
    assert appointment.title == 'Dentist'


def test_an_appointment_reminder_is_about_the_next_one(assistant):
    """The reminder is due once the lead time has passed, and not before."""
    assistant.services = StubServices()
    from datetime import datetime, timezone

    early = assistant.appointment_reminders(
        minutes_before=15, now=datetime(2026, 12, 2, 8, 40, tzinfo=timezone.utc))
    assert early == [], 'the reminder is not due yet'
    due = assistant.appointment_reminders(
        minutes_before=15, now=datetime(2026, 12, 2, 8, 50, tzinfo=timezone.utc))
    assert due and 'Dentist' in due[0]['text']


def test_the_departure_time_is_not_guessed(assistant):
    """Without a route estimate the leaving time is not invented."""
    assistant.services = StubServices()
    from datetime import datetime

    wanted = assistant.departure_reminders(now=datetime(2026, 12, 2, 8, 0))
    assert wanted and 'not known' in wanted[0]['text']


def test_the_departure_time_uses_the_route_estimate(assistant):
    assistant.services = StubServices()
    from datetime import datetime

    wanted = assistant.departure_reminders(travel_seconds=1800,
                                           now=datetime(2026, 12, 2, 8, 0))
    assert wanted and wanted[0]['leave_at'] is not None


def test_a_task_that_is_late_is_tracked(assistant):
    assistant.services = StubServices()
    from datetime import datetime

    late, due = assistant.track_task_deadlines(now=datetime(2026, 12, 2, 8, 0))
    assert [task.title for task in late] == ['Call the bank']
    assert [task.title for task in due] == ['Send the form']


# -- the receipts -------------------------------------------------------------

def test_a_receipt_carries_the_source_the_action_and_the_outcome(assistant):
    receipt = Receipt(action='Created the appointment "Dentist"',
                      outcome='the appointment is in the calendar',
                      source='Google Calendar', source_link='e1', at=1000.0,
                      details={'identifier': 'e1'})
    assistant.record(receipt)
    kept = assistant.receipts()[0]
    assert kept['source'] == 'Google Calendar'
    assert kept['source_link'] == 'e1'
    assert 'Dentist' in kept['action']
    assert kept['at'] == 1000.0


def test_a_receipt_never_keeps_a_secret(assistant):
    assistant.record(Receipt(action='Used the account',
                             outcome='done',
                             details={'access_token': 'at-secret'}))
    kept = json.dumps(assistant.receipts())
    assert 'at-secret' not in kept
    assert 'redacted' in kept


def test_the_receipts_are_kept_in_order(assistant):
    assistant.record(Receipt(action='first', outcome='ok'))
    assistant.record(Receipt(action='second', outcome='ok'))
    assert [row['action'] for row in assistant.receipts()][:2] == ['second', 'first']


# -- what a message suggests ---------------------------------------------------

def test_a_message_suggests_but_never_commands(assistant):
    message = {'subject': 'Dentist appointment on 2026-12-02 at 10:00',
               'snippet': 'Please remind me to bring the referral form.',
               'source': 'Gmail', 'source_link': 'm1'}
    suggestions = assistant.suggestions_from_message(message)
    kinds = {suggestion.kind for suggestion in suggestions}
    assert 'appointment' in kinds
    assert 'task' in kinds
    for suggestion in suggestions:
        assert suggestion.source_link == 'm1'
        assert suggestion.source == 'Gmail'


def test_a_message_with_nothing_in_it_suggests_nothing(assistant):
    message = {'subject': 'Newsletter', 'snippet': 'Read our latest offers.',
               'source': 'Gmail', 'source_link': 'm2'}
    assert assistant.suggestions_from_message(message) == []


def test_a_suggestion_is_never_carried_out_on_its_own(assistant):
    """A suggestion is data. Only the owner can turn it into an action."""
    message = {'subject': 'Meeting on 2026-12-02', 'snippet': 'join the call',
               'source': 'Gmail', 'source_link': 'm3'}
    suggestions = assistant.suggestions_from_message(message)
    assert all(isinstance(suggestion, Suggestion) for suggestion in suggestions)
    assert assistant.receipts() == []


# -- the view -----------------------------------------------------------------

def test_the_personal_assistant_view_is_reachable_from_the_hud_menu(tmp_path):
    """The owner can open it from the JARVIS menu, in the existing shell."""
    from PySide6.QtWidgets import QApplication, QPushButton

    from desktop.app import Window

    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    try:
        shell = window.prime_shell
        entry = [button for button in shell.findChildren(QPushButton)
                 if button.text() == 'Personal Assistant']
        assert entry, 'the JARVIS menu has no Personal Assistant entry'
        entry[0].click()
        app.processEvents()
        assert window.pages.currentWidget() is window.prime_chat
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_the_personal_assistant_view_is_compact_and_in_english(tmp_path):
    from PySide6.QtWidgets import QApplication

    from desktop.app import Window

    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    try:
        panel = window.personal_assistant_panel
        assert panel.accessibleName() == 'Personal Assistant'
        labels = [label.text() for label in panel.findChildren(type(
            panel.appointment_label))]
        assert all('Tamil' not in label and 'தமிழ்' not in label for label in labels)
        # The view lives with the other panels in the conversation.
        assert 'Personal Assistant' in window.prime_chat.task_panels
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
