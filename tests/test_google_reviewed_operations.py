"""No-network tests of exact plan identity, single dispatch and verified writes."""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import copy
import unittest
from core.store import Store
from core.google.operations import GoogleOperations
from core.google.services import GoogleServiceError
from core.google.accounts import GoogleService,GoogleAccounts,GoogleAccountError
from security.policy import Policy,Action,Denied


class FakeServices:
    def __init__(self):
        self.grants={service.value:{'consent_id':'fixture-1','write':True} for service in GoogleService}
        self.accounts=SimpleNamespace(require=lambda service,write=False:'synthetic-fixture',account=lambda:SimpleNamespace(services=self.grants))
        self._now=lambda:1000
        self.calls=[];self.events={};self.tasks_data={}
    def calendar_events(self,**kw):return []
    def _request(self,method,url,**kw):
        self.calls.append((method,url,copy.deepcopy(kw)))
        target=self.events if '/events' in url else self.tasks_data
        if method=='POST':
            value=copy.deepcopy(kw['json_body']);identifier=value.get('id','task-one')
            value.update(id=identifier,etag='version-1');target[identifier]=value
            return copy.deepcopy(value)
        identifier=url.rsplit('/',1)[1]
        if method=='GET':return copy.deepcopy(target[identifier])
        if method=='PATCH':
            if kw.get('headers',{}).get('If-Match')!=target[identifier]['etag']:
                raise GoogleServiceError('Google refused the request (412).')
            target[identifier].update(kw['json_body']);target[identifier]['etag']='version-2'
            return copy.deepcopy(target[identifier])
        if method=='DELETE':target[identifier]['status']='cancelled';return {}
        raise AssertionError('Unexpected fixture request')


class ReviewedOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/'history.sqlite3');self.services=FakeServices()
        self.operations=GoogleOperations(self.services,self.store)

    def test_preparing_and_queuing_a_task_never_writes_to_google(self):
        plan=self.operations.prepare('create_task',{'values':{'title':'Clinic','due':'2026-12-03T00:00:00Z'}})
        self.operations.enqueue(plan)
        self.assertEqual(self.services.calls,[])
        self.operations.cancel(plan['id'])
        with self.assertRaises(GoogleServiceError):self.operations.execute(plan,lambda:None)
        self.assertEqual(self.services.calls,[])

    def test_one_approved_task_write_and_readback_cannot_replay(self):
        plan=self.operations.prepare('create_task',{'values':{'title':'Clinic'}});self.operations.enqueue(plan)
        policy=Policy();ticket=policy.ticket();action=Action('mission_tool',str(plan),digest=plan['digest'])
        with self.assertRaises(Denied):policy.execute(action,'missing',lambda:self.operations.execute(plan,lambda:None))
        grant=policy.approve(action,lambda _:True)
        receipt=policy.execute(action,grant,lambda:self.operations.execute(plan,lambda:policy.check(ticket)))
        self.assertEqual(receipt.source,'Google Tasks')
        self.assertEqual([x[0] for x in self.services.calls],['POST','GET'])
        with self.assertRaises(GoogleServiceError):self.operations.execute(plan,lambda:None)
        self.assertEqual(len(self.services.calls),2)

    def test_tampered_plan_is_refused_before_any_external_write(self):
        plan=self.operations.prepare('create_task',{'values':{'title':'Original'}});self.operations.enqueue(plan)
        plan['arguments']['values']['title']='Changed'
        with self.assertRaises(GoogleServiceError):self.operations.execute(plan,lambda:None)
        self.assertEqual(self.services.calls,[])

    def test_ambiguous_network_write_is_not_retryable(self):
        plan=self.operations.prepare('create_task',{'values':{'title':'Clinic'}});self.operations.enqueue(plan)
        def fail(*args,**kwargs):raise TimeoutError('synthetic timeout after admission')
        self.services._request=fail
        with self.assertRaises(TimeoutError):self.operations.execute(plan,lambda:None)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT status FROM jobs WHERE id=?',(plan['id'],)).fetchone()[0],'outcome unknown')
        with self.assertRaises(GoogleServiceError):self.operations.execute(plan,lambda:None)

    def test_changed_task_version_needs_a_new_review(self):
        self.services.tasks_data['t1']={'id':'t1','title':'Old','etag':'version-1'}
        plan=self.operations.prepare('update_task',{'id':'t1','values':{'title':'New'}})
        self.operations.enqueue(plan);self.services.tasks_data['t1']['etag']='competing-edit'
        with self.assertRaises(GoogleServiceError):self.operations.execute(plan,lambda:None)
        self.assertFalse(any(x[0]=='PATCH' for x in self.services.calls))

    def test_matching_uncertain_create_is_not_silently_prepared_again(self):
        arguments={'values':{'title':'Clinic'}}
        plan=self.operations.prepare('create_task',arguments);self.operations.enqueue(plan)
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET status='outcome unknown' WHERE id=?",(plan['id'],))
        with self.assertRaises(GoogleServiceError):self.operations.prepare('create_task',arguments)
        self.assertEqual(self.services.calls,[])

    def test_calendar_create_uses_stable_id_and_verified_times(self):
        values={'summary':'Clinic','start':{'dateTime':'2026-12-03T09:00:00+01:00'},'end':{'dateTime':'2026-12-03T10:00:00+01:00'}}
        plan=self.operations.prepare('create_event',{'values':values});self.operations.enqueue(plan)
        receipt=self.operations.execute(plan,lambda:None)
        self.assertEqual(receipt.source_link,plan['id'])
        self.assertEqual(self.services.events[plan['id']]['summary'],'Clinic')
        self.assertEqual([x[0] for x in self.services.calls],['POST','GET'])

    def test_restart_retains_ambiguous_plan_and_refuses_duplicate_external_create(self):
        arguments={'values':{'title':'Clinic'}}
        plan=self.operations.prepare('create_task',arguments);self.operations.enqueue(plan)
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET status='running' WHERE id=?",(plan['id'],))
            db.execute("UPDATE tasks SET status='running' WHERE id=?",(plan['id'],))
        reopened=Store(self.store.path)
        recovered=GoogleOperations(self.services,reopened)
        with self.assertRaisesRegex(GoogleServiceError,'uncertain outcome'):
            recovered.prepare('create_task',arguments)
        with self.assertRaises(GoogleServiceError):recovered.execute(plan,lambda:None)
        self.assertEqual(self.services.calls,[])

    def test_restart_cancels_unapproved_reviews_and_invalid_legacy_history_fails_closed(self):
        plan=self.operations.prepare('create_task',{'values':{'title':'Unapproved'}})
        self.operations.enqueue(plan)
        reopened=Store(self.store.path)
        recovered=GoogleOperations(self.services,reopened)
        with self.assertRaises(GoogleServiceError):recovered.execute(plan,lambda:None)
        with reopened.connect() as db:
            self.assertEqual(db.execute('SELECT status FROM jobs WHERE id=?',(plan['id'],)).fetchone()[0],'cancelled')
            db.execute("UPDATE jobs SET status='interrupted',detail='Interrupted; not replayed automatically' WHERE id=?",(plan['id'],))
        with self.assertRaisesRegex(GoogleServiceError,'no recoverable review'):
            recovered.prepare('create_task',{'values':{'title':'Different task'}})
        self.assertEqual(self.services.calls,[])

    def test_calendar_cancel_has_etag_and_observable_cancelled_state(self):
        self.services.events['e1']={'id':'e1','etag':'version-1','summary':'Clinic'}
        plan=self.operations.prepare('delete_event',{'id':'e1'});self.operations.enqueue(plan)
        self.operations.execute(plan,lambda:None)
        self.assertEqual(self.services.events['e1']['status'],'cancelled')
        self.assertEqual([x[0] for x in self.services.calls],['GET','GET','DELETE','GET'])

    def test_invalid_operation_cannot_be_queued_as_an_arbitrary_api_call(self):
        with self.assertRaises(ValueError):self.operations.prepare('send_email',{'body':'Never send'})

    def test_partial_appointment_timing_cannot_skip_conflict_review(self):
        with self.assertRaisesRegex(ValueError,'both start and end'):
            self.operations.prepare('update_event',{'id':'e1','values':{'end':{'dateTime':'2026-12-03T11:00:00Z'}}})
        self.assertEqual(self.services.calls,[])

    def test_stopped_policy_prevents_a_prepared_write(self):
        plan=self.operations.prepare('create_task',{'values':{'title':'Clinic'}});self.operations.enqueue(plan)
        policy=Policy();ticket=policy.ticket();policy.stop()
        with self.assertRaises(Exception):self.operations.execute(plan,lambda:policy.check(ticket))
        self.assertEqual(self.services.calls,[])

    def connect_real_local_account(self):
        class Vault:
            def __init__(self):self.values={}
            def get(self,key):return self.values.get(key,'')
            def put(self,key,value):self.values[key]=value
            def delete(self,key):self.values.pop(key,None)
        accounts=GoogleAccounts(self.store,client_id='synthetic-client',vault=Vault(),now=lambda:1000)
        self.services.accounts=accounts
        def consent():
            request=accounts.begin(GoogleService.TASKS,write=True)
            return accounts.finish(request.state,'synthetic-code',token_exchange=lambda *_:{'access_token':'synthetic-access','refresh_token':'synthetic-refresh','expires_in':3600})
        consent()
        return accounts,consent

    def test_reconnection_invalidates_an_earlier_review_even_with_the_same_clock(self):
        accounts,consent=self.connect_real_local_account()
        plan=self.operations.prepare('create_task',{'values':{'title':'Clinic'}});self.operations.enqueue(plan)
        before=accounts.account().services[GoogleService.TASKS.value]['consent_id']
        consent()
        self.assertNotEqual(before,accounts.account().services[GoogleService.TASKS.value]['consent_id'])
        with self.assertRaisesRegex(GoogleServiceError,'connection changed'):self.operations.execute(plan,lambda:None)
        self.assertEqual(self.services.calls,[])
        self.assertEqual(self.store.tasks()[0]['status'],'cancelled')

    def test_revoked_connection_cannot_use_an_earlier_review(self):
        accounts,_=self.connect_real_local_account()
        plan=self.operations.prepare('create_task',{'values':{'title':'Clinic'}});self.operations.enqueue(plan)
        accounts.forget(GoogleService.TASKS)
        with self.assertRaises(GoogleServiceError):self.operations.execute(plan,lambda:None)
        self.assertEqual(self.services.calls,[])

    def test_partially_committed_reconnection_never_dispatches_the_new_token(self):
        accounts,_=self.connect_real_local_account()
        plan=self.operations.prepare('create_task',{'values':{'title':'Clinic'}});self.operations.enqueue(plan)
        stored=accounts._read_token(GoogleService.TASKS.value)
        stored['consent_id']='replacement-before-metadata-commit'
        accounts._write_token(GoogleService.TASKS.value,stored)
        with self.assertRaisesRegex(GoogleAccountError,'connection is changing'):
            self.operations.execute(plan,lambda:None)
        self.assertEqual(self.services.calls,[])

if __name__=='__main__':unittest.main()
