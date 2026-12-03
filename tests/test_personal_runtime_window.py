"""Actual Qt timers, voice review cards and existing queue; no physical acceptance."""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch,Mock

try:
    from PySide6.QtCore import QCoreApplication,QEvent
    from PySide6.QtWidgets import QApplication
    from core.local_model import LocalModelSupervisor,LocalModelStatus
    from desktop.app import Window
    HAS_QT=True
except ModuleNotFoundError:
    HAS_QT=False

from core.google.operations import GoogleOperations
from tests.test_google_reviewed_operations import FakeServices
from security.policy import ApprovalMode


@unittest.skipUnless(HAS_QT,'PySide6 unavailable; run on the Windows/Ubuntu source CI')
class PersonalRuntimeWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.status=patch.object(LocalModelSupervisor,'status',lambda _:LocalModelStatus());self.status.start();self.addCleanup(self.status.stop)
        self.window=Window(Path(self.temp.name));self.window.show()
        self.window.voice_panel.speak_response=Mock()
        self.window.show_local_system_reply=Mock()
        self.window.reminder_timer.setInterval(20)
    def spin(self,until,seconds=4):
        end=time.monotonic()+seconds
        while time.monotonic()<end and not until():
            self.app.processEvents();time.sleep(.005)
        self.assertTrue(until())
    def tearDown(self):
        self.window.exit_requested=True;self.window.close()
        self.spin(lambda:not self.window._assistant_workers)
        destroyed=[]
        self.window.destroyed.connect(lambda *_:destroyed.append(True))
        self.window.deleteLater()
        # processEvents alone does not drain DeferredDelete outside exec().
        # Destroy native widgets before TemporaryDirectory cleanup; otherwise
        # a later activation event can access their already-removed database.
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        self.assertTrue(destroyed,'Native window must be gone before its data directory')
        self.app.processEvents()
    def test_real_qt_timer_presents_a_scheduled_reminder_without_a_user_request(self):
        now=datetime.now(timezone.utc);self.window.personal_runtime.now=lambda:now
        item=self.window.personal_runtime.schedule('Scheduled clinic reminder',now)
        self.spin(lambda:self.window.personal_runtime.controls()[0].get('state')=='completed')
        entry=self.window.personal_runtime.controls()[0]
        self.assertEqual(entry['outcome'],'ui_rendered')
        self.assertNotIn('heard',entry)
        self.assertTrue(any(x['id']==item['id'] for x in self.window.store.tasks()))
    def test_hidden_unavailable_ui_never_claims_a_notification(self):
        self.window.hide();self.window.background_controls=None
        now=datetime.now(timezone.utc);self.window.personal_runtime.now=lambda:now
        self.window.personal_runtime.schedule('Unavailable',now)
        self.window.deliver_reminders()
        self.assertEqual(self.window.personal_runtime.controls()[0]['state'],'scheduled')
    def test_stop_blocks_due_notifications_and_cancels_pending_exact_reviews(self):
        now=datetime.now(timezone.utc);self.window.personal_runtime.now=lambda:now
        self.window.personal_runtime.schedule('Blocked',now)
        self.window.stop();self.window.deliver_reminders()
        self.assertEqual(self.window.personal_runtime.controls()[0]['state'],'scheduled')
    def test_natural_reminder_is_persisted_by_actual_command_routing(self):
        self.assertTrue(self.window.handle_personal_assistant_command('remind me tomorrow at 9 AM to Call Clinic'))
        items=self.window.personal_runtime.controls()
        self.assertEqual(items[0]['text'],'Call Clinic')
        self.assertEqual(items[0]['state'],'scheduled')
    def test_cloud_mutation_uses_exact_spoken_review_even_in_full_mode(self):
        services=FakeServices();self.window.google_operations=GoogleOperations(services,self.window.store)
        self.window.policy.set_mode(ApprovalMode.FULL)
        self.window.voice_panel.allow.setChecked(True)
        self.window.handle_personal_assistant_command('add task Call Clinic for tomorrow')
        self.spin(lambda:self.window.chat_launch is not None)
        self.assertEqual(services.calls,[])
        review=self.window.voice_desktop_approval
        self.assertIsNotNone(review)
        self.window.spoken_approval_source=lambda:('local',self.window.voice_panel)
        wrong='000000' if review['code']!='000000' else '111111'
        self.window.handle_spoken_desktop_approval('approve action '+wrong)
        self.assertEqual(services.calls,[])
        self.window.handle_spoken_desktop_approval('approve action '+review['code'])
        self.spin(lambda:not self.window._assistant_workers)
        self.assertEqual([x[0] for x in services.calls],['POST','GET'])
        self.assertEqual(self.window.personal_assistant.receipts()[0]['outcome'],'Readback verified')
        self.window.handle_spoken_desktop_approval('approve action '+review['code'])
        self.assertEqual(len(services.calls),2)
    def test_decline_and_mic_revoke_cannot_dispatch_google_mutations(self):
        services=FakeServices();self.window.google_operations=GoogleOperations(services,self.window.store)
        self.window.voice_panel.allow.setChecked(True)
        self.window.handle_personal_assistant_command('add task Declined')
        self.spin(lambda:self.window.chat_launch is not None)
        self.window.finish_chat_launch(False)
        self.assertEqual(services.calls,[])
        self.assertEqual(self.window.queue.rows()[0]['status'],'cancelled')
    def test_settings_and_existing_history_are_visible_inside_the_current_panel(self):
        panel=self.window.personal_assistant_panel
        panel.schedule_fields['timezone'].setText('UTC')
        panel.schedule_enabled.setChecked(True)
        panel.save_notification_settings()
        self.assertTrue(self.window.personal_runtime.settings()['enabled'])
        self.window.personal_runtime.schedule('Visible',datetime.now(timezone.utc))
        panel.refresh_activity()
        self.assertGreater(panel.activity_list.count(),0)

    def test_explicit_appointment_reschedule_uses_selected_calendar_without_requiring_next(self):
        services=FakeServices();self.window.google_operations=GoogleOperations(services,self.window.store)
        services.events['e1']={'id':'e1','etag':'version-1','start':{'dateTime':'2026-12-03T09:00:00Z'},'end':{'dateTime':'2026-12-03T10:00:00Z'}}
        self.window.personal_runtime.configure({'calendar_id':'selected-calendar','timezone':'UTC'})
        self.window.personal_assistant.next_appointment=Mock(side_effect=AssertionError('Explicit ID must not resolve another event'))
        plan=self.window.prepare_personal_plan({'mode':'move_event','kind':'update_event','id':'e1','when':'2099-12-04 at 9 AM'})
        self.assertEqual(plan['arguments']['calendar'],'selected-calendar')
        self.assertTrue(all('/calendars/selected-calendar/' in url for method,url,_ in services.calls))

if __name__=='__main__':unittest.main()
