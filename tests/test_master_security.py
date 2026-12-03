"""Restart, contention and failure-closed tests of the production replay ledger."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import sqlite3

import pytest
from core.store import Store
from remote.pairing import PairingStore
from remote.protocol import ProtocolError
from remote.replay import ReplayGuard
from remote.server import BridgeServer
from test_bridge_server import SECRET, signed_request


def test_signed_request_stays_spent_after_server_and_store_restart(tmp_path):
    path = tmp_path / 'history.sqlite3'
    store = Store(path)
    secrets = {}
    pairing = PairingStore(secrets, metadata_store=store)
    pairing.pair(secret=SECRET)
    server = BridgeServer(pairing, replay=ReplayGuard(store=store))
    request = signed_request(server, 'GET', '/api/status')
    assert server.handle(request).status == 200
    reopened = Store(path)
    pairing = PairingStore(secrets, metadata_store=reopened)
    guard = ReplayGuard(store=reopened)
    restarted = BridgeServer(pairing, replay=guard)
    guard.clear()  # Reconnection must not erase the durable claim.
    assert restarted.handle(request).status == 403
    assert restarted.handle(signed_request(restarted, 'GET', '/api/status', nonce='fresh')).status == 200
    pairing.revoke(request.headers['X-Jarvis-Key-Id'])
    assert restarted.handle(signed_request(restarted, 'GET', '/api/status', nonce='revoked')).status == 403
    pairing.pair(key_id='replacement-phone', secret=SECRET)
    assert restarted.handle(signed_request(restarted, 'GET', '/api/status', nonce='replacement', key_id='replacement-phone')).status == 200
    with store.connect() as db:
        rows = [tuple(row) for row in db.execute('SELECT * FROM bridge_nonces')]
    assert len(rows) == 3
    assert all(len(digest) == 64 and SECRET not in digest for digest, expiry in rows)


def test_invalid_signature_does_not_consume_nonce(tmp_path):
    pairing = PairingStore()
    pairing.pair(secret=SECRET)
    server = BridgeServer(pairing, replay=ReplayGuard(store=Store(tmp_path / 'history.sqlite3')))
    assert server.handle(signed_request(server, 'GET', '/api/status', secret='wrong')).status == 403
    assert server.handle(signed_request(server, 'GET', '/api/status')).status == 200


def test_independent_guards_admit_only_one_concurrent_claim(tmp_path):
    store = Store(tmp_path / 'history.sqlite3')
    guards = [ReplayGuard(store=store) for _ in range(8)]
    def claim(guard):
        try:
            guard.check('same-signed-request')
            return True
        except ProtocolError:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(claim, guards)) == 1


def test_capacity_preserves_live_claims_and_expiry_releases_space(tmp_path):
    clock = [1000]
    store = Store(tmp_path / 'history.sqlite3')
    guard = ReplayGuard(10, store=store, max_entries=1, now=lambda: clock[0])
    guard.check('a')
    with pytest.raises(ProtocolError):
        guard.check('b')
    with pytest.raises(ProtocolError):
        guard.check('a')
    clock[0] += 11
    guard.check('b')
    with pytest.raises(ProtocolError):
        guard.check('b')


def test_database_failure_cannot_fall_back_to_volatile_acceptance(tmp_path):
    store = Store(tmp_path / 'history.sqlite3')
    guard = ReplayGuard(store=store)
    @contextmanager
    def unavailable():
        raise sqlite3.OperationalError('synthetic unavailable database')
        yield
    store.connect = unavailable
    with pytest.raises(ProtocolError, match='unavailable'):
        guard.check('a')


def test_clock_rollback_after_expiry_cannot_resurrect_a_captured_request(tmp_path):
    store = Store(tmp_path / 'history.sqlite3')
    clock = [1000]
    guard = ReplayGuard(10, store=store, now=lambda: clock[0])
    guard.check('captured')
    clock[0] = 1020
    guard.check('fresh')  # Prunes the expired claim.
    clock[0] = 1001
    restarted = ReplayGuard(10, store=store, now=lambda: clock[0])
    with pytest.raises(ProtocolError, match='backwards'):
        restarted.check('captured')


def test_wildcard_listeners_are_never_reported_as_loopback_only(monkeypatch):
    from types import SimpleNamespace
    from cybersecurity.diagnostics import check_listeners
    import psutil
    monkeypatch.setattr(psutil,'net_connections',lambda **_: [
        SimpleNamespace(status=psutil.CONN_LISTEN,pid=123,laddr=(address,8000))
        for address in ('0.0.0.0','::','127.0.0.2','::1')])
    monkeypatch.setattr(psutil,'Process',lambda _:SimpleNamespace(name=lambda:'fixture'))
    finding=check_listeners()[0]
    assert '2 are bound beyond loopback' in finding.detail
    assert finding.severity=='low'
