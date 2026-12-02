"""How many Google calls the app is allowed to make today.

WHY IT IS HERE
    Google Maps is billed per call. The owner approves a limit, the app
    keeps to it, and the app says so when the limit has been reached
    instead of quietly spending more.

WHAT IS COUNTED
    One call is one request to a Google API. The count is kept per day,
    in the ordinary store, and it starts again on the next day.

WHAT THE LIMIT DOES NOT DO
    * It does not raise the owner's Google limits. It only keeps the app
      inside the limit the owner approved.
    * It does not spend anything by itself. A refused call costs nothing
      because it is never made.
"""
from __future__ import annotations

from datetime import datetime, timezone

#: The default number of billable calls the app may make in one day.
DEFAULT_DAILY_CAP = 100

#: Where the owner's own limit is kept.
CAP_KEY = 'google:daily_call_cap'

#: The prefix of the per-day counters.
COUNT_KEY = 'google:calls:'


class DailyLimit:
    """The daily call budget, kept in the ordinary store."""

    def __init__(self, store, *, cap: int = None, now=None):
        self.store = store
        self._cap = cap
        self._now = now

    def _moment(self) -> float:
        if self._now is not None:
            return self._now() if callable(self._now) else float(self._now)
        import time

        return time.time()

    def today(self) -> str:
        """The day the counter belongs to."""
        return datetime.fromtimestamp(self._moment(), tz=timezone.utc).strftime('%Y-%m-%d')

    def cap(self) -> int:
        """The number of calls the owner allows in a day."""
        if self._cap is not None:
            return int(self._cap)
        if self.store is None:
            return DEFAULT_DAILY_CAP
        value = self.store.get(CAP_KEY, DEFAULT_DAILY_CAP)
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return DEFAULT_DAILY_CAP

    def set_cap(self, value: int) -> int:
        """Set the daily limit, and say what it is now."""
        limit = max(0, int(value))
        if self.store is not None:
            self.store.set(CAP_KEY, limit)
        self._cap = limit
        return limit

    def _key(self) -> str:
        return f'{COUNT_KEY}{self.today()}'

    def used(self) -> int:
        """How many calls have been made today."""
        if self.store is None:
            return 0
        value = self.store.get(self._key(), 0)
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return 0

    def remaining(self) -> int:
        """How many calls are left today."""
        return max(0, self.cap() - self.used())

    def allowed(self, count: int = 1) -> bool:
        """Whether another call may be made."""
        return self.used() + max(0, int(count)) <= self.cap()

    def reserve(self, count: int = 1) -> bool:
        """Atomically reserve calls before sending, sharing the stored daily cap."""
        import json

        if self.store is None:
            return False
        count = max(0, int(count))
        key = self._key()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT value FROM config WHERE key=?', (CAP_KEY,)).fetchone()
            try:
                cap = max(0, int(json.loads(row[0]))) if row else self.cap()
            except (TypeError, ValueError):
                cap = DEFAULT_DAILY_CAP
            row = db.execute('SELECT value FROM config WHERE key=?', (key,)).fetchone()
            try:
                used = max(0, int(json.loads(row[0]))) if row else 0
            except (TypeError, ValueError):
                used = 0
            if used + count > cap:
                return False
            db.execute('INSERT OR REPLACE INTO config VALUES (?,?)',
                       (key, json.dumps(used + count)))
            return True

    def record(self, count: int = 1) -> int:
        """Count calls that were made, and return the new total."""
        if self.store is None:
            return self.used()
        total = self.used() + max(0, int(count))
        self.store.set(self._key(), total)
        return total

    def reset(self) -> None:
        """Forget today's count."""
        if self.store is not None:
            self.store.set(self._key(), 0)


__all__ = ['CAP_KEY', 'COUNT_KEY', 'DEFAULT_DAILY_CAP', 'DailyLimit']