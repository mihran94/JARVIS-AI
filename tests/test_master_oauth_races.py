"""Late network responses cannot undo consent changes or revive cancelled grants."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from core.google.accounts import GoogleAccountError, GoogleGrantEnded, GoogleService
from test_google_accounts import accounts, exchange

SERVICE=GoogleService.CALENDAR


def connect(accounts, token='old'):
    request=accounts.begin(SERVICE)
    accounts.finish(request.state,'synthetic-code',token_exchange=exchange({
        'access_token':token,'refresh_token':'synthetic-refresh','expires_in':3600}))


def test_cancelled_in_flight_exchange_never_stores_credentials(accounts):
    entered,release=Event(),Event()
    request=accounts.begin(SERVICE)
    def delayed(*_):
        entered.set();assert release.wait(5)
        return {'access_token':'synthetic-access'}
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(accounts.finish,request.state,'synthetic-code',token_exchange=delayed)
        assert entered.wait(5)
        assert accounts.cancel(request.state)
        release.set()
        with pytest.raises(GoogleAccountError):future.result(5)
    assert not accounts.connected(SERVICE)
    assert accounts._credential_store.items=={}


def test_concurrent_callback_can_commit_a_state_only_once(accounts):
    request=accounts.begin(SERVICE);barrier=Barrier(2)
    def delayed(*_):
        barrier.wait(5)
        return {'access_token':'synthetic-access'}
    def finish():
        try:
            accounts.finish(request.state,'synthetic-code',token_exchange=delayed)
            return True
        except GoogleAccountError:return False
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda _:finish(),range(2)))
    assert sum(results)==1
    assert accounts.connected(SERVICE)


@pytest.mark.parametrize('outcome',['success','grant-ended','scope-reduced'])
def test_stale_refresh_cannot_overwrite_or_forget_reconnected_grant(accounts,outcome):
    connect(accounts)
    entered,release=Event(),Event()
    def delayed(*_):
        entered.set();assert release.wait(5)
        if outcome=='grant-ended':raise GoogleGrantEnded('synthetic expired grant')
        return {'access_token':'stale-response',**({'scope':'unrequested-scope'} if outcome=='scope-reduced' else {})}
    accounts._refresh_at_google=delayed
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(accounts.refresh,SERVICE)
        assert entered.wait(5)
        accounts.forget(SERVICE)
        connect(accounts,'fresh-consent')
        revision=accounts.account().services[SERVICE.value]['consent_id']
        release.set()
        with pytest.raises(GoogleAccountError):future.result(5)
    assert accounts.stored_token(SERVICE)['access_token']=='fresh-consent'
    assert accounts.account().services[SERVICE.value]['consent_id']==revision


def test_revocation_removes_local_authority_before_network_request(accounts):
    connect(accounts)
    observed=[]
    accounts.revoke(SERVICE,token_request=lambda *_:observed.append(accounts.connected(SERVICE)))
    assert observed==[False]


def test_stop_after_rejected_response_prevents_even_credential_refresh(accounts):
    import httpx
    from core.google.services import GoogleServices
    from security.policy import Policy, Stopped
    from unittest.mock import Mock
    policy=Policy();ticket=policy.ticket()
    refresh=Mock(side_effect=AssertionError('Refresh must not start after Stop'))
    accounts.handle_unauthorized=refresh
    def respond(request):
        policy.stop()
        return httpx.Response(401)
    services=GoogleServices(accounts,transport=respond)
    with services.reviewed_action(lambda:policy.check(ticket)):
        with pytest.raises(Stopped):
            services._request('GET','https://www.googleapis.com/calendar/v3/users/me/calendarList',
                              token='synthetic-initial',service=SERVICE)
    refresh.assert_not_called()


def test_stopped_request_context_prevents_refresh_and_restores_thread_context(accounts):
    from security.policy import Policy, Stopped
    from core.google.services import GoogleServices
    from unittest.mock import Mock
    connect(accounts)
    policy=Policy();ticket=policy.ticket();policy.stop()
    accounts._refresh_at_google=Mock(side_effect=AssertionError('No credential HTTP after Stop'))
    services=GoogleServices(accounts)
    with services.reviewed_action(lambda:policy.check(ticket)):
        with pytest.raises(Stopped):accounts.refresh(SERVICE)
        with pytest.raises(Stopped):accounts.require(SERVICE)
    accounts._refresh_at_google.assert_not_called()
    assert accounts.require(SERVICE)=='old'
