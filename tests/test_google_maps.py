"""Google Maps: the owner's key, and the owner's own limit on what it costs.

WHAT IS COVERED
    * The key comes out of the credential store, and never out of the
      ordinary store.
    * A call is counted, and the count is the real one.
    * The call that would pass the owner's limit is refused, and nothing
      is sent to Google: a refused call costs nothing.
    * Without a key there is no estimate, and the tree says so.
"""
import pytest

from core.google.maps import MapsController
from core.google.services import GoogleServiceError


class FakeVault:
    """A credential store that keeps what it is given, in memory."""

    def __init__(self):
        self.items = {}

    def get(self, provider):
        return self.items.get(provider, '')

    def put(self, provider, secret):
        self.items[provider] = secret

    def delete(self, provider):
        self.items.pop(provider, None)


class StubServices:
    """The Google services, with one route and one place."""

    def __init__(self):
        self.calls = []

    def travel_time(self, *, origin, destination, mode='driving', api_key=''):
        self.calls.append({'origin': origin, 'destination': destination,
                           'mode': mode, 'api_key': api_key})
        return {'seconds': 1500, 'metres': 9000, 'mode': mode,
                'summary': 'via the main road'}

    def geocode(self, address, *, api_key=''):
        self.calls.append({'address': address, 'api_key': api_key})
        return {'address': address, 'latitude': 9.925, 'longitude': 78.119,
                'source': 'Google Maps'}


@pytest.fixture
def store(tmp_path):
    from core.store import Store

    return Store(tmp_path / 'history.sqlite3')


@pytest.fixture
def vault():
    return FakeVault()


@pytest.fixture
def controller(store, vault):
    services = StubServices()
    return MapsController(services, None, store, vault=vault, now=lambda: 1000.0), services


def test_without_a_key_there_is_no_estimate(controller):
    maps, services = controller
    assert maps.has_key() is False
    with pytest.raises(GoogleServiceError) as error:
        maps.travel_time(origin='9.9,78.1', destination='Anna Salai')
    assert 'key' in str(error.value)
    assert services.calls == []


def test_the_key_is_taken_from_the_credential_store(controller):
    maps, services = controller
    maps.set_key('AIza-maps-key')
    assert maps.has_key() is True
    result = maps.travel_time(origin='9.9,78.1', destination='Anna Salai')
    assert result['seconds'] == 1500
    assert services.calls[0]['api_key'] == 'AIza-maps-key'


def test_the_key_is_never_written_to_the_ordinary_store(store, vault):
    maps = MapsController(StubServices(), None, store, vault=vault)
    maps.set_key('AIza-maps-key')
    assert vault.get('google:maps-key') == 'AIza-maps-key'
    assert 'AIza-maps-key' not in str(store.get('google:maps-key', ''))


def test_a_call_is_counted(controller):
    maps, _ = controller
    maps.set_key('AIza-maps-key')
    maps.travel_time(origin='9.9,78.1', destination='Anna Salai')
    assert maps.used_today() == 1
    maps.geocode('Anna Salai')
    assert maps.used_today() == 2


def test_the_call_that_would_pass_the_limit_is_refused(controller):
    maps, services = controller
    maps.set_key('AIza-maps-key')
    maps.set_daily_cap(1)
    maps.travel_time(origin='9.9,78.1', destination='Anna Salai')
    with pytest.raises(GoogleServiceError) as error:
        maps.travel_time(origin='9.9,78.1', destination='Anna Salai')
    assert 'limit' in str(error.value)
    # Nothing was sent to Google, so nothing was paid for.
    assert len(services.calls) == 1


def test_the_key_is_never_in_a_message():
    """A key in a URL must not survive into a message the owner reads."""
    from core.google.services import redact

    message = ('Google could not be reached: https://maps.googleapis.com/maps/api/'
               'directions/json?origin=9.9,78.1&destination=Anna+Salai&key=AIzaSECRET')
    cleaned = redact(message)
    assert 'AIzaSECRET' not in cleaned
    assert 'key=[redacted]' in cleaned


def test_the_owner_can_see_and_set_the_limit(controller):
    maps, _ = controller
    assert maps.daily_cap() == 100
    maps.set_daily_cap(25)
    assert maps.daily_cap() == 25
