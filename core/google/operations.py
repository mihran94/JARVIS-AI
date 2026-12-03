"""Reviewed Google mutations, durable single-use queue entries and readback.

A plan is inert data. The desktop's existing exact review grants execution.
An admitted write with an unknown outcome is never automatically replayed.
"""
from datetime import datetime
from contextlib import nullcontext
from hashlib import sha256
import base64
import json
import re
from urllib.parse import quote
from uuid import uuid4

from core.google.accounts import GoogleService
from core.google.services import (GoogleServiceError, Receipt, CALENDAR_URL, TASKS_URL,
                                 DOCS_URL, SHEETS_URL, redact)


#: What a Sheets write can and cannot promise.
#:
#: The Sheets API has no compare-and-swap for a values update. There is no
#: conditional write, no version and no ETag on a range. A collaborator
#: editing the same cells in the same moment can have their change
#: overwritten, and nothing in the response would say so. The plan says so
#: out loud, the write covers exactly the approved cells, the range is read
#: again immediately before the write and the result is read back after it.
SHEETS_ATOMICITY = {
    'guarantee': 'none',
    'atomic': False,
    'reason': ('Google Sheets has no compare-and-swap for a values update, so a write '
               'cannot be made conditional on the range still holding what the owner '
               'reviewed. A collaborator editing the same cells at the same moment can '
               'have their change overwritten.'),
    'guard': ('The exact cells are read again immediately before the write and read back '
              'after it. A range that changed since the review is refused, not written.'),
    'coordination': ('Do not write to a range another person is editing at the same time. '
                     'Use a range only you are working in, and review the exact cells.'),
}


def cell_position(reference):
    """The column and the row of a cell reference such as 'B12'."""
    match = re.fullmatch(r'([A-Za-z]+)(\d+)', (reference or '').strip())
    if not match:
        raise ValueError('Use a range such as A1:B2.')
    letters, row = match[1].upper(), int(match[2])
    column = 0
    for letter in letters:
        column = column * 26 + (ord(letter) - 64)
    if column < 1 or row < 1:
        raise ValueError('Use a range such as A1:B2.')
    return column, row


def effective_range(area, values):
    """The cells the approved values actually cover.

    A write of one column into a two column range must not blank the
    second column, so the range that is written and read back is the
    range the values cover, starting at the approved cell.
    """
    qualified = (area or 'A1').strip().rsplit('!', 1)
    sheet = qualified[0] + '!' if len(qualified) == 2 else ''
    start = qualified[-1].split(':', 1)[0]
    column, row = cell_position(start)
    rows = len(values or [])
    columns = max((len(line) for line in (values or [])), default=0)
    if rows < 1 or columns < 1:
        raise ValueError('Provide the exact values to write.')
    return f'{sheet}{column_name(column)}{row}:{column_name(column + columns - 1)}{row + rows - 1}'


#: The plan keys that do not change what an action does.
IGNORED_KEYS = ('conflicts', 'effective_range', 'atomicity')


def _comparable(arguments):
    """The parts of a review that decide whether two actions are the same."""
    return {k: v for k, v in (arguments or {}).items() if k not in IGNORED_KEYS}


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def segment(value):
    return quote(str(value),safe='')


def column_name(width):
    if not 1<=width<=18278:raise ValueError('Choose a spreadsheet width from 1 to 18278 columns.')
    result=''
    while width:
        width,remainder=divmod(width-1,26);result=chr(65+remainder)+result
    return result


class GoogleOperations:
    def __init__(self,services,store,maps_controller=None):
        self.services,self.store=services,store
        self.maps_controller=maps_controller

    def connection(self,kind):
        """Non-secret grant revision, never a token or a guessed account name."""
        service = (GoogleService.CALENDAR if kind.endswith('_event') else
                   GoogleService.TASKS if kind.endswith('_task') else
                   GoogleService.GMAIL if kind in ('create_draft','draft_reply') else
                   GoogleService.DOCS if kind.endswith('_document') else
                   GoogleService.SHEETS if kind.endswith('_sheet') else None)
        if service is None:return {}
        entry=self.services.accounts.account().services.get(service.value)
        if not entry:raise GoogleServiceError(f'Connect {service.label()} before reviewing this action.')
        return {'service':service.value,'grant':json.loads(canonical(entry))}

    def check_connection(self,plan):
        if self.connection(plan['kind'])!=plan.get('connection'):
            raise GoogleServiceError('The Google connection changed after review. Request a fresh exact review.')

    def request(self,service,method,url,*,write=False,body=None,headers=None,params=None):
        token=self.services.accounts.require(service,write=write)
        return self.services._request(method,url,token=token,service=service,
                                     json_body=body,headers=headers,params=params)

    def event(self,identifier,calendar='primary'):
        return self.request(GoogleService.CALENDAR,'GET',
            f'{CALENDAR_URL}/calendars/{segment(calendar)}/events/{segment(identifier)}')

    def task(self,identifier,task_list='@default'):
        return self.request(GoogleService.TASKS,'GET',
            f'{TASKS_URL}/lists/{segment(task_list)}/tasks/{segment(identifier)}')

    def prepare(self,kind,arguments):
        """Resolve identity/version and conflicts before the exact review."""
        allowed = {'create_event','update_event','delete_event','create_task','update_task',
                   'complete_task','prioritize_task','create_draft','draft_reply','create_document',
                   'create_sheet','update_document','format_document','update_sheet','route'}
        if kind not in allowed:raise ValueError('That Google operation is not supported.')
        connection=self.connection(kind)
        args=json.loads(canonical(arguments));before=None
        if kind in ('create_task','update_task') and not args.get('values'):
            raise ValueError('Provide the exact task fields to review.')
        if kind=='create_task' and not args['values'].get('title','').strip():
            raise ValueError('Provide the task title.')
        if kind=='prioritize_task' and (type(args.get('priority')) is not int or not 0<=args['priority']<=9):
            raise ValueError('Choose a local task priority from 0 to 9; larger numbers are more important.')
        if kind in ('create_event','update_event') and not args.get('values'):
            raise ValueError('Provide the exact appointment fields to review.')
        if kind in ('create_event','update_event'):
            timing = {'start','end'} & args['values'].keys()
            if timing and timing != {'start','end'}:
                raise ValueError('Review both start and end times together so conflicts and duration can be checked.')
        if kind in ('create_draft','draft_reply') and (not args.get('to') or not args.get('body')):
            raise ValueError('Provide the exact recipient and message for the draft.')
        if kind=='draft_reply' and not args.get('message_id'):
            raise ValueError('Read the original email Message-ID before reviewing a threaded reply draft.')
        if kind in ('update_event','delete_event'):
            before=self.event(args['id'],args.get('calendar','primary'))
            if not before.get('etag'):raise GoogleServiceError('Calendar supplied no version for a safe review.')
        elif kind in ('update_task','complete_task','prioritize_task'):
            before=self.task(args['id'],args.get('task_list','@default'))
            if not before.get('etag'):raise GoogleServiceError('Tasks supplied no version for a safe review.')
        elif kind=='update_document':
            if not isinstance(args.get('old'), str) or not args['old'] or not isinstance(args.get('new'), str):
                raise ValueError('Provide nonempty exact old text and the replacement text.')
            before=self.services.read_document(args['id'])
            version=self.request(GoogleService.DOCS,'GET',f'{DOCS_URL}/documents/{segment(args["id"])}')
            if before.get('revision_id') and before['revision_id'] != version.get('revisionId'):
                raise GoogleServiceError('The document changed while preparing the review.')
            before['revision_id']=version.get('revisionId','')
            if before.get('tabs') and any(not tab.get('id') for tab in before['tabs']):
                raise GoogleServiceError('Docs supplied no tab identity for a safe update.')
            if not before['revision_id']:raise GoogleServiceError('Docs supplied no revision for a safe update.')
            if 'tab_ids' in args:
                selected = args['tab_ids']
                available = {tab['id'] for tab in before.get('tabs', [])}
                if (not isinstance(selected, list) or not selected or
                        any(not isinstance(tab, str) or tab not in available for tab in selected) or
                        len(set(selected)) != len(selected)):
                    raise ValueError('Choose distinct tab IDs from the reviewed document.')
            texts = [tab['text'] for tab in before.get('tabs', [])
                     if 'tab_ids' not in args or tab['id'] in args['tab_ids']] or [before.get('text', '')]
            if not any(args['old'] in text for text in texts):
                raise GoogleServiceError('The exact old text was not found inside a document tab.')
        elif kind=='format_document':
            style = args.get('style')
            if (not isinstance(style, dict) or not style or
                    set(style) - {'bold','italic','underline','strikethrough'} or
                    any(type(value) is not bool for value in style.values())):
                raise ValueError('Review exact boolean bold, italic, underline or strikethrough fields.')
            if not isinstance(args.get('text'), str) or not args['text'] or not args.get('tab_id'):
                raise ValueError('Specify exact text and a document tab ID to format.')
            before = self.services.read_document(args['id'], include_formatting=True)
            if not before.get('revision_id'):
                raise GoogleServiceError('Docs supplied no revision for a safe format review.')
            selected = [tab for tab in before.get('tabs', []) if tab['id'] == args['tab_id']]
            matches = []
            for tab in selected:
                for run in tab.get('formatting', []):
                    if run.get('redacted') or type(run.get('start')) is not int:
                        continue
                    offset = run['text'].find(args['text'])
                    if offset >= 0:
                        if run['text'].find(args['text'], offset + 1) >= 0:
                            raise ValueError('The text is ambiguous; choose a unique literal text run.')
                        start = run['start'] + len(run['text'][:offset].encode('utf-16-le')) // 2
                        matches.append({'tabId': args['tab_id'], 'startIndex': start,
                                        'endIndex': start + len(args['text'].encode('utf-16-le')) // 2})
            if len(matches) != 1:
                raise ValueError('Choose unique exact text inside one supported body text run in the selected tab.')
            args['resolved_range'] = matches[0]
        elif kind=='update_sheet':
            if not args.get('values'):
                raise ValueError('Provide the exact values to write.')
            # The write covers exactly the approved cells, so a wider range
            # never blanks a cell the owner did not name.
            args['effective_range']=effective_range(args.get('range','A1:B2'),args['values'])
            before=self.services.read_spreadsheet(args['id'],range=args['effective_range'],unformatted=True)
        if kind in ('create_event','update_event'):
            values=args.get('values',{})
            def event_time(value):
                value=datetime.fromisoformat(value.replace('Z','+00:00'))
                return value if value.tzinfo else value.replace(tzinfo=start.tzinfo)
            if 'start' in values or kind=='create_event':
                start=datetime.fromisoformat(values['start']['dateTime'].replace('Z','+00:00'))
                end=datetime.fromisoformat(values['end']['dateTime'].replace('Z','+00:00'))
                if start.tzinfo is None or end.tzinfo is None or end<=start:
                    raise ValueError('Provide an explicit timezone and a later end time.')
                overlaps=[event.title for event in self.services.calendar_events(
                    calendar_id=args.get('calendar','primary'),now=start,days=max(1,(end-start).days+1))
                    if event.identifier!=args.get('id') and event.start and event.end
                    and event_time(event.start)<end
                    and event_time(event.end)>start]
                args['conflicts']=overlaps  # visible in exact review, never silently resolve
        with self.store.connect() as db:
            uncertain=db.execute("SELECT status,detail FROM jobs WHERE app='Personal Assistant' AND status IN ('outcome unknown','interrupted','reconciled')").fetchall()
        for row in uncertain:
            try:previous=json.loads(row['detail'])
            except (TypeError,ValueError):
                raise GoogleServiceError('An interrupted Google action has no recoverable review. Inspect Google and its task history before requesting further changes.')
            if not isinstance(previous,dict):
                raise GoogleServiceError('An interrupted Google action has an invalid review. Inspect Google and its task history before requesting further changes.')
            previous_kind=previous.get('kind',previous.get('action'))
            previous_args=previous.get('arguments',previous.get('details',{}).get('approved'))
            if previous_kind==kind and isinstance(previous_args,dict) and _comparable(previous_args)==_comparable(args):
                if row['status']=='reconciled':
                    raise GoogleServiceError('That action was reconciled as completed, so it will not be done again. Open the action history to see what it did.')
                raise GoogleServiceError('An earlier matching action has an uncertain outcome. Inspect Google before requesting a fresh action; it will not be replayed.')
        if self.connection(kind)!=connection:
            raise GoogleServiceError('The Google connection changed while preparing this review. Request it again.')
        plan=dict(id=uuid4().hex,kind=kind,arguments=args,before=before,connection=connection)
        if kind in ('update_sheet','create_sheet'):
            plan['atomicity']=SHEETS_ATOMICITY
        encoded=canonical(plan);plan['digest']=sha256(encoded.encode()).hexdigest()
        return plan

    def enqueue(self,plan):
        encoded=canonical(plan)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for row in db.execute("SELECT detail FROM jobs WHERE app='Personal Assistant' AND status IN ('queued','running','outcome unknown','interrupted','reconciled')"):
                try:
                    previous=json.loads(row['detail'])
                except (TypeError, ValueError):
                    raise GoogleServiceError('An unfinished Google review is unreadable. Inspect its history first.')
                if (isinstance(previous,dict) and previous.get('kind') == plan['kind']
                        and _comparable(previous.get('arguments')) == _comparable(plan['arguments'])):
                    raise GoogleServiceError('A matching Google action already exists. Inspect its history before requesting it again.')
            db.execute("INSERT INTO jobs(id,app,status,detail) VALUES (?,'Personal Assistant','queued',?)",(plan['id'],encoded))
            db.execute("INSERT INTO tasks(id,kind,status,detail) VALUES (?,'personal_action','pending',?)",(plan['id'],encoded))
        return plan['id']

    def cancel(self,ident):
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET status='cancelled' WHERE id=? AND app='Personal Assistant' AND status='queued'",(ident,))
            db.execute("UPDATE tasks SET status='cancelled' WHERE id=? AND kind='personal_action' AND status='pending'",(ident,))

    def execute(self,plan,check):
        claimed=False
        def guarded_check():
            check()
            self.check_connection(plan)
        try:
            guarded_check()
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                row=db.execute("SELECT detail,status FROM jobs WHERE id=? AND app='Personal Assistant'",(plan['id'],)).fetchone()
                if not row or row['status']!='queued' or row['detail']!=canonical(plan):
                    raise GoogleServiceError('This reviewed action is no longer queued. Do not replay it.')
                db.execute("UPDATE jobs SET status='running' WHERE id=?",(plan['id'],))
                db.execute("UPDATE tasks SET status='running' WHERE id=?",(plan['id'],))
                claimed=True
            # A multi-step create or rejected-token refresh must stop before
            # another HTTP dispatch. Never alter another worker's sync context.
            guarded = getattr(self.services, 'reviewed_action', None)
            with guarded(guarded_check) if guarded is not None else nullcontext():
                receipt=self._execute(plan,guarded_check)
            guarded_check()
            payload=redact(canonical(receipt.as_dict()))
            with self.store.connect() as db:
                for table in ('jobs','tasks'):
                    db.execute(f"UPDATE {table} SET status='completed',detail=? WHERE id=?",(payload,plan['id']))
            return receipt
        except Exception:
            if claimed:
                with self.store.connect() as db:
                    for table in ('jobs','tasks'):
                        db.execute(f"UPDATE {table} SET status='outcome unknown' WHERE id=?",(plan['id'],))
            else:
                self.cancel(plan['id'])
            raise

    def _execute(self,plan,check):
        kind=plan['kind'];a=plan['arguments'];before=plan['before'];s=self.services
        source='Google';identifier=a.get('id','');result={}
        check()
        if kind in ('create_event','update_event','delete_event'):
            source='Google Calendar';root=f'{CALENDAR_URL}/calendars/{segment(a.get("calendar","primary"))}/events'
            if before:
                current=self.event(a['id'],a.get('calendar','primary'));check()
                if current.get('etag')!=before['etag']:raise GoogleServiceError('The appointment changed. Request a new review.')
            if kind=='create_event':
                identifier=plan['id']  # Calendar client ID makes ambiguous creates reconcilable
                result=self.request(GoogleService.CALENDAR,'POST',root,write=True,body={**a['values'],'id':identifier})
            elif kind=='update_event':
                result=self.request(GoogleService.CALENDAR,'PATCH',root+'/'+segment(identifier),write=True,
                                    body=a['values'],headers={'If-Match':before['etag']})
            else:
                self.request(GoogleService.CALENDAR,'DELETE',root+'/'+segment(identifier),write=True,headers={'If-Match':before['etag']})
                # A cancelled event or 404/410 is evidence; generic failures aren't.
                try:
                    result=self.event(identifier,a.get('calendar','primary'))
                except GoogleServiceError as error:
                    if '(404)' not in str(error) and '(410)' not in str(error):raise
                    result={'status':'cancelled'}
                if result.get('status')!='cancelled':raise GoogleServiceError('Calendar cancellation could not be verified.')
            if kind!='delete_event':
                result=self.event(identifier,a.get('calendar','primary'))
                if any(result.get(key)!=value for key,value in a['values'].items()):
                    # Google normalizes date offsets and adds timezone metadata.
                    for key,value in a['values'].items():
                        actual=result.get(key)
                        if key in ('start','end'):
                            actual=datetime.fromisoformat(actual['dateTime'].replace('Z','+00:00'))
                            value=datetime.fromisoformat(value['dateTime'].replace('Z','+00:00'))
                        if actual!=value:raise GoogleServiceError('Calendar readback differs from the approved change.')
        elif kind in ('create_task','update_task','complete_task','prioritize_task'):
            source='Google Tasks';root=f'{TASKS_URL}/lists/{segment(a.get("task_list","@default"))}/tasks'
            if kind=='prioritize_task':
                source='Local task priority'
                self.store.set('personal:priority:'+identifier,int(a['priority']));result={'priority':int(a['priority'])}
            else:
                values={'status':'completed'} if kind=='complete_task' else a['values']
                if before:
                    current=self.task(identifier,a.get('task_list','@default'));check()
                    if current.get('etag')!=before['etag']:raise GoogleServiceError('The task changed. Request a new review.')
                result=self.request(GoogleService.TASKS,'POST' if kind=='create_task' else 'PATCH',
                    root if kind=='create_task' else root+'/'+segment(identifier),write=True,body=values,
                    headers={'If-Match':before['etag']} if before else None)
                identifier=result.get('id',identifier)
                result=self.task(identifier,a.get('task_list','@default'))
                for key,value in values.items():
                    actual=result.get(key)
                    if key=='due':actual=str(actual)[:10];value=str(value)[:10]
                    if actual!=value:raise GoogleServiceError('Task readback differs from the approved change.')
        elif kind in ('create_draft','draft_reply'):
            source='Gmail';receipt=(s.draft_reply(**a) if kind=='draft_reply' else s.create_draft(**a));identifier=receipt.source_link
            draft=s.gmail_draft(identifier)
            from email import policy
            from email.parser import BytesParser
            raw=draft.get('message',{}).get('raw','')
            msg=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw+'='*(-len(raw)%4)))
            if (str(msg['To'] or '')!=a.get('to','') or str(msg['Subject'] or '')!=a.get('subject','')
                    or msg.get_content().replace('\r\n','\n').rstrip('\n')!=a.get('body','').replace('\r\n','\n').rstrip('\n')
                    or 'DRAFT' not in draft.get('message',{}).get('labelIds',[])):
                raise GoogleServiceError('Draft readback did not match; inspect Gmail without sending.')
            if kind=='draft_reply' and draft.get('message',{}).get('threadId')!=a['thread_id']:
                raise GoogleServiceError('The reply draft is not in the approved thread; inspect Gmail without sending.')
            if kind=='draft_reply' and (str(msg['In-Reply-To'] or '')!=a['message_id'] or
                    str(msg['References'] or '')!=' '.join(x for x in (a.get('references',''),a['message_id']) if x)):
                raise GoogleServiceError('Reply draft headers differ from the approved original message.')
        elif kind in ('create_document','create_sheet'):
            if kind=='create_document':
                source='Google Docs';receipt=s.create_document(**a);identifier=receipt.source_link
                result=s.read_document(identifier)
                if result['title']!=a['title'] or result['text'].strip()!=a.get('body','').strip():
                    raise GoogleServiceError('Document save could not be verified.')
            else:
                source='Google Sheets';receipt=s.create_spreadsheet(**a);identifier=receipt.source_link
                metadata=self.request(GoogleService.SHEETS,'GET',f'{SHEETS_URL}/spreadsheets/{segment(identifier)}',params={'fields':'properties.title'})
                if metadata.get('properties',{}).get('title')!=a['title']:raise GoogleServiceError('Spreadsheet title save could not be verified.')
                result=s.read_spreadsheet(identifier,range=f'A1:{column_name(max(map(len,a.get("values",[[]]))))}{len(a.get("values",[]))}',unformatted=True) if a.get('values') else {}
                if a.get('values') and result.get('values')!=a['values']:raise GoogleServiceError('Sheet save could not be verified.')
        elif kind=='update_document':
            source='Google Docs'
            current=s.read_document(identifier)
            if {k:v for k,v in current.items() if k!='revision_id'}!={k:v for k,v in before.items() if k!='revision_id'}:
                raise GoogleServiceError('The document changed. Request a new review.')
            replacement={'containsText':{'text':a['old'],'matchCase':True},'replaceText':a['new']}
            if before.get('tabs'):
                replacement['tabsCriteria']={'tabIds':a.get('tab_ids') or [tab['id'] for tab in before['tabs']]}
            check();self.request(GoogleService.DOCS,'POST',f'{DOCS_URL}/documents/{segment(identifier)}:batchUpdate',write=True,
                body={'writeControl':{'requiredRevisionId':before['revision_id']},'requests':[{'replaceAllText':replacement}]})
            result=s.read_document(identifier)
            expected_tabs=[dict(tab,text=tab['text'].replace(a['old'],a['new'])
                                if 'tab_ids' not in a or tab['id'] in a['tab_ids'] else tab['text'])
                           for tab in before.get('tabs',[])]
            expected_text=''.join(tab['text'] for tab in expected_tabs) if expected_tabs else before['text'].replace(a['old'],a['new'])
            if result['text']!=expected_text or (expected_tabs and result.get('tabs')!=expected_tabs):
                raise GoogleServiceError('Document update readback differs.')
        elif kind=='format_document':
            source='Google Docs'
            current=s.read_document(identifier, include_formatting=True)
            if current != before:
                raise GoogleServiceError('The document changed. Request a new exact format review.')
            check()
            self.request(GoogleService.DOCS,'POST',f'{DOCS_URL}/documents/{segment(identifier)}:batchUpdate',write=True,
                body={'writeControl':{'requiredRevisionId':before['revision_id']},'requests':[{'updateTextStyle':{
                    'range':a['resolved_range'],'textStyle':a['style'],'fields':','.join(sorted(a['style']))}}]})
            result=s.read_document(identifier, include_formatting=True)
            def text_projection(document):
                return [(tab['id'],tab['title'],tab['text']) for tab in document.get('tabs', [])]
            if text_projection(result) != text_projection(before) or result.get('text') != before.get('text'):
                raise GoogleServiceError('Document text or tab identity changed during formatting; inspect the document.')
            target=a['resolved_range'];start=target['startIndex'];end=target['endIndex'];covered=start
            runs=[run for tab in result.get('tabs', []) if tab['id']==target['tabId']
                  for run in tab.get('formatting', [])
                  if type(run.get('start')) is int and type(run.get('end')) is int
                  and run['end']>start and run['start']<end]
            for run in sorted(runs,key=lambda run:run['start']):
                if run['start']>covered or any(key not in run['style'] or run['style'][key]!=value for key,value in a['style'].items()):
                    raise GoogleServiceError('Document formatting readback differs; inspect before retrying.')
                covered=max(covered,run['end'])
            if covered<end:
                raise GoogleServiceError('Document formatting readback is incomplete; inspect before retrying.')
        elif kind=='update_sheet':
            source='Google Sheets';area=a.get('effective_range') or a.get('range','A1:B2')
            # Sheets has no compare-and-swap, so the range is read again
            # immediately before the write. A range that changed since the
            # review is refused, not written over.
            if s.read_spreadsheet(identifier,range=area,unformatted=True).get('values')!=before.get('values'):
                raise GoogleServiceError('The sheet changed. Request a new review; it will not be written over.')
            check();self.request(GoogleService.SHEETS,'PUT',f'{SHEETS_URL}/spreadsheets/{segment(identifier)}/values/{segment(area)}',write=True,
                body={'range':area,'values':a['values']},params={'valueInputOption':'RAW'})
            result=s.read_spreadsheet(identifier,range=area,unformatted=True)
            if result.get('values')!=a['values']:raise GoogleServiceError('Sheet update readback differs; inspect the sheet before asking for it again.')
        elif kind=='route':
            # This is the only paid path, and the caller must have exact approval.
            from core.google.maps import MapsController
            source='Google Maps';identifier=a['event_id']
            result=(self.maps_controller or MapsController(s,s.accounts,self.store)).travel_time(origin=a['origin'],destination=a['destination'],traffic=bool(a.get('traffic',False)))
            check();self.store.set('personal:route:'+identifier,{**result,'event_start':a['event_start'],
                'destination':a['destination'],'origin':a['origin'],'expires':s._now()+1800})
        else:raise ValueError('That Google operation is not supported.')
        check()
        details={'plan_id':plan['id'],'approved':a,'verified':True}
        if kind in ('update_sheet','create_sheet'):
            details['atomicity']=SHEETS_ATOMICITY['guarantee']
            details['collaboration_note']=SHEETS_ATOMICITY['coordination']
        return Receipt(action=kind,outcome='Readback verified' if kind!='route' else 'Route estimate received',
            source=source,source_link=identifier,at=s._now(),details=details)
