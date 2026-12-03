"""Exercise real request shapes and failure boundaries without owner credentials."""
import base64
from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.parser import BytesParser
import json
from threading import Event

import httpx
import pytest

from core.google.accounts import GoogleAccountError, GoogleService
from core.google.services import GMAIL_URL, GoogleServiceError, GoogleServices
from core.google.maps import MapsController
from core.google.usage import DailyLimit
from core.store import Store
from tests.test_google_lifecycle import connected, FakeVault


@pytest.mark.parametrize('reply', [False, True])
def test_gmail_draft_contains_base64url_mime_and_thread_in_message(tmp_path, reply):
    seen = []
    def transport(request):
        seen.append(request)
        return httpx.Response(200, json={'id': 'draft-1'})
    accounts = connected(Store(tmp_path/'history.sqlite3'), FakeVault(), GoogleService.GMAIL, write=True)
    services = GoogleServices(accounts, transport=transport)
    if reply:
        services.draft_reply(thread_id='thread-1', to='owner@example.com', body='வணக்கம் Mihran')
    else:
        services.create_draft(to='owner@example.com', subject='தமிழ்', body='வணக்கம் Mihran')
    body = json.loads(seen[0].content)
    message = BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(body['message']['raw']))
    assert message['To'] == 'owner@example.com'
    assert 'வணக்கம் Mihran' in message.get_content()
    if reply:
        assert body['message']['threadId'] == 'thread-1'
        assert 'threadId' not in body
    else:
        assert message['Subject'] == 'தமிழ்'
    assert len(seen) == 1
    assert seen[0].url.path.endswith('/drafts')


@pytest.mark.parametrize('path', ['messages/send','drafts/send','drafts/d1/send',
                                  'drafts/../messages/send','messages/batchModify'])
def test_sending_is_refused_before_any_gmail_request(path):
    seen = []
    services = GoogleServices(None, transport=lambda request: seen.append(request))
    with pytest.raises(GoogleServiceError, match='draft creation only'):
        services._request('POST', f'{GMAIL_URL}/users/me/{path}', token='test-token', service=GoogleService.GMAIL)
    assert seen == []


@pytest.mark.parametrize('status', [429, 500, 503])
def test_transient_refresh_failure_keeps_the_grant(tmp_path, status):
    vault = FakeVault()
    accounts = connected(Store(tmp_path/'history.sqlite3'), vault, expires_in=1,
                         transport=lambda request: httpx.Response(status, json={'error':'temporarily_unavailable'}))
    with pytest.raises(GoogleAccountError):
        accounts.require(GoogleService.CALENDAR)
    assert accounts.connected(GoogleService.CALENDAR)
    assert 'google-account:calendar' in vault.items


def test_network_refresh_failure_keeps_the_grant(tmp_path):
    def offline(request):
        raise httpx.ConnectError('offline', request=request)
    accounts = connected(Store(tmp_path/'history.sqlite3'), FakeVault(), expires_in=1, transport=offline)
    with pytest.raises(GoogleAccountError, match='Retry later'):
        accounts.require(GoogleService.CALENDAR)
    assert accounts.connected(GoogleService.CALENDAR)


def test_cancelled_oauth_exchange_never_saves_a_grant(tmp_path):
    accounts = connected(Store(tmp_path/'history.sqlite3'), FakeVault())
    request = accounts.begin(GoogleService.GMAIL, write=True)
    def exchange(_request, code):
        accounts.cancel(request.state)
        return {'access_token': 'discard-this-token'}
    with pytest.raises(GoogleAccountError, match='cancelled'):
        accounts.finish(request.state, 'test-code', token_exchange=exchange)
    assert not accounts.connected(GoogleService.GMAIL)
    assert not accounts._read_token('gmail')


def test_daily_limit_is_atomic_across_concurrent_instances(tmp_path):
    store = Store(tmp_path/'history.sqlite3')
    DailyLimit(store).set_cap(3)
    def reserve(_):
        return DailyLimit(store).reserve()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(reserve, range(16)))
    assert sum(results) == 3
    assert DailyLimit(store).used() == 3


def test_routes_uses_current_api_key_header_and_field_mask():
    seen=[]
    def transport(request):
        seen.append(request)
        return httpx.Response(200,json={'routes':[{'duration':'600s','distanceMeters':3000}]})
    services=GoogleServices(None,transport=transport)
    assert services.travel_time(origin='48.85,2.35',destination='Paris',api_key='test-maps-key')['seconds']==600
    request=seen[0]
    assert request.method=='POST'
    assert str(request.url)=='https://routes.googleapis.com/directions/v2:computeRoutes'
    assert request.headers['X-Goog-Api-Key']=='test-maps-key'
    assert request.headers['X-Goog-FieldMask']=='routes.duration,routes.distanceMeters'
    assert 'authorization' not in request.headers
    assert json.loads(request.content)['origin']['location']['latLng']['latitude']==48.85


def test_meet_reads_one_space_from_the_documented_endpoint(tmp_path):
    seen=[]
    def transport(request):
        seen.append(request)
        return httpx.Response(200,json={'name':'spaces/test-space','meetingCode':'abc-defg-hij'})
    accounts=connected(Store(tmp_path/'history.sqlite3'),FakeVault(),GoogleService.MEET)
    result=GoogleServices(accounts,transport=transport).meet_space('abc-defg-hij')
    assert result['meeting_code']=='abc-defg-hij'
    assert seen[0].url.path=='/v2/spaces/abc-defg-hij'


def test_late_phone_answer_cannot_revive_a_cancelled_job():
    from remote.jobs import JobStore, JobError
    jobs=JobStore()
    job=jobs.submit('LOCATION','Where?','{}',False)
    jobs.cancel(job.id)
    with pytest.raises(JobError,match='already ended'):
        jobs.answer_location(job.id,{'latitude':48.85,'longitude':2.35})
    assert jobs.get(job.id).state=='CANCELLED'


def test_draft_readback_uses_get_with_raw_format(tmp_path):
    seen=[]
    def transport(request):
        seen.append(request)
        return httpx.Response(200,json={'id':'draft-1','message':{'labelIds':['DRAFT'],'raw':''}})
    accounts=connected(Store(tmp_path/'history.sqlite3'),FakeVault(),GoogleService.GMAIL,write=True)
    draft=GoogleServices(accounts,transport=transport).gmail_draft('draft-1')
    assert draft['message']['labelIds']==['DRAFT']
    assert seen[0].method=='GET'
    assert seen[0].url.params['format']=='raw'
    assert seen[0].url.path.endswith('/drafts/draft-1')


def test_location_job_endpoint_requires_current_desktop_permission():
    from remote.pairing import PairingStore
    from remote.server import BridgeServer, BridgeRequest, BridgeHandlerError
    server=BridgeServer(PairingStore(),peer_id='synthetic-desktop',agent_version='test')
    job=server._jobs.submit('LOCATION','Where?','{}',False)
    request=BridgeRequest('POST',f'/api/jobs/{job.id}/answer',body=json.dumps({'latitude':48.85,'longitude':2.35}))
    with pytest.raises(BridgeHandlerError):
        server._answer_location(request,'synthetic-phone',job.id)
    assert server._jobs.get(job.id).state=='QUEUED'


def test_unsolicited_phone_timestamp_is_converted_from_milliseconds():
    from remote.pairing import PairingStore
    from remote.server import BridgeServer, BridgeRequest
    server=BridgeServer(PairingStore(),peer_id='synthetic-desktop',agent_version='test')
    server.set_location_allowed(lambda:True)
    readings=[]
    server.set_location_receiver(readings.append)
    server._phone_location(BridgeRequest('POST','/api/location',body=json.dumps({
        'latitude':48.85,'longitude':2.35,'captured_at':1796212800000})))
    assert readings[0]['captured_at']==1796212800
