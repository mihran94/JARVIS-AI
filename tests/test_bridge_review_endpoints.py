"""The review endpoints of the desktop bridge, exercised without a socket.

The requests are signed exactly the way the Android client signs them, so
the pairing, the replay guard and the review rules are all in the path.
"""
import json

import pytest

from remote.pairing import PairingStore
from remote.protocol import KEY_ID, sign
from remote.review import ReviewStore
from remote.server import BridgeRequest, BridgeServer

SECRET = 'shared-secret-for-tests-0123456789abcdef'


def make_server(**kwargs):
    pairing = PairingStore()
    pairing.pair(key_id=KEY_ID, label='phone', secret=SECRET, peer_id='phone-1')
    return BridgeServer(pairing, peer_id='windows-test', agent_version='0.4.0', **kwargs)


def signed_request(server, method, path, body='', nonce='nonce-1', secret=SECRET,
                   key_id=KEY_ID):
    moment = str(int(server._now() * 1000))
    signature = sign(method, path, moment, body, secret, nonce)
    return BridgeRequest(
        method=method,
        path=path,
        headers={
            'X-Jarvis-Key-Id': key_id,
            'X-Jarvis-Timestamp': moment,
            'X-Jarvis-Nonce': nonce,
            'X-Jarvis-Signature': signature,
        },
        body=body,
        remote_addr='127.0.0.1',
    )


def test_a_pending_review_is_listed_for_the_owner():
    server = make_server()
    server.reviews.open(task_id='task-1', owner_peer_id='phone-1', kind='browser_prompt',
                        destination='https://example.com', prompt='Summarise it')
    response = server.handle(signed_request(server, 'GET', '/api/reviews'))
    assert response.status == 200
    reviews = response.payload['reviews']
    assert len(reviews) == 1
    assert reviews[0]['prompt'] == 'Summarise it'
    assert reviews[0]['version'] == 'v1'
    assert reviews[0]['expires_epoch_ms'] > 0


def test_the_task_scoped_preview_names_the_exact_action():
    server = make_server()
    request = server.reviews.open(task_id='task-2', owner_peer_id='phone-1',
                                  kind='browser_prompt', destination='https://example.com',
                                  prompt='Summarise it', version='v3',
                                  attachments=['notes.txt'], output_path='C:/out/summary.md')
    response = server.handle(signed_request(server, 'GET', f'/api/reviews/{request.id}'))
    assert response.status == 200
    assert response.payload['destination'] == 'https://example.com'
    assert response.payload['attachments'] == ['notes.txt']
    assert response.payload['output_path'] == 'C:/out/summary.md'
    assert response.payload['version'] == 'v3'


def test_an_unknown_review_is_not_found():
    server = make_server()
    response = server.handle(signed_request(server, 'GET', '/api/reviews/does-not-exist'))
    assert response.status == 404


def test_the_owner_can_approve_a_review():
    server = make_server()
    request = server.reviews.open(task_id='task-3', owner_peer_id='phone-1',
                                  kind='browser_prompt', destination='https://example.com',
                                  prompt='Summarise it', version='v1')
    body = json.dumps({'decision': 'approve', 'version': 'v1'})
    response = server.handle(signed_request(
        server, 'POST', f'/api/reviews/{request.id}/decision', body))
    assert response.status == 200
    assert response.payload['decision'] == 'approve'
    assert response.payload['task_id'] == 'task-3'
    assert response.payload['executed'] is False


def test_a_second_answer_is_refused():
    server = make_server()
    request = server.reviews.open(task_id='task-4', owner_peer_id='phone-1',
                                  kind='browser_prompt', destination='https://example.com',
                                  prompt='Summarise it', version='v1')
    body = json.dumps({'decision': 'approve', 'version': 'v1'})
    server.handle(signed_request(server, 'POST', f'/api/reviews/{request.id}/decision', body))
    second = server.handle(signed_request(
        server, 'POST', f'/api/reviews/{request.id}/decision', body, nonce='nonce-2'))
    assert second.status == 409


def test_a_stale_version_is_refused():
    server = make_server()
    request = server.reviews.open(task_id='task-5', owner_peer_id='phone-1',
                                  kind='browser_prompt', destination='https://example.com',
                                  prompt='Summarise it', version='v2')
    body = json.dumps({'decision': 'approve', 'version': 'v1'})
    response = server.handle(signed_request(
        server, 'POST', f'/api/reviews/{request.id}/decision', body))
    assert response.status == 409


def test_an_unsigned_decision_is_refused():
    server = make_server()
    request = server.reviews.open(task_id='task-6', owner_peer_id='phone-1',
                                  kind='browser_prompt', destination='https://example.com',
                                  prompt='Summarise it', version='v1')
    body = json.dumps({'decision': 'approve', 'version': 'v1'})
    response = server.handle(BridgeRequest(
        'POST', f'/api/reviews/{request.id}/decision', {}, body, '127.0.0.1'))
    assert response.status == 403


def test_a_malformed_decision_is_refused():
    server = make_server()
    request = server.reviews.open(task_id='task-7', owner_peer_id='phone-1',
                                  kind='browser_prompt', destination='https://example.com',
                                  prompt='Summarise it', version='v1')
    response = server.handle(signed_request(
        server, 'POST', f'/api/reviews/{request.id}/decision', 'not json'))
    assert response.status == 400


def test_a_review_of_another_device_is_not_listed():
    server = make_server()
    server.reviews.open(task_id='task-8', owner_peer_id='another-phone',
                        kind='browser_prompt', destination='https://example.com',
                        prompt='Summarise it')
    response = server.handle(signed_request(server, 'GET', '/api/reviews'))
    assert response.status == 200
    assert response.payload['reviews'] == []
