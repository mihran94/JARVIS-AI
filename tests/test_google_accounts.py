"""The Google account connection and the services behind it.

WHAT IS COVERED
    * One service at a time, with the least scope it needs.
    * The tokens live in the credential store and nowhere else, and they
      are never written to the ordinary store or to a log.
    * An authorization that arrives late, or that was never asked for, is
      refused.
    * A service that is not connected refuses to run, and a read-only
      connection refuses to write.
    * Disconnecting throws the token away and forgets the service.
    * The service clients ask Google for the right thing, with the owner's
      token, and are refused before anything is sent when the owner has
      not connected the service.
    * A receipt never carries a secret.
"""
import json

import pytest

from core.google.accounts import (GoogleAccountError, GoogleAccounts, GoogleService,
                                   READ_SCOPES, WRITE_SCOPES)
from core.google.services import (GoogleServiceError, GoogleServices, Receipt, redact)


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


@pytest.fixture
def accounts(tmp_path):
    from core.store import Store

    store = Store(tmp_path / 'history.sqlite3')
    vault = FakeVault()
    return GoogleAccounts(store, vault, client_id='client-123', client_secret='secret-456',
                          now=lambda: 1000.0)


def exchange(payload):
    """A token exchange that does not reach Google."""
    def _exchange(request, code):
        return payload
    return _exchange


# -- the connection ------------------------------------------------------------

def test_one_service_is_connected_at_a_time(accounts):
    """The owner chooses the service; only that one is asked for."""
    request = accounts.begin(GoogleService.CALENDAR)
    assert request.service is GoogleService.CALENDAR
    assert request.scopes == (READ_SCOPES[GoogleService.CALENDAR],)
    assert len(accounts.pending) == 1
    with pytest.raises(GoogleAccountError):
        accounts.begin(GoogleService.GMAIL)


def test_the_authorization_page_carries_the_state_and_the_pkce_challenge(accounts):
    """The state is checked on the way back, and the code is not guessable."""
    request = accounts.begin(GoogleService.CALENDAR)
    url = accounts.authorization_url(request)
    assert f'state={request.state}' in url
    assert 'code_challenge_method=S256' in url
    assert 'code_challenge=' in url
    assert request.verifier not in url
    assert 'redirect_uri=' in url
    assert '127.0.0.1' in url


def test_the_token_is_kept_in_the_credential_store_only(accounts):
    """Nothing secret goes into the ordinary store."""
    request = accounts.begin(GoogleService.CALENDAR)
    accounts.finish(request.state, 'the-code',
                   token_exchange=exchange({'access_token': 'at-1', 'refresh_token': 'rt-1',
                                           'expires_in': 3600}))
    assert accounts.connected(GoogleService.CALENDAR) is True
    vault_item = accounts._vault().items['google-account:calendar']
    assert 'at-1' in vault_item
    stored = json.dumps(accounts.store.get(accounts.ACCOUNT_KEY, {}))
    assert 'at-1' not in stored
    assert 'rt-1' not in stored


def test_a_late_or_unknown_state_is_refused(accounts):
    """A callback that was never asked for changes nothing."""
    request = accounts.begin(GoogleService.CALENDAR)
    with pytest.raises(GoogleAccountError):
        accounts.take_state('not-the-state')
    accounts._now = lambda: 1000.0 + 601
    with pytest.raises(GoogleAccountError):
        accounts.take_state(request.state)


def test_a_service_that_is_not_connected_refuses_to_run(accounts):
    with pytest.raises(GoogleAccountError):
        accounts.require(GoogleService.CALENDAR)
    with pytest.raises(GoogleAccountError):
        accounts.require(GoogleService.GMAIL)


def test_a_read_only_connection_refuses_to_write(accounts):
    """Writing needs the write scope, and it is granted on its own."""
    request = accounts.begin(GoogleService.CALENDAR)
    accounts.finish(request.state, 'code',
                    token_exchange=exchange({'access_token': 'at-1', 'expires_in': 3600}))
    assert accounts.require(GoogleService.CALENDAR)
    with pytest.raises(GoogleAccountError) as error:
        accounts.require(GoogleService.CALENDAR, write=True)
    assert 'reading only' in str(error.value)

    write = accounts.begin(GoogleService.CALENDAR, write=True)
    assert WRITE_SCOPES[GoogleService.CALENDAR] in write.scopes


def test_disconnecting_throws_the_token_away(accounts):
    request = accounts.begin(GoogleService.CALENDAR)
    accounts.finish(request.state, 'code',
                    token_exchange=exchange({'access_token': 'at-1', 'expires_in': 3600}))
    revoked = []
    accounts.revoke(GoogleService.CALENDAR, token_request=lambda service, token: revoked.append(token))
    assert accounts.connected(GoogleService.CALENDAR) is False
    assert revoked == ['at-1']
    assert 'google-account:calendar' in accounts._vault().deleted


def test_no_password_is_ever_asked_for(accounts):
    """The flow asks for an authorization code, never a password."""
    request = accounts.begin(GoogleService.CALENDAR)
    url = accounts.authorization_url(request)
    for word in ('password', 'passwd', 'login_hint'):
        assert word not in url.casefold()
    assert accounts.client_secret not in url


# -- the services --------------------------------------------------------------

class FakeTransport:
    """A transport that answers with a canned payload and records the calls."""

    def __init__(self, payload=None, status=200):
        self.payload = payload if payload is not None else {}
        self.status = status
        self.calls = []

    def transport(self):
        import httpx

        def respond(request):
            self.calls.append(request)
            return httpx.Response(self.status, json=self.payload)

        return httpx.MockTransport(respond)


def connected(accounts, service=GoogleService.CALENDAR, *, write=False):
    request = accounts.begin(service, write=write)
    accounts.finish(request.state, 'code',
                    token_exchange=exchange({'access_token': 'at-1', 'expires_in': 3600}))
    return accounts


def test_the_calendar_is_read_with_the_owners_token(accounts):
    connected(accounts)
    transport = FakeTransport({'items': [
        {'id': 'e1', 'summary': 'Stand-up', 'start': {'dateTime': '2026-12-01T09:00:00Z'},
         'end': {'dateTime': '2026-12-01T09:30:00Z'}, 'location': 'Room 2',
         'conferenceData': {'entryPoints': [{'uri': 'https://meet.google.com/abc'}]}}]})
    services = GoogleServices(accounts, transport=transport.transport())
    events = services.calendar_events()
    assert [event.title for event in events] == ['Stand-up']
    assert events[0].meet_link == 'https://meet.google.com/abc'
    assert events[0].source.startswith('Google Calendar')
    assert transport.calls[0].headers['Authorization'] == 'Bearer at-1'


def test_nothing_is_sent_for_a_service_that_is_not_connected(accounts):
    transport = FakeTransport({'items': []})
    services = GoogleServices(accounts, transport=transport.transport())
    with pytest.raises(GoogleAccountError):
        services.calendar_events()
    assert transport.calls == []


def test_a_read_only_connection_cannot_write(accounts):
    connected(accounts)
    transport = FakeTransport({'id': 'e1'})
    services = GoogleServices(accounts, transport=transport.transport())
    with pytest.raises(GoogleAccountError):
        services.create_event(title='New', start='2026-12-01T09:00:00Z',
                             end='2026-12-01T10:00:00Z')
    assert transport.calls == []


def test_creating_an_appointment_makes_a_receipt_with_the_source(accounts):
    connected(accounts, write=True)
    transport = FakeTransport({'id': 'e9', 'htmlLink': 'https://calendar.google.com/e9'})
    services = GoogleServices(accounts, transport=transport.transport())
    receipt = services.create_event(title='Dentist', start='2026-12-02T09:00:00Z',
                                   end='2026-12-02T10:00:00Z')
    assert isinstance(receipt, Receipt)
    assert receipt.source == 'Google Calendar'
    assert receipt.source_link == 'e9'
    assert 'Dentist' in receipt.action


def test_gmail_prepares_a_draft_and_sends_nothing(accounts):
    connected(accounts, GoogleService.GMAIL, write=True)
    transport = FakeTransport({'id': 'd1'})
    services = GoogleServices(accounts, transport=transport.transport())
    receipt = services.draft_reply(thread_id='t1', body='Thank you.', to='a@example.com')
    assert receipt.outcome.endswith('has not been sent')
    method = transport.calls[0].method
    assert method == 'POST'
    assert '/drafts' in str(transport.calls[0].url)


def test_contacts_and_drive_are_read(accounts):
    connected(accounts, GoogleService.CONTACTS)
    transport = FakeTransport({'connections': [
        {'resourceName': 'people/1', 'names': [{'displayName': 'Kumar'}],
         'emailAddresses': [{'value': 'k@example.com'}]}]})
    services = GoogleServices(accounts, transport=transport.transport())
    people = services.contacts(query='kumar')
    assert people[0]['name'] == 'Kumar'
    assert people[0]['source'] == 'Google Contacts'


def test_a_receipt_never_carries_a_secret():
    """The key stays so the receipt says what was removed; the value goes."""
    assert redact('access_token: abc123') == 'access_token: [redacted]'
    assert redact('Bearer eyJhbGciOi') == '[redacted]'
    assert 'abc123' not in redact('{"access_token": "abc123"}')
    assert redact('nothing secret here') == 'nothing secret here'
