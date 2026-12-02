"""Deterministic runtime tests. No account, microphone, network or Qt required."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from concurrent.futures import ThreadPoolExecutor

from core.store import Store
from core.personal_runtime import PersonalRuntime,wall
from core.google.services import GoogleEvent,GoogleTask


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'history.sqlite3';self.store=Store(self.path)
        self.now=datetime(2026,12,2,8,tzinfo=timezone.utc)
        self.runtime=PersonalRuntime(self.store,now=lambda:self.now)
        self.runtime.configure({'timezone':'UTC'})

    def test_schedule_claim_ack_and_restart_never_replay(self):
        item=self.runtime.schedule('Call clinic',self.now)
        self.assertEqual(len(self.runtime.claim_due()),1)
        self.runtime.acknowledge(item['id'],outcome='ui_rendered',speech_requested=True)
        runtime=PersonalRuntime(Store(self.path),now=lambda:self.now)
        self.assertEqual(runtime.claim_due(),[])
        self.assertEqual(runtime.controls()[0]['outcome'],'ui_rendered')
        self.assertTrue(runtime.controls()[0]['speech_requested'])
        self.assertNotIn('heard',runtime.controls()[0])

    def test_unavailable_app_never_records_a_delivery(self):
        self.runtime.schedule('Morning',self.now)
        self.assertEqual(self.runtime.claim_due(available=False),[])
        self.assertEqual(self.runtime.controls()[0]['state'],'scheduled')
        self.now+=timedelta(hours=1)
        self.assertEqual(self.runtime.claim_due(),[])
        self.assertEqual(self.runtime.controls()[0]['state'],'missed')
        self.assertNotIn('presented_at',self.runtime.controls()[0])

    def test_crash_after_claim_requires_explicit_retry(self):
        item=self.runtime.schedule('Important',self.now)
        self.runtime.claim_due()
        runtime=PersonalRuntime(Store(self.path),now=lambda:self.now)
        self.assertEqual(runtime.claim_due(),[])
        self.assertEqual(runtime.controls()[0]['state'],'uncertain')
        runtime.control(item['id'],'retry',due=self.now+timedelta(minutes=1))
        self.now+=timedelta(minutes=1)
        self.assertEqual(len(runtime.claim_due()),1)

    def test_atomic_claim_across_two_scheduler_instances(self):
        self.runtime.schedule('One',self.now)
        other=PersonalRuntime(self.store,now=lambda:self.now)
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda runtime:runtime.claim_due(),[self.runtime,other]))
        self.assertEqual(sum(map(len,results)),1)

    def test_snooze_survives_cloud_refresh_and_dismiss_is_terminal(self):
        self.runtime.configure({'enabled':True})
        args=dict(key='event:x',cloud=True,expires=self.now.timestamp()+10000)
        item=self.runtime.schedule('A',self.now,**args)
        self.runtime.control(item['id'],'snooze',minutes=10)
        self.runtime.schedule('A',self.now,**args)
        self.assertEqual(self.runtime.claim_due(),[])
        self.now+=timedelta(minutes=10)
        self.assertEqual(len(self.runtime.claim_due()),1)
        self.runtime.acknowledge(item['id'],outcome='desktop_requested')
        self.runtime.control(item['id'],'dismiss')
        self.runtime.schedule('A',self.now,**args)
        self.assertEqual(self.runtime.claim_due(),[])

    def test_snoozed_cloud_alert_refreshes_freshness_without_losing_owner_time(self):
        self.runtime.configure({'enabled':True})
        item=self.runtime.schedule('Calendar',self.now,key='calendar',cloud=True,expires=self.now.timestamp()+60)
        self.runtime.control(item['id'],'snooze',minutes=20)
        self.now+=timedelta(minutes=19)
        self.runtime.schedule('Updated calendar',self.now,key='calendar',cloud=True,expires=self.now.timestamp()+900)
        self.now+=timedelta(minutes=1)
        ready=self.runtime.claim_due()
        self.assertEqual(len(ready),1)
        self.assertEqual(ready[0]['text'],'Updated calendar')

    def test_enabled_wake_is_local_and_disable_stops_it(self):
        self.runtime.configure({'enabled':True,'wake_time':'08:00'})
        self.runtime.ensure_wake();self.runtime.configure({'enabled':False})
        self.assertEqual(self.runtime.claim_due(),[])
        self.runtime.schedule('Manual still works',self.now)
        self.assertEqual(self.runtime.claim_due()[0]['text'],'Manual still works')

    def test_snapshot_schedules_appointment_deadline_and_email_once(self):
        self.runtime.configure({'enabled':True,'email_enabled':True,'deadline_time':'08:00'})
        event=GoogleEvent(identifier='e1',title='Clinic',start='2026-12-02T08:15:00Z',end='2026-12-02T09:00:00Z')
        snapshot={'Google Calendar':{'ok':True,'items':[event]},'Google Tasks':{'ok':True,'items':[
            GoogleTask(identifier='t1',title='Referral',due='2026-12-01')]},'Gmail':{'ok':True,'items':[
            {'id':'m1','subject':'Confirmation','from':'clinic','source_link':'m1'}]}}
        self.runtime.apply_snapshot(snapshot)
        first=self.runtime.claim_due()
        self.assertTrue({'appointment','deadline','email','briefing'}.issubset({x['kind'] for x in first}))
        for item in first:self.runtime.acknowledge(item['id'],outcome='ui_rendered')
        self.runtime.apply_snapshot(snapshot)
        self.assertEqual(self.runtime.claim_due(),[])
        self.runtime.apply_snapshot({'Google Calendar':{'ok':True,'items':[]},'Google Tasks':{'ok':False,'error':'offline'}})
        self.assertEqual(self.runtime.claim_due(),[])

    def test_snapshot_never_calls_maps_and_only_reads_connected_services(self):
        self.runtime.configure({'enabled':True,'email_enabled':True,'email_query':'from:clinic is:unread'})
        calls=[]
        services=SimpleNamespace(calendar_events=lambda **kw:calls.append(('calendar',kw)) or [],
            tasks=lambda **kw:calls.append(('tasks',kw)) or [],messages=lambda **kw:calls.append(('email',kw)) or [],
            travel_time=lambda **kw:self.fail('A background sync must not call paid Maps'))
        accounts=SimpleNamespace(connected=lambda service:service.value!='tasks')
        snapshot=self.runtime.snapshot(services,accounts)
        self.assertFalse(snapshot['Google Tasks']['ok'])
        self.assertEqual([x[0] for x in calls],['calendar','email'])
        self.assertEqual(calls[-1][1]['query'],'from:clinic is:unread')

    def test_stale_snapshot_does_not_deliver_a_cloud_alert(self):
        self.runtime.configure({'enabled':True})
        self.runtime.schedule('Old calendar',self.now,cloud=True,expires=self.now.timestamp()-1)
        self.assertEqual(self.runtime.claim_due(),[])

    def test_route_cache_must_match_event_and_expiry(self):
        self.runtime.configure({'enabled':True})
        event=GoogleEvent(identifier='e1',title='Clinic',start='2026-12-02T09:00:00Z',location='Clinic')
        snapshot={'Google Calendar':{'ok':True,'items':[event]}}
        self.runtime.apply_snapshot(snapshot)
        self.assertFalse(any(x['kind']=='departure' for x in self.runtime.controls()))
        self.store.set('personal:route:e1',dict(event_start=event.start,destination='Clinic',seconds=3600,
                                              expires=self.now.timestamp()+1800))
        self.runtime.apply_snapshot(snapshot)
        self.assertTrue(any(x['kind']=='departure' for x in self.runtime.claim_due()))

    def test_dst_spring_gap_rolls_forward_and_fall_fold_is_single(self):
        from datetime import date
        from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
        try:ZoneInfo('Europe/Paris')
        except ZoneInfoNotFoundError:self.skipTest('Named-zone data unavailable; system and UTC still work without it.')
        spring=wall(date(2026,3,29),'02:30','Europe/Paris')
        self.assertEqual(spring.hour,3)
        fall=wall(date(2026,10,25),'02:30','Europe/Paris')
        self.assertEqual(fall.fold,0)

    def test_invalid_timezone_and_clock_are_refused(self):
        with self.assertRaises(Exception):self.runtime.configure({'timezone':'Not/AZone'})
        with self.assertRaises(ValueError):self.runtime.configure({'wake_time':'25:00'})

    def test_local_and_cloud_history_share_existing_queue_storage(self):
        item=self.runtime.schedule('Call',self.now)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT status FROM jobs WHERE id=?',(item['id'],)).fetchone()[0],'scheduled')
            self.assertEqual(db.execute('SELECT kind FROM tasks WHERE id=?',(item['id'],)).fetchone()[0],'personal_reminder')

    def test_on_demand_reads_use_selected_calendar_list_and_local_priority(self):
        from core.personal_assistant import PersonalAssistant
        calls=[]
        services=SimpleNamespace(calendar_events=lambda **kw:calls.append(('calendar',kw)) or [],
            tasks=lambda **kw:calls.append(('tasks',kw)) or [GoogleTask(identifier='low',title='Low'),GoogleTask(identifier='high',title='High')])
        self.runtime.configure({'calendar_id':'selected-calendar','task_list':'selected-list'})
        self.store.set('personal:priority:high',9)
        assistant=PersonalAssistant(self.store,services)
        assistant.next_appointment(now=self.now)
        self.assertEqual([x.identifier for x in assistant.tasks(now=self.now)],['high','low'])
        self.assertEqual(calls[0][1]['calendar_id'],'selected-calendar')
        self.assertEqual(calls[1][1]['task_list'],'selected-list')

if __name__=='__main__':unittest.main()
