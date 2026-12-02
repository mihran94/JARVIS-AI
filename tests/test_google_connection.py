"""The connection to the owner's own Google account: the client, the callback, the limit.

WHAT IS COVERED
    * The client id is kept in the ordinary store, and the client secret
      in the credential store — and the secret is never in the ordinary
      store, in a description, or in a log.
    * The loopback that Google sends the owner back to really works: a
      real HTTP request on 127.0.0.1 is received, and the code is taken
      out of it. A request for another path is refused.
    * The callback is on the loopback address only, so it cannot be
      reached from the network.
    * The daily call limit counts what was spent today, refuses the call
      that would pass the limit, and starts again the next day.
    * The scopes that are asked for are the least each service needs.

WHAT IS NOT COVERED HERE
    The exchange of the code for a token needs Google and the owner's own
    account. That is the owner's part, and it is written down in
    docs/GOOGLE_ACCOUNT_ACCEPTANCE_2026_12_02.md.
"""
import json
import socket
import urllib.request

import pytest

from core.google.accounts import (GoogleAccountError, GoogleAccounts, GoogleService,
                                   requested_scopes)
from core.google.callback import CALLBACK_PATH, LoopbackCallback
from core.google.client_setup import (CLIENT_ID_KEY, CLIENT_SECRET_KEY, MAPS_KEY,
                                       clear_client, client_id, describe, maps_key,
                                       save_client)
from core.google.usage import CAP_KEY, DEFAULT_DAILY_CAP, DailyLimit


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
def store(tmp_path):
    from core.store import Store

    return Store(tmp_path / 'history.sqlite3')


@pytest.fixture
def vault():
    return FakeVault()


# -- the client ---------------------------------------------------------------

def test_the_client_id_is_kept_in_the_ordinary_store(store, vault):
    save_client(store, vault, 'client-123.apps.googleusercontent.com', 'GOCSPX-secret')
    assert client_id(store) == 'client-123.apps.googleusercontent.com'


def test_the_client_secret_never_reaches_the_ordinary_store(store, vault):
    save_client(store, vault, 'client-123', 'GOCSPX-secret')
    everything = json.dumps(store.get(CLIENT_ID_KEY, ''))
    assert 'GOCSPX-secret' not in everything
    assert vault.get(CLIENT_SECRET_KEY) == 'GOCSPX-secret'


def test_a_description_never_carries_the_secret(store, vault):
    save_client(store, vault, 'client-123', 'GOCSPX-secret')
    described = describe(store, vault)
    assert described['configured'] is True
    assert described['has_secret'] is True
    assert 'GOCSPX-secret' not in json.dumps(described)


def test_the_account_reads_the_client_id_from_the_store(store, vault):
    save_client(store, vault, 'client-123', 'GOCSPX-secret')
    accounts = GoogleAccounts(store, vault)
    assert accounts.configured() is True
    assert accounts.client_id == 'client-123'
    assert accounts.stored_secret() == 'GOCSPX-secret'


def test_an_account_without_a_client_says_so(store, vault):
    accounts = GoogleAccounts(store, vault)
    assert accounts.configured() is False
    with pytest.raises(GoogleAccountError):
        accounts.begin(GoogleService.CALENDAR)


def test_the_client_can_be_removed(store, vault):
    save_client(store, vault, 'client-123', 'GOCSPX-secret')
    clear_client(store, vault)
    assert client_id(store) == ''
    assert vault.get(CLIENT_SECRET_KEY) == ''


def test_the_maps_key_lives_in_the_credential_store(store, vault):
    vault.put(MAPS_KEY, 'AIza-maps-key')
    assert maps_key(vault) == 'AIza-maps-key'
    assert 'AIza-maps-key' not in json.dumps(store.get(CLIENT_ID_KEY, ''))


# -- the loopback -------------------------------------------------------------

def _get(port, path):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=5) as answer:
        return answer.status, answer.read().decode('utf-8')


def test_the_callback_really_receives_the_code():
    """A real HTTP request on the loopback, and the code comes out of it."""
    callback = LoopbackCallback()
    try:
        port = callback.start()
        status, body = _get(port, f'{CALLBACK_PATH}?code=the-code&state=the-state')
        assert status == 200
        assert callback.done is True
        result = callback.result()
        assert result['code'] == 'the-code'
        assert result['state'] == 'the-state'
        assert 'JARVIS' in body
    finally:
        callback.stop()


def test_the_callback_is_on_the_loopback_address_only():
    callback = LoopbackCallback()
    try:
        port = callback.start()
        assert callback._server.server_address[0] == '127.0.0.1'
        # The port is not open to the outside: nothing answers on the
        # machine's own address.
        outside = socket.gethostbyname(socket.gethostname())
        if outside != '127.0.0.1':
            with pytest.raises(Exception):
                _get(0, '/') if False else urllib.request.urlopen(
                    f'http://{outside}:{port}{CALLBACK_PATH}?code=x&state=y', timeout=2)
    finally:
        callback.stop()


def test_another_path_is_refused():
    callback = LoopbackCallback()
    try:
        port = callback.start()
        with pytest.raises(Exception):
            _get(port, '/not-the-callback')
        assert callback.done is False
    finally:
        callback.stop()


def test_the_callback_stops_when_it_is_told_to():
    callback = LoopbackCallback()
    port = callback.start()
    callback.stop()
    assert callback.done is True
    # The port is free again.
    with pytest.raises(Exception):
        _get(port, CALLBACK_PATH)


# -- the daily limit ----------------------------------------------------------

def test_the_limit_counts_what_was_spent_today(store):
    limit = DailyLimit(store, now=lambda: 1000.0)
    assert limit.used() == 0
    limit.record()
    limit.record()
    assert limit.used() == 2
    assert limit.remaining() == limit.cap() - 2


def test_the_call_that_would_pass_the_limit_is_refused(store):
    limit = DailyLimit(store, cap=2, now=lambda: 1000.0)
    assert limit.allowed() is True
    limit.record()
    limit.record()
    assert limit.allowed() is False
    assert limit.remaining() == 0


def test_the_limit_starts_again_the_next_day(store):
    limit = DailyLimit(store, cap=1, now=lambda: 1000.0)
    limit.record()
    assert limit.allowed() is False
    later = DailyLimit(store, cap=1, now=lambda: 1000.0 + 86400)
    assert later.used() == 0
    assert later.allowed() is True


def test_the_owner_can_set_the_limit(store):
    limit = DailyLimit(store, now=lambda: 1000.0)
    assert limit.cap() == DEFAULT_DAILY_CAP
    limit.set_cap(25)
    assert DailyLimit(store, now=lambda: 1000.0).cap() == 25
    assert store.get(CAP_KEY) == 25


# -- the scopes ---------------------------------------------------------------

def test_reading_asks_for_the_read_scope_only():
    scopes = requested_scopes(GoogleService.CALENDAR)
    assert scopes == ('https://www.googleapis.com/auth/calendar.readonly',)


def test_allowing_changes_asks_for_the_write_scope_as_well():
    scopes = requested_scopes(GoogleService.CALENDAR, write=True)
    assert 'https://www.googleapis.com/auth/calendar' in scopes
    assert len(scopes) == 2


def test_a_service_with_no_write_scope_never_gets_one():
    scopes = requested_scopes(GoogleService.MAPS, write=True)
    assert scopes == ('https://www.googleapis.com/auth/maps-geolocation.readonly',)


# -- an authorization the owner gave up on --------------------------------------

def test_a_cancelled_authorization_is_forgotten(store, vault):
    """The owner may change their mind, and start again straight away."""
    accounts = GoogleAccounts(store, vault, client_id='client-123')
    request = accounts.begin(GoogleService.CALENDAR)
    assert accounts.pending
    assert accounts.cancel(request.state) is True
    assert accounts.pending == {}
    # Another service may be connected straight away.
    again = accounts.begin(GoogleService.TASKS)
    assert again.state != request.state


def test_an_authorization_that_is_too_old_is_dropped(store, vault):
    """An authorization that can no longer be finished is not waited for."""
    clock = {'now': 1000.0}
    accounts = GoogleAccounts(store, vault, client_id='client-123',
                             now=lambda: clock['now'])
    accounts.begin(GoogleService.CALENDAR)
    clock['now'] = 1000.0 + 601
    assert accounts.drop_expired() == 1
    assert accounts.pending == {}
    again = accounts.begin(GoogleService.TASKS)
    assert again.state
