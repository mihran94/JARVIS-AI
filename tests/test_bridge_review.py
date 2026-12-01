"""The exact paired-phone task review.

These checks cover the rules that keep a phone answer honest: it is bound
to an owner, to a task version and to an expiry, and it can be used only
once.
"""
import pytest

from remote.review import DECISIONS, ReviewError, ReviewStore, digest_of


def _store(clock):
    return ReviewStore(now=clock)


def _open(store, peer='phone-1', version='v1', ttl=90000):
    return store.open(task_id='task-7', owner_peer_id=peer, kind='browser_prompt',
                      destination='https://example.com', prompt='Summarise the notes',
                      version=version, ttl_ms=ttl)


def test_a_review_carries_the_exact_task_and_its_expiry():
    store = _store(lambda: 1000.0)
    request = _open(store)
    preview = request.preview()
    assert preview['task_id'] == 'task-7'
    assert preview['prompt'] == 'Summarise the notes'
    assert preview['destination'] == 'https://example.com'
    assert preview['version'] == 'v1'
    assert preview['expires_epoch_ms'] > preview['created_epoch_ms']
    assert preview['digest'] == digest_of('https://example.com', 'Summarise the notes')


def test_only_the_owner_may_read_the_review():
    store = _store(lambda: 1000.0)
    request = _open(store, peer='phone-1')
    assert store.get(request.id, 'phone-1').id == request.id
    with pytest.raises(ReviewError, match='another device'):
        store.get(request.id, 'phone-2')


def test_only_the_owner_may_answer_the_review():
    store = _store(lambda: 1000.0)
    request = _open(store, peer='phone-1')
    with pytest.raises(ReviewError, match='another device'):
        store.decide(request.id, 'phone-2', 'approve', 'v1')


def test_the_three_decisions_are_supported():
    store = _store(lambda: 1000.0)
    request = _open(store)
    record = store.decide(request.id, 'phone-1', 'approve', 'v1')
    assert record.decision == 'approve'
    assert DECISIONS == ('approve', 'decline', 'defer')


def test_an_unknown_decision_is_refused():
    store = _store(lambda: 1000.0)
    request = _open(store)
    with pytest.raises(ReviewError, match='approve, decline or defer'):
        store.decide(request.id, 'phone-1', 'maybe', 'v1')


def test_a_review_cannot_be_answered_twice():
    store = _store(lambda: 1000.0)
    request = _open(store)
    store.decide(request.id, 'phone-1', 'approve', 'v1')
    with pytest.raises(ReviewError, match='already been answered'):
        store.decide(request.id, 'phone-1', 'approve', 'v1')


def test_an_expired_review_cannot_be_answered():
    moment = {'now': 1000.0}
    store = _store(lambda: moment['now'])
    request = _open(store, ttl=1000)
    moment['now'] = 1000.0 + 5
    with pytest.raises(ReviewError, match='expired'):
        store.decide(request.id, 'phone-1', 'approve', 'v1')


def test_a_stale_phone_view_cannot_approve_a_changed_task():
    store = _store(lambda: 1000.0)
    request = _open(store, version='v1')
    with pytest.raises(ReviewError, match='has changed'):
        store.decide(request.id, 'phone-1', 'approve', 'v0')


def test_an_approval_is_used_only_once():
    store = _store(lambda: 1000.0)
    request = _open(store)
    store.decide(request.id, 'phone-1', 'approve', 'v1')
    used = store.consume(request.id)
    assert used.executed is True
    with pytest.raises(ReviewError, match='already used'):
        store.consume(request.id)


def test_a_decline_carries_no_authority():
    store = _store(lambda: 1000.0)
    request = _open(store)
    store.decide(request.id, 'phone-1', 'decline', 'v1')
    with pytest.raises(ReviewError, match='not approved'):
        store.consume(request.id)


def test_a_defer_carries_no_authority():
    store = _store(lambda: 1000.0)
    request = _open(store)
    store.decide(request.id, 'phone-1', 'defer', 'v1')
    with pytest.raises(ReviewError, match='not approved'):
        store.consume(request.id)


def test_a_defer_does_not_extend_the_expiry():
    moment = {'now': 1000.0}
    store = _store(lambda: moment['now'])
    request = _open(store, ttl=2000)
    expires = request.expires_epoch_ms
    moment['now'] = 1000.5
    store.decide(request.id, 'phone-1', 'defer', 'v1')
    assert store.get(request.id, 'phone-1').expires_epoch_ms == expires


def test_a_revoked_device_loses_the_reviews_it_was_holding():
    store = _store(lambda: 1000.0)
    request = _open(store, peer='phone-1')
    assert store.count() == 1
    assert store.revoke_peer('phone-1') == 1
    assert store.count() == 0
    with pytest.raises(ReviewError, match='no longer available'):
        store.get(request.id, 'phone-1')


def test_a_revoked_device_loses_an_answer_it_had_not_used():
    store = _store(lambda: 1000.0)
    request = _open(store, peer='phone-1')
    store.decide(request.id, 'phone-1', 'approve', 'v1')
    store.revoke_peer('phone-1')
    with pytest.raises(ReviewError, match='no answer'):
        store.consume(request.id)


def test_a_revoked_device_does_not_disturb_another_device():
    store = _store(lambda: 1000.0)
    mine = _open(store, peer='phone-1')
    theirs = _open(store, peer='phone-2')
    store.revoke_peer('phone-1')
    assert store.get(theirs.id, 'phone-2').id == theirs.id
    with pytest.raises(ReviewError, match='no longer available'):
        store.get(mine.id, 'phone-1')


def test_pending_reviews_are_only_the_ones_that_can_still_be_answered():
    store = _store(lambda: 1000.0)
    first = _open(store, peer='phone-1')
    _open(store, peer='phone-2')
    pending = store.pending('phone-1')
    assert [request.id for request in pending] == [first.id]


def test_an_expired_review_is_not_offered_any_more():
    moment = {'now': 1000.0}
    store = _store(lambda: moment['now'])
    _open(store, ttl=1000)
    moment['now'] = 1000.0 + 5
    assert store.pending('phone-1') == ()


def test_a_review_needs_an_owner_and_a_prompt():
    store = _store(lambda: 1000.0)
    with pytest.raises(ReviewError, match='task id'):
        store.open(task_id='', owner_peer_id='phone-1', kind='x', destination='',
                   prompt='do it')
    with pytest.raises(ReviewError, match='owner peer'):
        store.open(task_id='t', owner_peer_id='', kind='x', destination='', prompt='do it')
    with pytest.raises(ReviewError, match='prompt text'):
        store.open(task_id='t', owner_peer_id='phone-1', kind='x', destination='',
                   prompt='  ')


def test_every_answer_is_receipted():
    store = _store(lambda: 1000.0)
    request = _open(store)
    store.decide(request.id, 'phone-1', 'decline', 'v1')
    receipts = store.receipts()
    assert len(receipts) == 1
    assert receipts[0].task_id == 'task-7'
    assert receipts[0].peer_id == 'phone-1'
    assert receipts[0].version == 'v1'
