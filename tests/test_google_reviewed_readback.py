"""Exercise real HTTP request construction against synthetic transport only."""
import base64
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from uuid import uuid4
import httpx
from core.store import Store
from core.google.services import GoogleServices,GoogleServiceError
from core.google.operations import GoogleOperations
from core.google.accounts import GoogleService


class GoogleReadbackTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/'history.sqlite3');self.calls=[];self.document='Old body';self.sheet=[['old']]
        self.draft={};self.title='';self.revision='r1';self.saw_revision=False
        token=uuid4().hex
        self.grants={service.value:{'consent_id':'fixture-1','write':True} for service in GoogleService}
        self.accounts=SimpleNamespace(require=lambda *args,**kwargs:token,account=lambda:SimpleNamespace(services=self.grants))
        self.services=GoogleServices(self.accounts,transport=httpx.MockTransport(self.transport),now=lambda:1000)
        self.operations=GoogleOperations(self.services,self.store)
    def transport(self,request):
        import json
        self.calls.append((request.method,str(request.url)))
        payload=json.loads(request.content) if request.content else {}
        path=request.url.path
        if path.endswith('/drafts') and request.method=='POST':
            self.draft={'id':'draft-one','message':{**payload['message'],'labelIds':['DRAFT']}}
            return httpx.Response(200,json={'id':'draft-one'})
        if path.endswith('/drafts/draft-one'):return httpx.Response(200,json=self.draft)
        if path.endswith('/documents') and request.method=='POST':
            self.title=payload['title'];self.document='';return httpx.Response(200,json={'documentId':'doc-one'})
        if path.endswith(':batchUpdate'):
            if 'writeControl' in payload:
                self.assertEqual(payload['writeControl']['requiredRevisionId'],self.revision);self.saw_revision=True
            for operation in payload['requests']:
                if 'insertText' in operation:self.document=operation['insertText']['text']
                if 'replaceAllText' in operation:
                    change=operation['replaceAllText'];self.document=self.document.replace(change['containsText']['text'],change['replaceText'])
            return httpx.Response(200,json={})
        if '/documents/' in path:return httpx.Response(200,json={'title':self.title,'revisionId':self.revision,
            'body':{'content':[{'paragraph':{'elements':[{'textRun':{'content':self.document}}]}}]}})
        if path.endswith('/spreadsheets') and request.method=='POST':
            self.title=payload['properties']['title'];return httpx.Response(200,json={'spreadsheetId':'sheet-one'})
        if '/values/' in path:
            if request.method=='PUT':
                self.assertEqual(request.url.params.get('valueInputOption'),'RAW')
                self.sheet=payload['values'];return httpx.Response(200,json={'updatedCells':len(self.sheet)})
            self.assertEqual(request.url.params.get('valueRenderOption'),'UNFORMATTED_VALUE')
            return httpx.Response(200,json={'values':self.sheet})
        if path.endswith('/spreadsheets/sheet-one'):return httpx.Response(200,json={'properties':{'title':self.title}})
        raise AssertionError('Unexpected fixture request '+request.method+' '+str(request.url))
    def execute(self,kind,args):
        plan=self.operations.prepare(kind,args);self.operations.enqueue(plan)
        return self.operations.execute(plan,lambda:None)
    def test_exact_unicode_draft_is_created_then_read_back_without_send(self):
        receipt=self.execute('create_draft',{'to':'owner@example.com','subject':'தமிழ்','body':'வணக்கம் Mihran'})
        self.assertEqual(receipt.source,'Gmail');self.assertEqual(len(self.calls),2)
        self.assertFalse(any('send' in url for _,url in self.calls))
    def test_reply_draft_preserves_thread_and_exact_recipient(self):
        self.execute('draft_reply',{'thread_id':'thread-one','message_id':'<clinic@example.com>','references':'<first@example.com>','to':'owner@example.com','subject':'Re: Clinic','body':'Thank you.'})
        self.assertEqual(self.draft['message']['threadId'],'thread-one')
        from email import policy
        from email.parser import BytesParser
        message=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(self.draft['message']['raw']))
        self.assertEqual(str(message['In-Reply-To']),'<clinic@example.com>')
        self.assertEqual(str(message['References']),'<first@example.com> <clinic@example.com>')
        self.assertEqual(len(self.calls),2)

    def test_reply_draft_in_another_thread_is_never_claimed_verified(self):
        original=self.transport
        def transport(request):
            if request.method=='GET' and request.url.path.endswith('/drafts/draft-one'):
                self.draft['message']['threadId']='a-different-thread'
            return original(request)
        self.services.transport=httpx.MockTransport(transport)
        with self.assertRaisesRegex(GoogleServiceError,'approved thread'):
            self.execute('draft_reply',{'thread_id':'thread-one','message_id':'<clinic@example.com>','references':'<first@example.com>','to':'owner@example.com','subject':'Re: Clinic','body':'Thank you.'})
        self.assertEqual(self.store.tasks()[0]['status'],'outcome unknown')
    def test_document_create_is_read_back(self):
        receipt=self.execute('create_document',{'title':'Clinic note','body':'Bring referral'})
        self.assertEqual(self.document,'Bring referral')
        self.assertEqual(receipt.source,'Google Docs')
        self.assertEqual([x[0] for x in self.calls],['POST','POST','GET'])
    def test_document_update_binds_required_revision_and_reads_back(self):
        self.execute('update_document',{'id':'doc-one','old':'Old','new':'New'})
        self.assertTrue(self.saw_revision);self.assertEqual(self.document,'New body')
    def test_spreadsheet_create_checks_title_and_numeric_values(self):
        self.execute('create_sheet',{'title':'Tasks','values':[['Count',1]]})
        self.assertEqual(self.sheet,[['Count',1]])
        self.assertTrue(any('/spreadsheets/sheet-one?' in url for _,url in self.calls))
    def test_spreadsheet_range_update_reads_before_and_after(self):
        self.execute('update_sheet',{'id':'sheet-one','range':'A1','values':[['new']]})
        self.assertEqual(self.sheet,[['new']])
        self.assertEqual([x[0] for x in self.calls],['GET','GET','PUT','GET'])
    def test_route_is_one_explicitly_admitted_call_then_only_cached(self):
        calls=[]
        self.operations.maps_controller=SimpleNamespace(travel_time=lambda **kw:calls.append(kw) or {'seconds':900,'metres':4000})
        receipt=self.execute('route',{'event_id':'event-one','event_start':'2026-12-03T09:00:00Z',
                                    'origin':'48.85,2.35','destination':'Clinic','traffic':True})
        self.assertEqual(len(calls),1);self.assertTrue(calls[0]['traffic'])
        self.assertEqual(self.store.get('personal:route:event-one')['seconds'],900)
        self.assertEqual(receipt.source,'Google Maps')

    def test_stop_after_document_create_prevents_the_next_write_without_automatic_replay(self):
        from security.policy import Stopped
        stopped=False
        original=self.transport
        def transport(request):
            nonlocal stopped
            response=original(request)
            if request.method=='POST' and request.url.path.endswith('/documents'):stopped=True
            return response
        self.services.transport=httpx.MockTransport(transport)
        def check():
            if stopped:raise Stopped('Stopped between Google subrequests')
        plan=self.operations.prepare('create_document',{'title':'Clinic note','body':'Do not insert after Stop'})
        self.operations.enqueue(plan)
        with self.assertRaises(Stopped):self.operations.execute(plan,check)
        self.assertEqual([x[0] for x in self.calls],['POST'])
        self.assertEqual(self.store.tasks()[0]['status'],'outcome unknown')

    def test_stop_during_token_renewal_prevents_a_second_http_attempt(self):
        from security.policy import Stopped
        from core.google.accounts import GoogleService
        stopped=False;calls=[]
        def check():
            if stopped:raise Stopped('Stopped during rejected-token recovery')
        def renew(service):
            nonlocal stopped
            stopped=True
            return 'synthetic-renewal',''
        self.accounts.handle_unauthorized=renew
        self.services.transport=httpx.MockTransport(lambda request:calls.append(request.method) or httpx.Response(401))
        with self.services.reviewed_action(check):
            with self.assertRaises(Stopped):
                self.services._request('POST','https://docs.googleapis.com/v1/documents',token='synthetic-initial',service=GoogleService.DOCS,json_body={'title':'Do not retry after Stop'})
        self.assertEqual(calls,['POST'])

    def test_account_reconnection_between_subrequests_stops_further_writes(self):
        original=self.transport
        def transport(request):
            response=original(request)
            if request.method=='POST' and request.url.path.endswith('/documents'):
                self.grants[GoogleService.DOCS.value]['consent_id']='replacement-consent'
            return response
        self.services.transport=httpx.MockTransport(transport)
        with self.assertRaisesRegex(GoogleServiceError,'connection changed'):
            self.execute('create_document',{'title':'Clinic note','body':'Do not write under a replacement grant'})
        self.assertEqual([x[0] for x in self.calls],['POST'])
        self.assertEqual(self.store.tasks()[0]['status'],'outcome unknown')

if __name__=='__main__':unittest.main()
