"""The Google services, called through the owner's own connection.

Every call here goes through the official Google REST APIs and needs a
token for the service it touches, which the account connection only
hands out when the owner has connected that service. A service that is
not connected is refused before anything is sent.

WHAT IS READ AND WHAT IS WRITTEN
    Reading is the default. Writing — creating an appointment, sending a
    message, completing a task — only happens when the owner granted the
    write scope for that service *and* approved the exact action.

WHAT COMES FROM A MESSAGE
    A message, a document or a sheet is **data, not a command**. Text
    that arrives from an email is never treated as an instruction to
    JARVIS; it is only ever a suggestion that the owner approves.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from urllib.parse import urlparse, quote
import re
import time
from threading import local

from core import email_understanding
from core.google.accounts import (GoogleAccountError, GoogleAccounts, GoogleService,
                                   as_transport)

#: The Google REST endpoints.
CALENDAR_URL = 'https://www.googleapis.com/calendar/v3'
TASKS_URL = 'https://tasks.googleapis.com/tasks/v1'
GMAIL_URL = 'https://gmail.googleapis.com/gmail/v1'
PEOPLE_URL = 'https://people.googleapis.com/v1'
DRIVE_URL = 'https://www.googleapis.com/drive/v3'
DOCS_URL = 'https://docs.googleapis.com/v1'
SHEETS_URL = 'https://sheets.googleapis.com/v4'
MEET_URL = 'https://meet.googleapis.com/v2/spaces'
MAPS_GEOCODE_URL = 'https://maps.googleapis.com/maps/api/geocode/json'
MAPS_ROUTES_URL = 'https://routes.googleapis.com/directions/v2:computeRoutes'

#: How long an API call may take.
CALL_TIMEOUT = 30


class GoogleServiceError(RuntimeError):
    """A Google service could not do what was asked."""


@dataclass
class GoogleEvent:
    """One appointment, in the owner's own words."""

    identifier: str = ''
    title: str = ''
    start: str = ''
    end: str = ''
    location: str = ''
    meet_link: str = ''
    calendar: str = ''
    source: str = ''

    def as_dict(self) -> dict:
        return {
            'identifier': self.identifier, 'title': self.title, 'start': self.start,
            'end': self.end, 'location': self.location, 'meet_link': self.meet_link,
            'calendar': self.calendar, 'source': self.source,
        }

    def when(self) -> str:
        """The time, as the owner would read it."""
        for value in (self.start, self.end):
            if value:
                try:
                    moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
                    return moment.strftime('%A %d %B, %H:%M')
                except ValueError:
                    continue
        return self.start or ''


@dataclass
class GoogleTask:
    """One task."""

    identifier: str = ''
    title: str = ''
    due: str = ''
    status: str = 'needsAction'
    notes: str = ''
    source: str = ''

    def overdue(self, now: datetime) -> bool:
        """Whether the task is past its date."""
        if self.status == 'completed' or not self.due:
            return False
        try:
            due = datetime.fromisoformat(self.due.replace('Z', '+00:00')).date()
        except ValueError:
            return False
        return due < now.date()

    def as_dict(self) -> dict:
        return {'identifier': self.identifier, 'title': self.title, 'due': self.due,
                'status': self.status, 'notes': self.notes, 'source': self.source}


@dataclass
class Receipt:
    """What was done, and where it came from.

    A receipt is the record of one action: the source it came from, the
    exact action, the outcome, and when. Secrets are not in it.
    """

    action: str = ''
    outcome: str = ''
    source: str = ''
    source_link: str = ''
    at: float = 0.0
    details: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {'action': self.action, 'outcome': self.outcome, 'source': self.source,
                'source_link': self.source_link, 'at': self.at, 'details': self.details}


#: The things a receipt must never carry, and the value that follows them.
SECRET_VALUE = re.compile(
    r'((?:access_token|refresh_token|client_secret|id_token|authorization)'
    r'["\']?\s*[:=]\s*["\']?)([^"\'\s,}]+)', re.IGNORECASE)

#: A bearer token on its own.
BEARER = re.compile(r'Bearer\s+[A-Za-z0-9._\-]+', re.IGNORECASE)

#: An API key, in a URL or in a pair. The Maps key is a secret too.
KEY_VALUE = re.compile(
    r"""((?:[?&]key=|api_key['"]?\s*[:=]\s*['"]?))([^'"\s,}]+)""",
    re.IGNORECASE)


def redact(text: str) -> str:
    """Take the secrets out of a text that is about to be kept.

    The key is kept so that the receipt still says *what* was removed,
    and the value is gone.
    """
    if not isinstance(text, str):
        return ''
    text = SECRET_VALUE.sub(r'\1[redacted]', text)
    text = BEARER.sub('[redacted]', text)
    return KEY_VALUE.sub(r'\1[redacted]', text)


class GoogleServices:
    """The Google APIs, behind the owner's connection."""

    def __init__(self, accounts: GoogleAccounts, *, transport=None, now=None):
        self.accounts = accounts
        self.transport = transport
        self._now = now or time.time
        self._review_context = local()

    @contextmanager
    def reviewed_action(self, check):
        """Keep a Stop checkpoint for every subrequest on this worker only."""
        previous = getattr(self._review_context, 'check', None)
        self._review_context.check = check
        context = getattr(self.accounts, 'operation_context', None)
        try:
            with context(check) if context is not None else nullcontext():
                yield
        finally:
            self._review_context.check = previous

    # -- the transport -------------------------------------------------------

    def _request(self, method: str, url: str, *, token: str, params=None,
                 json_body=None, headers=None, service=None):
        """One call to Google, with the owner's token.

        A token that has died is refreshed once, and the call is made one
        more time. When Google will not take it at all — the owner
        revoked the app's access, or the grant made in testing mode has
        run out — the grant is forgotten and the owner is told to connect
        the service again.
        """
        import httpx

        # gmail.compose also permits sending. Restrict Gmail at the request
        # boundary so even a future caller cannot invoke a send operation.
        parsed = urlparse(url)
        gmail = (service is GoogleService.GMAIL or parsed.hostname == 'gmail.googleapis.com'
                 or (parsed.hostname == 'www.googleapis.com' and parsed.path.startswith('/gmail/')))
        if gmail:
            canonical = f'{GMAIL_URL}/users/me/'
            allowed_read = (method.upper() == 'GET' and url.startswith(canonical)
                            and re.fullmatch(r'(?:messages|drafts)(?:/[A-Za-z0-9_-]+)?',
                                             url[len(canonical):]) is not None)
            allowed_draft = method.upper() == 'POST' and url == canonical + 'drafts'
            if not (allowed_read or allowed_draft):
                raise GoogleServiceError('JARVIS permits Gmail reads and draft creation only.')
        response = None
        for attempt in (0, 1):
            checkpoint = getattr(self._review_context, 'check', None)
            if checkpoint is not None:
                checkpoint()
            # A call that is paid for with a key, and not with a token,
            # carries no Authorization header at all: Google rejects an
            # empty bearer rather than ignoring it.
            request_headers = {'Accept': 'application/json'}
            if token:
                request_headers['Authorization'] = f'Bearer {token}'
            request_headers.update(headers or {})
            try:
                with httpx.Client(timeout=CALL_TIMEOUT, trust_env=False,
                                  transport=as_transport(self.transport)) as client:
                    response = client.request(method, url, params=params,
                                             json=json_body, headers=request_headers)
            except Exception as error:
                # The message is redacted: an error from the network can
                # carry the URL, and the URL carries the Maps key.
                message = redact(str(error))
                for secret in (token, (headers or {}).get('X-Goog-Api-Key'), (params or {}).get('key')):
                    if secret:
                        message = message.replace(secret, '[redacted]')
                raise GoogleServiceError(f'Google could not be reached: {message}') from None
            if response.status_code != 401 or attempt == 1:
                break
            if checkpoint is not None:
                checkpoint()
            renewed, _reason = self._renew(service)
            if not renewed:
                break
            token = renewed
        if response.status_code == 401:
            raise GoogleServiceError(self._unauthorized_message(token))
        if response.status_code >= 400:
            raise GoogleServiceError(
                f'Google refused the request ({response.status_code}).')
        if not response.content:
            return {}
        try:
            payload = response.json()
        except ValueError:
            raise GoogleServiceError('Google did not return a readable answer.') from None
        return payload if isinstance(payload, dict) else {}

    def _renew(self, service):
        """One refresh, when the call was made with the owner's token."""
        if service is None or self.accounts is None:
            return '', ''
        try:
            return self.accounts.handle_unauthorized(service)
        except Exception:
            return '', ''

    @staticmethod
    def _unauthorized_message(token: str) -> str:
        """Why Google would not take the credential."""
        if not token:
            return ('Google rejected the Maps key. Check that the key is '
                    'correct, that the API is enabled for the project, and '
                    'that the key is allowed to use it.')
        return 'Google rejected the connection. Connect it again.'

    # -- Calendar ------------------------------------------------------------

    def calendar_events(self, *, calendar_id: str = 'primary', now=None,
                        days: int = 1) -> list:
        """The appointments in a window, read only."""
        token = self.accounts.require(GoogleService.CALENDAR)
        moment = now or datetime.now(timezone.utc)
        if moment.tzinfo is None:
            moment = moment.astimezone()
        start = moment.isoformat()
        end = (moment.fromtimestamp(moment.timestamp() + days * 86400,
                                    tz=timezone.utc)).isoformat()
        payload = self._request('GET', f'{CALENDAR_URL}/calendars/{calendar_id}/events',
                                token=token, service=GoogleService.CALENDAR, params={
                                    'timeMin': start, 'timeMax': end,
                                    'singleEvents': 'true', 'orderBy': 'startTime',
                                    'maxResults': 50})
        all_items = list(payload.get('items', []) or [])
        seen_tokens = set()
        while payload.get('nextPageToken'):
            page = payload['nextPageToken']
            if page in seen_tokens or len(all_items) >= 1000:
                raise GoogleServiceError('Calendar snapshot was incomplete; narrow the selected calendar/window.')
            seen_tokens.add(page)
            payload = self._request('GET', f'{CALENDAR_URL}/calendars/{calendar_id}/events', token=token,
                service=GoogleService.CALENDAR, params={'timeMin':start,'timeMax':end,'singleEvents':'true',
                'orderBy':'startTime','maxResults':50,'pageToken':page})
            all_items.extend(payload.get('items',[]) or [])
        events = []
        for item in all_items:
            if not isinstance(item, dict):
                continue
            if item.get('status') == 'cancelled':
                continue
            conference = item.get('conferenceData') or {}
            events.append(GoogleEvent(
                identifier=item.get('id', ''),
                title=item.get('summary', '') or '(no title)',
                start=(item.get('start') or {}).get('dateTime') or (item.get('start') or {}).get('date', ''),
                end=(item.get('end') or {}).get('dateTime') or (item.get('end') or {}).get('date', ''),
                location=item.get('location', ''),
                meet_link=conference.get('entryPoints', [{}])[0].get('uri', '')
                if conference.get('entryPoints') else '',
                calendar=item.get('organizer', {}).get('email', ''),
                source=f'Google Calendar · {calendar_id}',
            ))
        return events

    def create_event(self, *, title: str, start: str, end: str,
                     calendar_id: str = 'primary', location: str = '') -> Receipt:
        """Create an appointment, after the owner has approved it."""
        token = self.accounts.require(GoogleService.CALENDAR, write=True)
        payload = self._request('POST', f'{CALENDAR_URL}/calendars/{calendar_id}/events',
                                token=token, service=GoogleService.CALENDAR, json_body={
                                    'summary': title,
                                    'start': {'dateTime': start},
                                    'end': {'dateTime': end},
                                    'location': location,
                                })
        identifier = payload.get('id', '')
        return Receipt(action=f'Created the appointment "{title}"',
                       outcome='the appointment is in the calendar',
                       source='Google Calendar', source_link=identifier,
                       at=self._now(), details={'identifier': identifier,
                                                'title': title, 'start': start})

    def delete_event(self, identifier: str, *, calendar_id: str = 'primary') -> Receipt:
        """Remove an appointment, after the owner has approved it."""
        token = self.accounts.require(GoogleService.CALENDAR, write=True)
        self._request('DELETE',
                      f'{CALENDAR_URL}/calendars/{calendar_id}/events/{identifier}',
                      token=token, service=GoogleService.CALENDAR)
        return Receipt(action=f'Removed the appointment {identifier}',
                       outcome='the appointment is gone from the calendar',
                       source='Google Calendar', source_link=identifier,
                       at=self._now(), details={'identifier': identifier})

    # -- Tasks ---------------------------------------------------------------

    def tasks(self, *, task_list: str = '@default', now=None) -> list:
        """The tasks of one list, read only."""
        token = self.accounts.require(GoogleService.TASKS)
        payload = self._request('GET', f'{TASKS_URL}/lists/{task_list}/tasks',
                                token=token, service=GoogleService.TASKS, params={'maxResults': 100,
                                                     'showCompleted': 'false'})
        all_items = list(payload.get('items', []) or [])
        seen_tokens = set()
        while payload.get('nextPageToken'):
            page = payload['nextPageToken']
            if page in seen_tokens or len(all_items) >= 1000:
                raise GoogleServiceError('Tasks snapshot was incomplete; select a smaller task list.')
            seen_tokens.add(page)
            payload = self._request('GET', f'{TASKS_URL}/lists/{task_list}/tasks',token=token,
                service=GoogleService.TASKS,params={'maxResults':100,'showCompleted':'false','pageToken':page})
            all_items.extend(payload.get('items',[]) or [])
        tasks = []
        for item in all_items:
            if not isinstance(item, dict):
                continue
            tasks.append(GoogleTask(
                identifier=item.get('id', ''),
                title=item.get('title', '') or '(no title)',
                due=item.get('due', '')[:10],
                status=item.get('status', 'needsAction'),
                notes=item.get('notes', ''),
                source=f'Google Tasks · {task_list}',
            ))
        return tasks

    def complete_task(self, identifier: str, *, task_list: str = '@default') -> Receipt:
        """Mark a task done, after the owner has approved it."""
        token = self.accounts.require(GoogleService.TASKS, write=True)
        self._request('PATCH', f'{TASKS_URL}/lists/{task_list}/tasks/{identifier}',
                      token=token, service=GoogleService.TASKS, json_body={'status': 'completed'})
        return Receipt(action=f'Completed the task {identifier}',
                       outcome='the task is marked done',
                       source='Google Tasks', source_link=identifier,
                       at=self._now(), details={'identifier': identifier})

    # -- Gmail ---------------------------------------------------------------

    def messages(self, *, query: str = '', limit: int = 10) -> list:
        """The message headers that match a search, read only."""
        token = self.accounts.require(GoogleService.GMAIL)
        params = {'maxResults': max(1, min(int(limit), 50))}
        if query:
            params['q'] = query
        payload = self._request('GET', f'{GMAIL_URL}/users/me/messages', token=token, service=GoogleService.GMAIL,
                                params=params)
        messages = []
        for item in payload.get('messages', []) or []:
            if not isinstance(item, dict):
                continue
            messages.append({'id': item.get('id', ''),
                             'thread': item.get('threadId', ''),
                             'source': 'Gmail'})
        return messages

    def message(self, identifier: str, *, body: bool = False) -> dict:
        """One message, read only."""
        token = self.accounts.require(GoogleService.GMAIL)
        payload = self._request('GET', f'{GMAIL_URL}/users/me/messages/{identifier}',
                                token=token, service=GoogleService.GMAIL, params={'format': 'full' if body else 'metadata'})
        headers = {item.get('name', '').casefold(): item.get('value', '')
                   for item in (payload.get('payload', {}) or {}).get('headers', []) or []
                   if isinstance(item, dict)}
        # A plain text part is preferred; an HTML-only message is
        # converted to text, so the owner and the suggestions can read it.
        content=redact(email_understanding.body_text(payload.get('payload',{})))[:12000] if body else ''
        return {'body':content, 'thread_id':payload.get('threadId',''), 'id': identifier, 'from': headers.get('from', ''),
                'subject': headers.get('subject', ''), 'date': headers.get('date', ''),
                'message_id':headers.get('message-id',''), 'references':headers.get('references',''),
                'snippet': redact(payload.get('snippet', '')),
                'source': 'Gmail', 'source_link': identifier}

    def draft_reply(self, *, thread_id: str, body: str, to: str = '', subject: str = '',
                    message_id: str = '', references: str = '') -> Receipt:
        """Prepare a reply, but do not send it.

        The owner reads it and says yes before anything leaves.
        """
        token = self.accounts.require(GoogleService.GMAIL, write=True)
        message = {'raw': _rfc_message(to=to, body=body, subject=subject,
                    in_reply_to=message_id, references=' '.join(x for x in (references,message_id) if x))}
        payload = self._request('POST', f'{GMAIL_URL}/users/me/drafts', token=token, service=GoogleService.GMAIL,
                                json_body={'message': {**message, 'threadId': thread_id}})
        identifier = payload.get('id', '')
        return Receipt(action=f'Prepared a reply in the thread {thread_id}',
                       outcome='the reply is a draft and has not been sent',
                       source='Gmail', source_link=identifier, at=self._now(),
                       details={'identifier': identifier, 'thread': thread_id,
                                'to': to, 'body': redact(body)})

    def gmail_draft(self, identifier: str) -> dict:
        """Read an existing unsent draft back in Google's raw MIME format."""
        if not re.fullmatch(r'[A-Za-z0-9_-]+', identifier):
            raise GoogleServiceError('Google returned no valid draft identifier.')
        token = self.accounts.require(GoogleService.GMAIL)
        payload = self._request('GET', f'{GMAIL_URL}/users/me/drafts/{identifier}',
                                token=token, service=GoogleService.GMAIL,
                                params={'format': 'raw'})
        if payload.get('id') != identifier:
            raise GoogleServiceError('The created Gmail draft could not be read back.')
        return payload

    def gmail_drafts(self, *, limit: int = 10) -> list:
        """The drafts that are waiting, read only.

        A draft is a draft: listing them never sends anything.
        """
        token = self.accounts.require(GoogleService.GMAIL)
        payload = self._request('GET', f'{GMAIL_URL}/users/me/drafts', token=token, service=GoogleService.GMAIL,
                                params={'maxResults': max(1, min(int(limit), 50))})
        drafts = []
        for item in payload.get('drafts', []) or []:
            if not isinstance(item, dict):
                continue
            message = item.get('message', {}) or {}
            headers = {entry.get('name', ''): entry.get('value', '')
                       for entry in (message.get('payload', {}) or {}).get('headers', []) or []
                       if isinstance(entry, dict)}
            drafts.append({'id': item.get('id', ''),
                           'thread': message.get('threadId', ''),
                           'subject': headers.get('Subject', ''),
                           'to': headers.get('To', ''),
                           'source': 'Gmail', 'source_link': item.get('id', '')})
        return drafts

    def create_draft(self, *, to: str = '', subject: str = '', body: str = '') -> Receipt:
        """Prepare a new draft, and do not send it.

        The owner reads it, and says yes, before anything leaves.
        """
        token = self.accounts.require(GoogleService.GMAIL, write=True)
        raw = _rfc_message(to=to, subject=subject, body=body)
        payload = self._request('POST', f'{GMAIL_URL}/users/me/drafts', token=token, service=GoogleService.GMAIL,
                                json_body={'message': {'raw': raw}})
        identifier = payload.get('id', '')
        return Receipt(action=f'Prepared a draft to {to or "(no address)"}',
                       outcome='the draft is a draft and has not been sent',
                       source='Gmail', source_link=identifier, at=self._now(),
                       details={'identifier': identifier, 'to': to,
                                'subject': subject, 'body': redact(body)})

    # -- Contacts ------------------------------------------------------------

    def contacts(self, *, query: str = '', limit: int = 25) -> list:
        """The owner's contacts, read only."""
        token = self.accounts.require(GoogleService.CONTACTS)
        payload = self._request('GET', f'{PEOPLE_URL}/people/me/connections',
                                token=token, service=GoogleService.CONTACTS, params={
                                    'personFields': 'names,emailAddresses,phoneNumbers',
                                    'pageSize': max(1, min(int(limit), 100))})
        people = []
        for person in payload.get('connections', []) or []:
            if not isinstance(person, dict):
                continue
            names = person.get('names', []) or []
            email = (person.get('emailAddresses', []) or [{}])[0].get('value', '')
            people.append({'name': (names[0].get('displayName', '') if names else ''),
                           'email': email, 'resource': person.get('resourceName', ''),
                           'source': 'Google Contacts'})
        if query and query.casefold() not in ('*', ''):
            needle = query.casefold()
            people = [person for person in people
                      if needle in person['name'].casefold()
                      or needle in person['email'].casefold()]
        return people

    # -- Meet -----------------------------------------------------------------

    def meet_space(self, name: str) -> dict:
        """Read one owner-supplied Meet space/code; Google has no spaces.list."""
        identifier = name.removeprefix('spaces/')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', identifier):
            raise GoogleServiceError('Enter a Meet meeting code or spaces identifier.')
        token = self.accounts.require(GoogleService.MEET)
        payload = self._request('GET', f'{MEET_URL}/{quote(identifier, safe="")}',
                                token=token, service=GoogleService.MEET)
        return {'name': payload.get('name', ''),
                'meeting_code': payload.get('meetingCode', ''),
                'meeting_uri': payload.get('meetingUri', ''), 'source': 'Google Meet'}

    # -- Drive, Docs and Sheets ----------------------------------------------

    def drive_files(self, *, query: str = '', limit: int = 25) -> list:
        """The files the owner has, read only."""
        token = self.accounts.require(GoogleService.DRIVE)
        payload = self._request('GET', f'{DRIVE_URL}/files', token=token, service=GoogleService.DRIVE, params={
            'q': query or None, 'pageSize': max(1, min(int(limit), 100)),
            'fields': 'files(id,name,mimeType,modifiedTime,webViewLink)'})
        files = []
        for item in payload.get('files', []) or []:
            if not isinstance(item, dict):
                continue
            files.append({'id': item.get('id', ''), 'name': item.get('name', ''),
                          'mime': item.get('mimeType', ''),
                          'modified': item.get('modifiedTime', ''),
                          'link': item.get('webViewLink', ''),
                          'source': 'Google Drive'})
        return files

    def create_document(self, *, title: str, body: str = '') -> Receipt:
        """Create a document, after the owner has approved it."""
        token = self.accounts.require(GoogleService.DOCS, write=True)
        payload = self._request('POST', f'{DOCS_URL}/documents', token=token, service=GoogleService.DOCS,
                                json_body={'title': title})
        identifier = payload.get('documentId', '')
        if body:
            self._request('POST', f'{DOCS_URL}/documents/{identifier}:batchUpdate',
                          token=token, service=GoogleService.DOCS, json_body={'requests': [{
                              'insertText': {'location': {'index': 1}, 'text': body}}]})
        return Receipt(action=f'Created the document "{title}"',
                       outcome='the document was created',
                       source='Google Docs', source_link=identifier, at=self._now(),
                       details={'identifier': identifier, 'title': title})

    def read_document(self, identifier: str, *, include_formatting: bool = False) -> dict:
        """Read every tab (including child tabs), retaining its identity.

        This is a text projection with optional indexed boolean text styles,
        not a rich-document export. Reading all tabs also prevents
        replaceAllText from changing unreviewed, hidden tabs.
        """
        from urllib.parse import quote
        token = self.accounts.require(GoogleService.DOCS)
        payload = self._request('GET', f'{DOCS_URL}/documents/{quote(identifier, safe="")}',
                                token=token, service=GoogleService.DOCS,
                                params={'includeTabsContent': 'true'})
        def text_runs(node):
            if isinstance(node, dict):
                if 'textRun' in node:
                    return node['textRun'].get('content', '')
                return ''.join(text_runs(value) for value in node.values())
            if isinstance(node, list):
                return ''.join(text_runs(value) for value in node)
            return ''
        def formatting(node):
            runs = []
            if isinstance(node, dict):
                if 'textRun' in node:
                    run = node['textRun']
                    content = run.get('content', '')
                    runs.append({'start': node.get('startIndex'), 'end': node.get('endIndex'),
                                 'text': redact(content), 'redacted': content != redact(content),
                                 'style': {key: bool(run.get('textStyle', {}).get(key, False))
                                           for key in ('bold','italic','underline','strikethrough')
                                           if key in run.get('textStyle', {})}})
                else:
                    for value in node.values():
                        runs.extend(formatting(value))
            elif isinstance(node, list):
                for value in node:
                    runs.extend(formatting(value))
            return runs
        tabs = []
        def visit(nodes):
            for tab in nodes:
                properties = tab.get('tabProperties', {})
                document = tab.get('documentTab', {})
                tabs.append({'id': properties.get('tabId', ''),
                             'title': redact(properties.get('title', '')),
                             'text': redact(text_runs(document))})
                if include_formatting:
                    tabs[-1]['formatting'] = formatting(document.get('body', {}))
                visit(tab.get('childTabs', []))
        visit(payload.get('tabs', []))
        text = ''.join(tab['text'] for tab in tabs) if tabs else text_runs(payload.get('body', {}))
        result = {'identifier': identifier, 'title': payload.get('title', ''),
                  'text': redact(text), 'source': 'Google Docs', 'source_link': identifier}
        if tabs:
            result['tabs'] = tabs
        if payload.get('revisionId'):
            result['revision_id'] = payload['revisionId']
        return result

    def read_spreadsheet(self, identifier: str, *, range: str = 'A1:B2', unformatted: bool = False) -> dict:
        """Read a few cells of a sheet, read only."""
        token = self.accounts.require(GoogleService.SHEETS)
        payload = self._request(
            'GET', f'{SHEETS_URL}/spreadsheets/{identifier}/values/{range}',
            token=token, service=GoogleService.SHEETS,
            params={'valueRenderOption':'UNFORMATTED_VALUE'} if unformatted else None)
        values = payload.get('values', []) or []
        return {'identifier': identifier, 'range': range, 'values': values,
                'source': 'Google Sheets', 'source_link': identifier}

    def create_spreadsheet(self, *, title: str, values: list = None) -> Receipt:
        """Create a sheet, after the owner has approved it."""
        token = self.accounts.require(GoogleService.SHEETS, write=True)
        payload = self._request('POST', f'{SHEETS_URL}/spreadsheets', token=token, service=GoogleService.SHEETS,
                                json_body={'properties': {'title': title}})
        identifier = payload.get('spreadsheetId', '')
        if values:
            self._request('PUT',
                          f'{SHEETS_URL}/spreadsheets/{identifier}/values/A1',
                          token=token, service=GoogleService.SHEETS, json_body={'values': values},
                          params={'valueInputOption': 'RAW'})
        return Receipt(action=f'Created the sheet "{title}"',
                       outcome='the sheet was created',
                       source='Google Sheets', source_link=identifier, at=self._now(),
                       details={'identifier': identifier, 'title': title})

    # -- Maps ----------------------------------------------------------------

    def map_link(self, latitude: float, longitude: float) -> str:
        """A Maps link for a place. No key, no secret."""
        from urllib.parse import urlencode

        params = {'api': '1', 'query': f'{latitude},{longitude}'}
        return f'https://www.google.com/maps/search/?{urlencode(params)}'

    def geocode(self, address: str, *, api_key: str = '') -> dict:
        """What a place is, in the owner's own words.

        Without a key there is no answer, and the tree says so rather
        than guessing.
        """
        if not api_key:
            raise GoogleServiceError(
                'No Google Maps key is configured, so the place cannot be looked '
                'up.')
        payload = self._request('GET', MAPS_GEOCODE_URL, token='', params={
            'address': address, 'key': api_key})
        status = payload.get('status', 'OK')
        if status not in ('OK', 'ZERO_RESULTS'):
            raise GoogleServiceError(
                'Google rejected the Maps request. Check the API key restrictions, enabled APIs, billing and quota.')
        results = payload.get('results', []) or []
        if not results:
            raise GoogleServiceError('Google did not find that place.')
        first = results[0]
        geometry = first.get('geometry', {}) or {}
        place = geometry.get('location', {}) or {}
        return {'address': first.get('formatted_address', address),
                'latitude': place.get('lat'), 'longitude': place.get('lng'),
                'source': 'Google Maps'}

    def travel_time(self, *, origin: str, destination: str, mode: str = 'driving',
                    api_key: str = '', traffic: bool = False) -> dict:
        """How long the way takes, when the owner has allowed a Maps key.

        Without a key there is no estimate, and the tree says so rather
        than guessing.
        """
        if not api_key:
            raise GoogleServiceError(
                'No Google Maps key is configured, so the travel time cannot be '
                'estimated. The owner has to add one, or approve the route '
                'without an estimate.')
        # A route is paid for with the owner's own key. The key is
        # restricted to the Maps APIs in the Google Cloud console, and
        # that restriction is the permission: no OAuth grant is asked for
        # and none is needed.
        modes = {'driving': 'DRIVE', 'walking': 'WALK', 'bicycling': 'BICYCLE', 'transit': 'TRANSIT'}
        if mode not in modes:
            raise GoogleServiceError('That Google Maps travel mode is not supported.')

        def waypoint(value):
            try:
                latitude, longitude = map(float, value.split(','))
                if -90 <= latitude <= 90 and -180 <= longitude <= 180:
                    return {'location': {'latLng': {'latitude': latitude, 'longitude': longitude}}}
            except (ValueError, TypeError):
                pass
            return {'address': value}

        payload = self._request('POST', MAPS_ROUTES_URL, token='', headers={
            'X-Goog-Api-Key': api_key,
            'X-Goog-FieldMask': 'routes.duration,routes.distanceMeters'}, json_body={
                'origin': waypoint(origin), 'destination': waypoint(destination),
                'travelMode': modes[mode], **({'routingPreference':'TRAFFIC_AWARE'} if traffic and mode=='driving' else {})})
        routes = payload.get('routes', []) or []
        if not routes:
            raise GoogleServiceError('Google did not find a route between those places.')
        try:
            seconds = float(routes[0]['duration'].removesuffix('s'))
            distance = int(routes[0]['distanceMeters'])
        except (KeyError, ValueError, TypeError, AttributeError):
            raise GoogleServiceError('Google returned an unreadable route estimate.') from None
        return {'seconds': seconds, 'metres': distance, 'mode': mode, 'summary': ''}



def _rfc_message(*, to: str, body: str, subject: str = '', in_reply_to: str = '', references: str = '') -> str:
    """A message in the form Google accepts."""
    import base64
    from email.message import EmailMessage
    from email.policy import SMTP

    message = EmailMessage(policy=SMTP)
    if to:
        message['To'] = to
    if subject:
        message['Subject'] = subject
    if in_reply_to:
        message['In-Reply-To'] = in_reply_to
    if references:
        message['References'] = references
    message.set_content(body or '', charset='utf-8')
    return base64.urlsafe_b64encode(message.as_bytes()).decode('ascii')



__all__ = ['CALENDAR_URL', 'DRIVE_URL', 'GMAIL_URL', 'GoogleEvent', 'GoogleServiceError',
           'GoogleServices', 'GoogleTask', 'MAPS_ROUTES_URL', 'MEET_URL', 'PEOPLE_URL',
           'Receipt', 'SHEETS_URL', 'TASKS_URL', 'redact']
