"""Where the owner is, and how sure of it we are.

WHAT IS COVERED
    * The four sources are kept apart: the phone, the computer, an older
      reading and the network's guess.
    * The computer's place is never presented as the owner's.
    * The network's guess is never presented as a place.
    * A reading that is too old is called old.
    * The permission is asked for and can be taken away, and the reading
      goes with it.
    * The phone answers over the bridge's own authenticated channel, and
      an answer that is not on the map is refused there.
"""
import json

import pytest

from core.location import (Location, LocationError, LocationService, LocationSource)
from remote.jobs import JobError, JobStore


@pytest.fixture
def service(tmp_path):
    from core.store import Store

    store = Store(tmp_path / 'history.sqlite3')
    return LocationService(store, now=lambda: 1000.0)


def phone_payload(**overrides):
    payload = {'latitude': 9.9250, 'longitude': 78.1198, 'accuracy': 25.0,
               'label': 'T. Nagar, Chennai', 'device': 'owner phone'}
    payload.update(overrides)
    return payload


# -- the sources --------------------------------------------------------------

def test_the_phone_answer_is_a_live_reading(service):
    location = service.from_phone(phone_payload())
    assert location.source is LocationSource.PHONE
    assert location.accuracy == 25.0
    assert location.latitude == 9.9250
    assert 'T. Nagar' in service.describe(location)


def test_the_computers_place_is_not_the_owners(service):
    """The room the computer is in is never the owner."""
    location = service.from_pc({'latitude': 51.5074, 'longitude': -0.1278,
                                'label': 'Office'})
    assert location.source is LocationSource.PC
    text = service.describe(location)
    assert 'not necessarily yours' in text


def test_the_network_guess_is_never_a_place(service):
    location = service.approximate_from_ip('Chennai, India', 13.0827, 80.2707)
    assert location.source is LocationSource.APPROXIMATE
    text = service.describe(location)
    assert 'approximate' in text
    assert 'not your exact place' in text


def test_an_old_reading_is_called_old(service):
    service.remember(service.from_phone(phone_payload(captured_at=100.0)))
    service._now = lambda: 100.0 + 600
    location = service.current()
    assert location.source is LocationSource.STALE
    assert 'old' in service.describe(location)


def test_a_fresh_reading_is_still_fresh(service):
    service.remember(service.from_phone(phone_payload(captured_at=1000.0)))
    assert service.current().source is LocationSource.PHONE


def test_the_phone_wins_over_everything_else(service):
    service.permission.allow()
    service.remember(service.from_phone(phone_payload()))
    answer = service.current(phone=service.from_phone(phone_payload(label='Chennai')),
                             pc=service.from_pc({'latitude': 1.0, 'longitude': 2.0}),
                             approximate=service.approximate_from_ip('X', 3.0, 4.0))
    assert answer.source is LocationSource.PHONE
    assert answer.label == 'Chennai'


def test_the_computer_is_used_only_when_the_phone_did_not_answer(service):
    service.permission.allow()
    service.remember(service.from_phone(phone_payload()))
    answer = service.current(pc=service.from_pc({'latitude': 1.0, 'longitude': 2.0}))
    assert answer.source is LocationSource.PC


# -- the permission ------------------------------------------------------------

def test_the_permission_is_asked_for(service):
    assert service.permission.allowed() is False
    with pytest.raises(LocationError):
        service.current(phone=service.from_phone(phone_payload()))
    service.permission.allow()
    assert service.current(phone=service.from_phone(phone_payload())).source is LocationSource.PHONE


def test_taking_the_permission_away_throws_the_reading_with_it(service):
    service.permission.allow()
    service.remember(service.from_phone(phone_payload()))
    service.permission.revoke()
    assert service.last() is None
    with pytest.raises(LocationError):
        service.current(phone=service.from_phone(phone_payload()))


def test_the_network_guess_needs_no_permission_of_its_own(service):
    """It is nobody's exact place, so it is never a permission."""
    assert service.permission.source_allowed(LocationSource.APPROXIMATE) is True


def test_a_position_that_is_not_on_the_map_is_refused(service):
    with pytest.raises(ValueError):
        service.from_phone({'latitude': 120.0, 'longitude': 0.0})
    with pytest.raises(ValueError):
        service.from_phone({'latitude': 'north', 'longitude': 0.0})


def test_the_maps_link_carries_no_key(service):
    location = service.from_phone(phone_payload())
    link = service.maps_url(location)
    assert link.startswith('https://www.google.com/maps/search/?')
    assert 'key=' not in link
    assert '9.925' in link


# -- the phone answers over the bridge -----------------------------------------

def test_the_bridge_accepts_a_location_answer_from_the_phone():
    jobs = JobStore()
    job = jobs.submit('LOCATION', 'Where is the owner right now?', '{}', False)
    answered = jobs.answer_location(job.id, phone_payload())
    assert answered.state == 'SUCCEEDED'
    payload = json.loads(answered.outputs[0])
    assert payload['latitude'] == 9.9250
    assert payload['accuracy'] == 25.0


def test_the_bridge_refuses_an_answer_that_is_not_on_the_map():
    jobs = JobStore()
    job = jobs.submit('LOCATION', 'Where?', '{}', False)
    with pytest.raises(JobError):
        jobs.answer_location(job.id, {'latitude': 200.0, 'longitude': 0.0})
    with pytest.raises(JobError):
        jobs.answer_location(job.id, {'latitude': 'north', 'longitude': 0.0})
    with pytest.raises(JobError):
        jobs.answer_location(job.id, 'not an object')


def test_only_a_location_job_may_be_answered_with_a_location():
    jobs = JobStore()
    other = jobs.submit('CUSTOM', 'Something else', '{}', False)
    with pytest.raises(JobError):
        jobs.answer_location(other.id, phone_payload())


def test_the_bridge_endpoint_is_authenticated_and_answers():
    """The phone's answer comes over the bridge's own signed channel."""
    from remote.pairing import PairingStore
    from remote.protocol import KEY_ID, sign
    from remote.server import BridgeRequest, BridgeServer

    secret = 'shared-secret-for-tests-0123456789abcdef'
    pairing = PairingStore()
    pairing.pair(key_id=KEY_ID, label='phone', secret=secret)
    server = BridgeServer(pairing, peer_id='windows-test', agent_version='0.3.0')
    server.set_location_allowed(lambda: True)

    def signed(method, path, body=''):
        moment = str(int(server._now() * 1000))
        signature = sign(method, path, moment, body, secret, f'nonce-{method}-{path}')
        return BridgeRequest(method=method, path=path, body=body,
                             headers={'X-Jarvis-Key-Id': KEY_ID,
                                      'X-Jarvis-Timestamp': moment,
                                      'X-Jarvis-Nonce': f'nonce-{method}-{path}',
                                      'X-Jarvis-Signature': signature},
                             remote_addr='127.0.0.1')

    created = server.handle(signed('POST', '/api/jobs', json.dumps(
        {'kind': 'LOCATION', 'title': 'Where is the owner right now?',
         'payload': '{}', 'require_approval': False})))
    assert created.status == 200, created.payload
    job_id = created.payload['id']
    answered = server.handle(signed('POST', f'/api/jobs/{job_id}/answer',
                                     json.dumps(phone_payload())))
    assert answered.status == 200, answered.payload
    assert answered.payload['state'] == 'SUCCEEDED'
    assert json.loads(answered.payload['outputs'][0])['latitude'] == 9.9250
