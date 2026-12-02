"""Bounded human language, dates, missing-slot clarification and no embedded actions."""
from datetime import datetime,timezone
import unittest
from desktop.personal_tasks import parse_management,when
from desktop.personal_assistant_commands import parse_personal_command,BRIEFING,NEXT_APPOINTMENT


class PersonalTaskCommandsTests(unittest.TestCase):
    def parse(self,text):return parse_management(text,datetime(2026,12,2,12,tzinfo=timezone.utc),'UTC')
    def test_reminder_uses_future_time_and_preserves_original_content(self):
        command=self.parse('Hey Jarvis, remind me tomorrow at 9 AM to Call the Clinic')
        self.assertEqual(command['due'].isoformat(),'2026-12-03T09:00:00+00:00')
        self.assertEqual(command['text'],'Call the Clinic')
    def test_tamil_and_tanglish_reminders_route_to_the_same_runtime(self):
        for text in ['நினைவூட்டு நாளை 09:00 பற்றி மருத்துவரை அழை','nyabagam pannu naalai 09:00 to Clinic call']:
            command=self.parse(text)
            self.assertEqual(command['mode'],'local')
            self.assertEqual(command['due'].day,3)
    def test_task_create_and_complete_remain_inert_proposals(self):
        command=self.parse('Add a new task Call clinic for tomorrow')
        self.assertEqual(command['mode'],'write')
        self.assertEqual(command['arguments']['values']['due'],'2026-12-03T00:00:00Z')
        self.assertEqual(self.parse('mark task task-123 complete')['arguments']['id'],'task-123')
    def test_ambiguous_titles_and_task_identity_get_clarification(self):
        self.assertEqual(self.parse('Add a new task for tomorrow')['mode'],'clarify')
        self.assertEqual(self.parse('Mark this task complete')['mode'],'clarify')
        self.assertEqual(self.parse('Prepare an email reply')['mode'],'clarify')
    def test_move_appointment_retains_explicit_friday_for_review(self):
        command=self.parse('Move my appointment to Friday')
        self.assertEqual(command['mode'],'move_event')
        self.assertEqual(command['id'],'next')
        self.assertEqual(when(command['when'],datetime(2026,12,2,12,tzinfo=timezone.utc),'UTC','09:00').day,4)
    def test_snooze_and_cancellation(self):
        self.assertEqual(self.parse('snooze for 10 minutes'),dict(mode='control',kind='snooze',id='last',minutes=10))
        self.assertEqual(self.parse('cancel reminder abc123')['id'],'abc123')
    def test_quoted_embedded_or_negated_actions_never_execute(self):
        for text in ['do not add task Clinic for tomorrow','someone said add task Clinic for tomorrow','"add task Clinic for tomorrow"']:
            self.assertIsNone(self.parse(text))
    def test_important_email_and_history_are_reads(self):
        self.assertEqual(self.parse('Read my important emails')['mode'],'read')
        self.assertEqual(self.parse('Show what you completed today')['kind'],'history')
    def test_explicit_traffic_request_still_needs_review(self):
        self.assertEqual(self.parse('traffic to my next appointment')['mode'],'route')
        self.assertTrue(self.parse('traffic to my next appointment')['traffic'])
    def test_existing_tamil_tanglish_read_aliases_reach_real_actions(self):
        self.assertEqual(parse_personal_command('enakku innikku enna velai irukku')[0],BRIEFING)
        self.assertEqual(parse_personal_command('என்னுடைய அடுத்த appointment எப்போது?')[0],NEXT_APPOINTMENT)
    def test_invalid_or_past_times_are_not_guessed(self):
        with self.assertRaises(ValueError):self.parse('remind me today at 9 AM to Clinic')
        with self.assertRaises(ValueError):self.parse('remind me tomorrow at 25:00 to Clinic')
    def test_existing_24_hour_reminder_and_custom_alarm_labels_are_preserved(self):
        now=datetime(2026,12,2,8,tzinfo=timezone.utc)
        reminder=parse_management('remind me at 18:00 call the clinic',now=now,zone='UTC')
        self.assertEqual(reminder['text'],'call the clinic')
        self.assertEqual(reminder['due'].hour,18)
        alarm=parse_management('alarm tomorrow 07:00 Take medication',now=now,zone='UTC')
        self.assertEqual(alarm['kind'],'alarm');self.assertEqual(alarm['text'],'Take medication')
        self.assertEqual(alarm['due'].day,3)

if __name__=='__main__':unittest.main()
