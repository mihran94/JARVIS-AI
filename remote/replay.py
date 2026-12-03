"""Replay protection for signed bridge requests.

The signature alone proves that a request was produced by a paired device. It
does not prove that the request is new. The nonce registry and the timestamp
window together make every accepted request single use.
"""
import hashlib
import sqlite3
import threading
import time

from remote.protocol import NONCE_TTL_SECONDS, ProtocolError


class ReplayGuard:
    """Remembers recently used nonces so a captured request cannot be reused.

    Production passes the application Store: accepted nonces survive restarts.
    Only digests and expiry times are persisted, never request bodies or secrets.
    The in-memory mode is for standalone protocol clients and tests.
    """

    def __init__(self, ttl_seconds: int = NONCE_TTL_SECONDS, *, now=None,
                 store=None, max_entries=100000):
        if not isinstance(ttl_seconds, int) or ttl_seconds <= 0:
            raise ValueError('Nonce TTL must be a positive number of seconds')
        self._ttl = ttl_seconds
        if not isinstance(max_entries, int) or max_entries <= 0:
            raise ValueError('Nonce capacity must be positive')
        self._store = store
        self._capacity = max_entries
        self._now = now or (time.time if store is not None else time.monotonic)
        if store is not None:
            with store.connect() as db:
                db.execute('CREATE TABLE IF NOT EXISTS bridge_nonces ('
                           'digest TEXT PRIMARY KEY, expires REAL NOT NULL)')
                db.execute('CREATE TABLE IF NOT EXISTS bridge_replay_clock ('
                           'id INTEGER PRIMARY KEY CHECK(id=1), observed REAL NOT NULL)')
                db.execute('CREATE INDEX IF NOT EXISTS bridge_nonce_expiry ON bridge_nonces(expires)')
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def check(self, nonce: str) -> None:
        """Record the nonce, or raise `ProtocolError` if it was already used."""
        if not isinstance(nonce, str) or not nonce:
            raise ProtocolError('Missing bridge nonce.')
        if len(nonce) > 1024:
            raise ProtocolError('Invalid bridge nonce.')
        moment = self._now()
        if self._store is not None:
            self._claim_durable(nonce, moment)
            return
        with self._lock:
            expired = [seen for seen, at in self._seen.items() if at <= moment - self._ttl]
            for seen in expired:
                del self._seen[seen]
            if nonce in self._seen:
                raise ProtocolError('Bridge nonce has already been used.')
            if len(self._seen) >= self._capacity:
                raise ProtocolError('Bridge nonce registry is full.')
            self._seen[nonce] = moment

    def _claim_durable(self, nonce, moment):
        digest = hashlib.sha256(nonce.encode('utf-8')).hexdigest()
        try:
            with self._store.connect() as db:
                # Separate processes/servers must never both admit the same nonce.
                db.execute('BEGIN IMMEDIATE')
                previous = db.execute('SELECT observed FROM bridge_replay_clock WHERE id=1').fetchone()
                if previous and moment < previous[0] - 1:
                    raise ProtocolError('Bridge clock moved backwards; requests are refused.')
                db.execute('INSERT INTO bridge_replay_clock VALUES (1,?) ON CONFLICT(id) DO UPDATE '
                           'SET observed=MAX(observed,excluded.observed)', (moment,))
                db.execute('DELETE FROM bridge_nonces WHERE expires<=?', (moment,))
                if db.execute('SELECT 1 FROM bridge_nonces WHERE digest=?', (digest,)).fetchone():
                    raise ProtocolError('Bridge nonce has already been used.')
                if db.execute('SELECT COUNT(*) FROM bridge_nonces').fetchone()[0] >= self._capacity:
                    raise ProtocolError('Bridge nonce registry is full.')
                db.execute('INSERT INTO bridge_nonces VALUES (?,?)', (digest, moment + self._ttl))
        except sqlite3.Error:
            # Never execute an action when replay storage cannot be committed.
            raise ProtocolError('Bridge replay storage is unavailable.') from None

    def clear(self) -> None:
        """Clear volatile state only; reconnect/revocation must not erase the ledger."""
        with self._lock:
            self._seen.clear()
