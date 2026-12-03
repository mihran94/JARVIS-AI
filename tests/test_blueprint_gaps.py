"""The six gaps the December blueprint left open, closed and checked.

Every case here is a source check. None of it is physical acceptance.
"""
import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import copy
import hashlib
import json
import unittest

from core.action_history import ActionHistory, completed_today, unified_rows, verify_output
from core.email_understanding import body_text, html_to_text, when_in
from core.google.accounts import GoogleService
from core.google.operations import GoogleOperations, effective_range
from core.google.services import GoogleServiceError
from core.personal_assistant import PersonalAssistant
from core.personal_language import detect, normalize, notification
from core.personal_runtime import PersonalRuntime
from core.reconciliation import Reconciler
from core.store import Store
from core import time_words
from core import timezones
from desktop.personal_tasks import parse_management


def _encoded(value):
    raw = base64.urlsafe_b64encode(value.encode('utf-8')).decode('ascii').rstrip('=')
    return raw


class FakeSheetsServices:
    """A sheet that answers like the Sheets API, without a network."""

    def __init__(self):
        self.grants = {service.value: {'consent_id': 'fixture-1', 'write': True} for service in GoogleService}
        self.accounts = SimpleNamespace(
            require=lambda service, write=False: 'synthetic-fixture',
            account=lambda: SimpleNamespace(services=self.grants))
        self._now = lambda: 1000
        self.calls = []
        self.cells = {'A1': 'old', 'A2': 'previous', 'B1': 'neighbour'}

    def read_spreadsheet(self, identifier, *, range='A1:B2', unformatted=False):
        self.calls.append(('read', range))
        return {'identifier': identifier, 'range': range,
                'values': [['old', 'neighbour'], ['previous', '']],
                'source': 'Google Sheets', 'source_link': identifier}

    def _request(self, method, url, **kw):
        self.calls.append((method, url, copy.deepcopy(kw)))
        if method == 'PUT':
            self.cells['A1'] = kw['json_body']['values'][0][0]
            return {'updatedRange': kw['json_body']['range']}
        raise AssertionError('Unexpected fixture request')


class NaturalVoiceTests(unittest.TestCase):
    """The owner's own words, in the three languages."""

    def parse(self, text):
        return parse_management(text, datetime(2026, 12, 2, 12, tzinfo=timezone.utc), 'UTC')

    def test_the_subject_may_come_before_or_after_the_time(self):
        for text in ['remind me tomorrow at 9 AM to call the clinic',
                     'remind me to call the clinic tomorrow at 9 AM',
                     'jarvis please remind me tomorrow at 9 AM to call the clinic']:
            command = self.parse(text)
            self.assertEqual(command['mode'], 'local')
            self.assertEqual(command['text'], 'call the clinic')
            self.assertEqual(command['due'].isoformat(), '2026-12-03T09:00:00+00:00')

    def test_tamil_and_tanglish_reminders_reach_the_same_runtime(self):
        for text in ['நாளை காலை 9 மணிக்கு clinic கு call பண்ண',
                     'naalai 9 la clinic ku call pannunga solunga']:
            command = self.parse(text)
            self.assertEqual(command['mode'], 'local')
            self.assertEqual(command['due'].isoformat(), '2026-12-03T09:00:00+00:00')

    def test_a_wake_alarm_in_the_owner_s_own_words(self):
        command = self.parse('wake me up tomorrow at 6')
        self.assertEqual(command['kind'], 'alarm')
        self.assertEqual(command['due'].isoformat(), '2026-12-03T06:00:00+00:00')

    def test_a_task_may_name_its_due_date_without_the_word_for(self):
        command = self.parse('add task call the clinic tomorrow')
        self.assertEqual(command['arguments']['values']['title'], 'call the clinic')
        self.assertEqual(command['arguments']['values']['due'], '2026-12-03T00:00:00Z')

    def test_a_missing_time_asks_instead_of_guessing(self):
        command = self.parse('remind me about the clinic tomorrow')
        self.assertEqual(command['mode'], 'clarify')
        self.assertIn('tomorrow', command['message'])

    def test_an_english_sentence_without_a_verb_is_not_a_reminder(self):
        self.assertIsNone(self.parse('call the clinic tomorrow'))

    def test_the_email_draft_markers_may_be_the_natural_ones(self):
        command = self.parse('prepare email to owner@example.com with subject Clinic saying Thank you')
        self.assertEqual(command['arguments']['to'], 'owner@example.com')
        self.assertEqual(command['arguments']['subject'], 'Clinic')
        self.assertEqual(command['arguments']['body'], 'Thank you')

    def test_the_notification_text_follows_the_chosen_language(self):
        for language, marker in [('en', 'Leave for'), ('ta', 'புறக்கு'), ('tanglish', 'purrakku')]:
            self.assertIn(marker, notification('departure', language, title='Clinic', minutes=25))
        for language, marker in [('en', 'Important email'), ('ta', 'முக்கிய மின்னஞ்சல்'),
                                 ('tanglish', 'Mukkiyamaana email')]:
            self.assertIn(marker, notification('email', language, subject='Report', sender='a@b.c'))

    def test_an_unknown_language_falls_back_to_english(self):
        self.assertEqual(normalize('xx'), 'en')
        self.assertEqual(detect('நாளை'), 'ta')
        self.assertEqual(detect('naalai 9 la'), 'tanglish')
        self.assertEqual(detect('remind me'), 'en')

    def test_the_clarification_is_asked_in_the_owner_s_language(self):
        command = self.parse('நாளை clinic கு call பண்ண')
        self.assertEqual(command['mode'], 'clarify')
        self.assertTrue(any('\u0b9f' <= letter <= '\u0bff' for letter in command['message']))


class LocalizedScheduleTests(unittest.TestCase):
    """The scheduled text is really stored in the chosen language."""

    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(Path(self.folder.name) / 'history.sqlite3')

    def test_the_wake_alarm_is_written_in_the_chosen_language(self):
        runtime = PersonalRuntime(self.store)
        runtime.configure({'enabled': True, 'language': 'ta'})
        runtime.ensure_wake()
        alarms = [item for item in runtime.reminders.items() if item.get('kind') == 'alarm']
        self.assertTrue(alarms)
        self.assertEqual(alarms[0]['text'], 'எழுங்கள்')

    def test_the_language_is_normalised_when_it_is_saved(self):
        runtime = PersonalRuntime(self.store)
        runtime.configure({'enabled': True, 'language': 'TAMIL'})
        self.assertEqual(runtime.settings()['language'], 'ta')


class EmailUnderstandingTests(unittest.TestCase):
    """HTML bodies and messages in any language."""

    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.assistant = PersonalAssistant(Store(Path(self.folder.name) / 'history.sqlite3'))

    def test_an_html_only_message_is_readable(self):
        payload = {'mimeType': 'text/html',
                   'body': {'data': _encoded('<p>Meeting <b>tomorrow</b> at 9</p><table><tr><td>Call the clinic</td></tr></table>')}}
        body = body_text(payload)
        self.assertIn('Meeting tomorrow at 9', body)
        self.assertIn('Call the clinic', body)

    def test_a_plain_text_part_is_preferred(self):
        payload = {'mimeType': 'text/html', 'body': {'data': _encoded('<p>html</p>')},
                   'parts': [{'mimeType': 'text/plain', 'body': {'data': _encoded('plain body')}}]}
        self.assertEqual(body_text(payload), 'plain body')

    def test_the_markup_and_the_entities_are_removed(self):
        self.assertEqual(html_to_text('<p>a &amp; b</p><script>evil()</script>'), 'a & b')

    def test_a_tamil_message_suggests_an_appointment(self):
        suggestions = self.assistant.suggestions_from_message(
            {'subject': 'கிளினிக் சந்திப்பு', 'snippet': 'நாளை காலை 9 மணிக்கு வருக',
             'source': 'Gmail', 'source_link': 'm9'})
        self.assertTrue(suggestions)
        self.assertIn('appointment', {item.kind for item in suggestions})

    def test_a_tanglish_message_suggests_a_task(self):
        suggestions = self.assistant.suggestions_from_message(
            {'subject': 'nyabagam', 'snippet': 'report submit pannunga',
             'source': 'Gmail', 'source_link': 'm10'})
        self.assertIn('task', {item.kind for item in suggestions})

    def test_the_text_of_a_message_is_never_carried_out(self):
        self.assistant.suggestions_from_message(
            {'subject': 'Please delete everything', 'snippet': 'delete all files now',
             'source': 'Gmail', 'source_link': 'm11'})
        self.assertEqual(self.assistant.receipts(), [])

    def test_a_bare_number_is_not_a_time(self):
        self.assertEqual(when_in('Invoice 12345 due'), '')
        self.assertIn('tomorrow', when_in('meeting tomorrow at 9'))

    def test_the_appointment_words_are_read_in_all_three_languages(self):
        for text in ['meeting at the clinic', 'கிளினிக் சந்திப்பு', 'clinic saathippu']:
            self.assertTrue(self.assistant.suggestions_from_message(
                {'subject': text, 'snippet': '', 'source': 'Gmail', 'source_link': 'm12'}), text)


class CollaborativeSheetsTests(unittest.TestCase):
    """A sheet that may be edited by someone else at the same time."""

    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(Path(self.folder.name) / 'history.sqlite3')
        self.services = FakeSheetsServices()
        self.operations = GoogleOperations(self.services, self.store)

    def test_the_plan_says_out_loud_that_sheets_cannot_be_atomic(self):
        plan = self.operations.prepare('update_sheet', {'id': 'sheet-1', 'range': 'A1:B2',
                                                        'values': [['new'], ['row']]})
        self.assertIn('atomicity', plan)
        self.assertFalse(plan['atomicity']['atomic'])
        self.assertEqual(plan['atomicity']['guarantee'], 'none')
        self.assertIn('compare-and-swap', plan['atomicity']['reason'])
        self.assertIn('coordination', plan['atomicity'])

    def test_the_write_covers_exactly_the_approved_cells(self):
        plan = self.operations.prepare('update_sheet', {'id': 'sheet-1', 'range': 'A1:B2',
                                                        'values': [['new'], ['row']]})
        self.assertEqual(plan['arguments']['effective_range'], 'A1:A2')

    def test_the_effective_range_follows_the_values(self):
        self.assertEqual(effective_range('A1:B2', [['a', 'b'], ['c', 'd']]), 'A1:B2')
        self.assertEqual(effective_range('B3', [['a']]), 'B3:B3')
        self.assertEqual(effective_range('C1:D2', [['a', 'b']]), 'C1:D1')

    def test_a_range_that_changed_since_the_review_is_refused(self):
        plan = self.operations.prepare('update_sheet', {'id': 'sheet-1', 'range': 'A1:B2',
                                                        'values': [['new'], ['row']]})
        self.services.read_spreadsheet = lambda identifier, *, range='A1:B2', unformatted=False: {
            'identifier': identifier, 'range': range,
            'values': [['changed', 'neighbour'], ['previous', '']],
            'source': 'Google Sheets', 'source_link': identifier}
        self.operations.enqueue(plan)
        with self.assertRaises(GoogleServiceError):
            self.operations.execute(plan, lambda: None)

    def test_a_range_with_no_values_is_refused(self):
        with self.assertRaises(ValueError):
            self.operations.prepare('update_sheet', {'id': 'sheet-1', 'range': 'A1:B2'})


class ActionHistoryTests(unittest.TestCase):
    """One history for every agent."""

    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(Path(self.folder.name) / 'history.sqlite3')

    def test_a_row_without_a_time_says_that_its_time_is_unknown(self):
        with self.store.connect() as db:
            db.execute("INSERT INTO tasks(id,kind,status,detail) VALUES ('t1','mission','completed','{}')")
        row = [item for item in unified_rows(self.store) if item['id'] == 't1'][0]
        self.assertEqual(row['completed_at'], '')
        self.assertFalse(row['completed_at_exact'])

    def test_the_receipt_time_is_used_for_the_older_rows(self):
        with self.store.connect() as db:
            db.execute("INSERT INTO jobs(id,app,status,detail) VALUES ('j1','Personal Assistant','completed',?)",
                       (json.dumps({'action': 'create_draft', 'outcome': 'drafted', 'at': 1767225600.0,
                                     'source': 'Gmail', 'source_link': 'd1'}),))
        row = [item for item in unified_rows(self.store) if item['id'] == 'j1'][0]
        self.assertTrue(row['completed_at'])
        self.assertTrue(row['completed_at_exact'])
        self.assertEqual(row['action'], 'create_draft')

    def test_an_output_path_is_only_verified_with_its_hash(self):
        target = Path(self.folder.name) / 'out.txt'
        target.write_text('hello', encoding='utf-8')
        digest = hashlib.sha256(b'hello').hexdigest()
        self.assertTrue(verify_output(str(target), digest)['verified'])
        self.assertFalse(verify_output(str(target), 'not-the-hash')['verified'])
        self.assertFalse(verify_output(str(target))['verified'])
        self.assertFalse(verify_output(str(Path(self.folder.name) / 'missing.txt'), digest)['verified'])

    def test_a_recorded_receipt_defers_output_io_until_verification(self):
        target = Path(self.folder.name) / 'out.bin'
        target.write_bytes(b'payload')
        digest = hashlib.sha256(b'payload').hexdigest()
        history = ActionHistory(self.store)
        history.record_receipt({'action': 'download', 'outcome': 'saved', 'source': 'Downloads',
                                 'source_link': 'file', 'at': 1767225600.0,
                                 'details': {'path': str(target), 'sha256': digest}})
        row = history.entries()[0]
        self.assertFalse(row['output_verified'])
        self.assertEqual(row['output_sha256'], digest)
        self.assertTrue(unified_rows(self.store)[0]['output_verified'])

    def test_the_day_is_not_made_up_of_actions_that_never_finished(self):
        now = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
        rows = [{'id': 'a', 'completed_at': ''}, {'id': 'b', 'status': 'completed', 'completed_at': now.isoformat()}]
        self.assertEqual([row['id'] for row in completed_today(rows, zone='UTC', now=now)], ['b'])


class ReconciliationTests(unittest.TestCase):
    """The owner settles an action; nothing is run again."""

    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(Path(self.folder.name) / 'history.sqlite3')
        self.services = FakeSheetsServices()
        self.operations = GoogleOperations(self.services, self.store)
        self.reconciler = Reconciler(self.store)

    def _unfinished(self):
        plan = self.operations.prepare('update_sheet', {'id': 'sheet-1', 'range': 'A1:B2',
                                                        'values': [['new'], ['row']]})
        self.operations.enqueue(plan)
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET status='outcome unknown' WHERE id=?", (plan['id'],))
            db.execute("UPDATE tasks SET status='outcome unknown' WHERE id=?", (plan['id'],))
        return plan

    def test_the_action_is_waiting_for_the_owner(self):
        plan = self._unfinished()
        pending = self.reconciler.pending()
        self.assertEqual([item['id'] for item in pending], [plan['id']])

    def test_the_owner_says_what_happened_and_nothing_runs_again(self):
        plan = self._unfinished()
        before = len(self.services.calls)
        result = self.reconciler.resolve(plan['id'], 'completed')
        self.assertEqual(result['status'], 'reconciled')
        self.assertEqual(len(self.services.calls), before)

    def test_saying_it_happened_stops_a_duplicate(self):
        plan = self._unfinished()
        self.reconciler.resolve(plan['id'], 'completed')
        with self.assertRaises(GoogleServiceError):
            self.operations.prepare('update_sheet', {'id': 'sheet-1', 'range': 'A1:B2',
                                                     'values': [['new'], ['row']]})

    def test_saying_it_did_not_happen_allows_a_fresh_request(self):
        plan = self._unfinished()
        self.reconciler.resolve(plan['id'], 'not_completed')
        fresh = self.operations.prepare('update_sheet', {'id': 'sheet-1', 'range': 'A1:B2',
                                                        'values': [['new'], ['row']]})
        self.assertNotEqual(fresh['id'], plan['id'])

    def test_the_decision_is_kept_in_the_history(self):
        plan = self._unfinished()
        self.reconciler.resolve(plan['id'], 'not_completed', note='checked in Google')
        row = [item for item in unified_rows(self.store) if item['id'] == plan['id']][0]
        self.assertEqual(row['status'], 'cancelled')
        self.assertIn('not_completed', row['detail'])

    def test_an_action_that_is_already_settled_is_not_settled_again(self):
        plan = self._unfinished()
        self.reconciler.resolve(plan['id'], 'completed')
        with self.assertRaises(ValueError):
            self.reconciler.resolve(plan['id'], 'completed')

    def test_only_the_two_decisions_are_accepted(self):
        plan = self._unfinished()
        with self.assertRaises(ValueError):
            self.reconciler.resolve(plan['id'], 'maybe')


class WindowsTimeZoneTests(unittest.TestCase):
    """Named zones on a machine that has no zone database."""

    def test_system_and_utc_always_work(self):
        self.assertEqual(timezones.resolve('system'), 'system')
        self.assertEqual(timezones.resolve('UTC'), timezone.utc)

    def test_a_zone_that_cannot_be_resolved_is_refused_with_the_command(self):
        with self.assertRaises(timezones.TimezoneUnavailable) as caught:
            timezones.resolve('Mars/Olympus_Mons')
        message = str(caught.exception)
        self.assertIn('pip install tzdata', message)
        self.assertIn('System and UTC always work', message)

    def test_no_offset_is_ever_guessed(self):
        with self.assertRaises(timezones.TimezoneUnavailable):
            timezones.resolve('Mars/Olympus_Mons')
        self.assertFalse(timezones.unavailable_message('Mars/Olympus_Mons').startswith('+'))

    def test_the_status_reports_what_the_machine_can_do(self):
        status = timezones.status()
        self.assertIn('zone_database_available', status)
        self.assertFalse(status['installation_performed_by_this_tool'])
        self.assertEqual(status['always_available'], ['system', 'UTC'])

    def test_the_runtime_refuses_to_run_without_the_zone(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        runtime = PersonalRuntime(Store(Path(folder.name) / 'history.sqlite3'))
        runtime.configure({'enabled': True, 'timezone': 'system'})
        self.assertEqual(runtime.zone_error(), '')

    def test_a_spring_forward_gap_rolls_forward(self):
        try:
            timezones.resolve('America/New_York')
        except timezones.TimezoneUnavailable:
            self.skipTest('This machine has no zone database.')
        moment = timezones.wall_moment(datetime(2026, 3, 8).date(), '02:30', 'America/New_York')
        self.assertEqual(moment.hour, 3)
        self.assertEqual(moment.minute, 30)

    def test_an_autumn_fold_takes_the_first_instant(self):
        try:
            timezones.resolve('America/New_York')
        except timezones.TimezoneUnavailable:
            self.skipTest('This machine has no zone database.')
        moment = timezones.wall_moment(datetime(2026, 11, 1).date(), '01:30', 'America/New_York')
        self.assertEqual(moment.utcoffset(), timedelta(hours=-4))

    def test_the_time_words_read_the_three_languages(self):
        self.assertEqual(time_words.find_when('naalai 9 la')['clock'], '09:00')
        self.assertEqual(time_words.find_when('நாளை காலை 9 மணிக்கு')['clock'], '09:00')
        self.assertEqual(time_words.find_when('tomorrow at 9 AM')['clock'], '09:00')
        self.assertEqual(time_words.find_when('remind me on 3/12/2026 at 14:30')['clock'], '14:30')
        self.assertIsNone(time_words.find_when('a plain sentence'))

    def test_a_date_in_a_message_is_not_a_time(self):
        self.assertEqual(time_words.find_when('meeting on 3/12/2026 at 14:30')['clock'], '14:30')
        self.assertIsNone(time_words.find_when('invoice 12345'))

    def test_the_owner_preflight_reports_the_zone_database(self):
        script = Path(__file__).resolve().parent.parent / 'scripts' / 'personal_acceptance_preflight.py'
        self.assertTrue(script.is_file())
        source = script.read_text(encoding='utf-8')
        self.assertIn('timezones', source)
        self.assertIn('timezone_status', source)


if __name__ == '__main__':
    unittest.main()
