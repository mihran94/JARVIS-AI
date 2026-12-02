"""The Google connection that survives a long day: expiry, refresh and revocation.

WHAT IS COVERED
    * Gmail asks for `compose`, never for `send`. The code cannot send a
      message, because the permission to send is never asked for.
    * A token that is about to expire is refreshed before the call, and
      the new token goes back into the credential store.
    * A token that Google rejects is refreshed once, and the call is made
      again.
    * A grant that has ended — the owner revoked it, or the seven days of
      testing mode are over — is forgotten, and the owner is told to
      connect the service again.
    * A Maps call is paid for with the owner's own key, so it needs no
      OAuth grant, and a wrong key says so.

Everything here runs without Google: the token endpoint is reached through
a transport that answers for it.
"""
import json

import httpx
import pytest

from core.google.accounts import (GoogleAccountError, GoogleAccounts, GoogleGrantEnded,
                                   GoogleService, READ_SCOPES, WRITE_SCOPES,
                                   requested_scopes)
from core.google.maps import MapsController
from core.google.services import GoogleServiceError, GoogleServices


class FakeVault:
    """A credential store that keeps what it is given, in memory."""

    def __init__(self):
        self.items = {}
        self.deleted = []

    def get(self, provider):
        return self.items.get(provider, '')

    def put(self, provider, secret):
        self.items[provider] = secret

    def delete(self, provider):
        self.deleted.append(provider)
        self.items.pop(provider, None)


def token_transport(payloads):
    """A token endpoint that answers with the payloads it is given."""
    calls = []

    def transport(request):
        calls.append(request)
        payload = payloads[0] if payloads else {}
        status = payload.pop('status', 200)
        body = {key: value for key, value in payload.items() if key != 'status'}
        return httpx.Response(status, json=body)

    return transport, calls


def api_transport(statuses, payloads):
    """An API that answers with the statuses it is given, in order."""
    calls = []

    def transport(request):
        calls.append(request)
        index = min(len(calls) - 1, len(statuses) - 1)
        code = statuses[index]
        body = payloads[min(index, len(payloads) - 1)]
        return httpx.Response(code, json=body)

    return transport, calls


@pytest.fixture
def store(tmp_path):
    from core.store import Store

    return Store(tmp_path / 'history.sqlite3')


@pytest.fixture
def vault():
    return FakeVault()


def connected(store, vault, service=GoogleService.CALENDAR, *, transport=None,
              write=False, expires_in=3600, now=1000.0):
    """An account with one service connected, and a token endpoint."""
    accounts = GoogleAccounts(store, vault, client_id='client-123',
                              client_secret='secret-456', now=lambda: now,
                              transport=transport)
    request = accounts.begin(service, write=write)
    accounts.finish(request.state, 'the-code',
                    token_exchange=lambda request, code: {
                        'access_token': 'at-1', 'refresh_token': 'rt-1',
                        'expires_in': expires_in})
    return accounts


# -- the Gmail scopes ---------------------------------------------------------

def test_gmail_asks_for_compose_and_never_for_send():
    """The permission to send a message is never asked for."""
    assert WRITE_SCOPES[GoogleService.GMAIL] == (
        'https://www.googleapis.com/auth/gmail.compose')
    for scopes in (READ_SCOPES, WRITE_SCOPES):
        for scope in scopes.values():
            assert 'gmail.send' not in scope


def test_the_requested_gmail_scopes_are_read_and_compose():
    read = requested_scopes(GoogleService.GMAIL)
    write = requested_scopes(GoogleService.GMAIL, write=True)
    assert read == ('https://www.googleapis.com/auth/gmail.readonly',)
    assert write == ('https://www.googleapis.com/auth/gmail.readonly',
                     'https://www.googleapis.com/auth/gmail.compose')


def test_the_code_cannot_send_a_message():
    """There is no way to send, because the permission is never asked for."""
    import inspect

    from core.google import services

    source = inspect.getsource(services)
    assert 'gmail/send' not in source
    assert 'def send' not in source
    assert 'messages.send' not in source


# -- the token lifecycle ------------------------------------------------------

def test_a_token_about_to_expire_is_refreshed_before_the_call(store, vault):
    transport, calls = token_transport([{'access_token': 'at-2',
                                          'expires_in': 3600}])
    accounts = connected(store, vault, transport=transport, expires_in=60)
    token = accounts.require(GoogleService.CALENDAR)
    assert token == 'at-2'
    assert calls, 'the token endpoint was not asked for a new token'
    body = calls[0].content.decode()
    assert 'grant_type=refresh_token' in body
    assert 'refresh_token=rt-1' in body


def test_the_refreshed_token_goes_back_into_the_credential_store(store, vault):
    transport, _calls = token_transport([{'access_token': 'at-2',
                                          'expires_in': 3600}])
    accounts = connected(store, vault, transport=transport, expires_in=60)
    accounts.require(GoogleService.CALENDAR)
    assert 'at-2' in vault.items['google-account:calendar']
    assert 'at-2' not in json.dumps(store.get(accounts.ACCOUNT_KEY, {}))


def test_a_token_that_is_still_good_is_not_refreshed(store, vault):
    transport, calls = token_transport([{'access_token': 'at-2'}])
    accounts = connected(store, vault, transport=transport, expires_in=3600)
    assert accounts.require(GoogleService.CALENDAR) == 'at-1'
    assert calls == [], 'a good token was refreshed for no reason'


def test_a_revoked_grant_is_forgotten_and_the_owner_is_told(store, vault):
    """Google ending the grant is not ignored, and not kept either."""
    transport, _calls = token_transport([{'status': 400,
                                          'error': 'invalid_grant'}])
    accounts = connected(store, vault, transport=transport, expires_in=60)
    with pytest.raises(GoogleGrantEnded):
        accounts.require(GoogleService.CALENDAR)
    assert accounts.connected(GoogleService.CALENDAR) is False
    assert 'google-account:calendar' not in vault.items


def test_the_message_about_testing_mode_says_what_to_do(store, vault):
    transport, _calls = token_transport([{'status': 400,
                                          'error': 'invalid_grant'}])
    accounts = connected(store, vault, transport=transport, expires_in=60)
    with pytest.raises(GoogleGrantEnded) as error:
        accounts.require(GoogleService.CALENDAR)
    message = str(error.value)
    assert 'seven days' in message
    assert 'publish' in message.lower()


def test_a_rejected_token_is_refreshed_once_and_the_call_is_made_again(store, vault):
    """A token that died mid-day does not end the call."""
    token_transport_, token_calls = token_transport([{'access_token': 'at-2',
                                                       'expires_in': 3600}])
    api, api_calls = api_transport([401, 200], [{'items': []}, {'items': []}])
    accounts = connected(store, vault, transport=token_transport_, expires_in=3600)
    services = GoogleServices(accounts, transport=api)
    assert services.calendar_events() == []
    assert len(api_calls) == 2, 'the call was not made a second time'
    assert api_calls[1].headers['Authorization'] == 'Bearer at-2'


def test_a_grant_that_cannot_be_refreshed_says_to_connect_again(store, vault):
    token_transport_, _calls = token_transport([{'status': 400,
                                                 'error': 'invalid_grant'}])
    api, _api_calls = api_transport([401], [{'items': []}])
    accounts = connected(store, vault, transport=token_transport_, expires_in=3600)
    services = GoogleServices(accounts, transport=api)
    with pytest.raises(GoogleServiceError) as error:
        services.calendar_events()
    assert 'connect it again' in str(error.value).lower()
    assert accounts.connected(GoogleService.CALENDAR) is False


# -- Maps: the key is the permission ------------------------------------------

def test_a_route_needs_no_oauth_grant(store, vault):
    """The key is restricted at Google; no grant is asked for."""
    api, calls = api_transport([200], [{'routes': [{'legs': [{'duration': {'value': 600},
                                                             'distance': {'value': 3000}}],
                                                     'summary': 'via the main road'}]}])
    services = GoogleServices(None, transport=api)
    result = services.travel_time(origin='9.9,78.1', destination='Anna Salai',
                                   api_key='AIza-key')
    assert result['seconds'] == 600
    assert 'key=AIza-key' in str(calls[0].url)


def test_a_wrong_maps_key_says_so(store, vault):
    api, _calls = api_transport([401], [{'error': 'REQUEST_DENIED'}])
    services = GoogleServices(None, transport=api)
    with pytest.raises(GoogleServiceError) as error:
        services.travel_time(origin='9.9,78.1', destination='Anna Salai',
                             api_key='AIza-wrong')
    assert 'Maps key' in str(error.value)


def test_every_billable_call_is_counted(store, vault):
    api, _calls = api_transport([200], [{'routes': []}])
    services = GoogleServices(None, transport=api)
    maps = MapsController(services, None, store, vault=vault, now=lambda: 1000.0)
    maps.set_key('AIza-key')
    with pytest.raises(GoogleServiceError):
        maps.travel_time(origin='9.9,78.1', destination='Anna Salai')
    assert maps.used_today() == 1
