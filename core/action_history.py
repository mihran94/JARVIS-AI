"""One history for everything JARVIS did, and one way to read it.

WHAT THIS IS
    * One row per action, across every agent, with a completion time, the
      output path when there is one, and whether that path was verified.
    * A single shape for the history, so a coding mission, a video export
      and a reviewed Google write are read the same way.

WHAT THIS IS NOT
    * It never guesses a completion time. A row that never recorded one
      says its time is unknown, instead of borrowing a time from another
      action.
    * It never claims an output was verified when only its path is known.
      Verification means the file is there **and** its hash matches the one
      that was recorded.
    * It never carries a secret.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import time
from datetime import datetime, timezone
from pathlib import Path

#: The statuses that mean the outcome is not known.
UNCERTAIN = ('outcome unknown', 'interrupted', 'uncertain')

#: The statuses that mean the action finished.
FINISHED = ('completed', 'succeeded', 'verified', 'reconciled')

#: The key the personal assistant keeps its receipts under.
RECEIPTS_KEY = 'assistant:receipts'


def _stat_identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def output_identity(path):
    """Cheap local regular-file identity; never open a network/device path."""
    if not path or str(path).startswith(('\\\\', '//')):
        return None
    try:
        info = Path(path).lstat()
        if not stat.S_ISREG(info.st_mode):
            return None
        return _stat_identity(info)
    except (OSError, ValueError):
        return None


def verify_output(path, expected_sha256='', *, check=lambda: True,
                  max_bytes=128 * 1024 * 1024, timeout=2.0) -> dict:
    """Bounded, cancellable verification of a stable local regular file.

    This performs disk I/O; UI callers must use an owned background worker.
    Changed, oversized, cancelled and hashless outputs remain unverified.
    """
    result = {'path': str(path or ''), 'exists': False, 'sha256': '', 'verified': False}
    if not expected_sha256:
        result['note'] = 'No recorded hash to compare; content was not verified.'
        return result
    identity = output_identity(path)
    if identity is None:
        result['note'] = 'Output is missing or is not an allowed local regular file.'
        return result
    result['exists'] = True
    deadline = time.monotonic() + timeout
    def allowed():
        return check() and time.monotonic() < deadline
    if identity[2] > max_bytes or not allowed():
        result['note'] = 'Verification size, time or cancellation limit reached.'
        return result
    try:
        digest = hashlib.sha256()
        # Nonblocking open prevents a replaced FIFO from hanging on POSIX.
        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
        with os.fdopen(descriptor, 'rb') as handle:
            info = os.fstat(handle.fileno())
            opened = _stat_identity(info)
            # Path and descriptor timestamp representations need not agree on
            # Windows. Compare object identity across APIs, then require each
            # API's own full metadata snapshot to remain stable through the read.
            if not stat.S_ISREG(info.st_mode) or opened[:3] != identity[:3]:
                result.update(note='Output identity changed before hashing.',
                              before_identity={name: (identity[index], opened[index])
                                  for index, name in enumerate(('device','inode','size','mtime_ns','ctime_ns'))
                                  if identity[index] != opened[index]}, opened_identity=opened)
                return result
            count = 0
            while allowed():
                block = handle.read(65536)
                if not block:
                    if (_stat_identity(os.fstat(handle.fileno())) != opened
                            or output_identity(path) != identity):
                        result['note'] = 'Output changed during verification.'
                        return result
                    if not allowed():
                        result['note'] = 'Verification size, time or cancellation limit reached.'
                        return result
                    result.update(sha256=digest.hexdigest(), identity=identity)
                    result['verified'] = result['sha256'].lower() == str(expected_sha256).lower()
                    return result
                count += len(block)
                if count > max_bytes:
                    break
                digest.update(block)
        result['note'] = 'Verification size, time or cancellation limit reached.'
    except (OSError, ValueError) as error:
        result.update(note='Output could not be read safely.', error_type=type(error).__name__,
                      error_code=getattr(error, 'errno', None),
                      windows_error=getattr(error, 'winerror', None))
    return result


def _iso_at(value):
    """A stored time as an ISO string, or an empty string."""
    if value in (None, '', 0, 0.0):
        return ''
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            return ''
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).isoformat()
    except ValueError:
        return ''


def _detail(detail):
    """The stored detail as a dictionary, or an empty one."""
    try:
        data = json.loads(detail or '{}')
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _output_of(data):
    """The output path and hash a stored detail carries."""
    details = data.get('details') if isinstance(data.get('details'), dict) else {}
    path = details.get('path') or details.get('output_path') or data.get('output_path') or ''
    digest = details.get('sha256') or details.get('output_sha256') or data.get('output_sha256') or ''
    return str(path), str(digest)


class ActionHistory:
    """One row per action, across every agent."""

    def __init__(self, store):
        self.store = store

    def record(self, *, ident, agent='', action='', status='', started_at=None,
               completed_at=None, source='', source_link='', output_path='',
               output_sha256='', output_verified=False, detail=''):
        """One row, written once."""
        with self.store.connect() as db:
            db.execute('INSERT OR REPLACE INTO actions'
                       '(id,agent,action,status,started_at,completed_at,source,source_link,'
                       'output_path,output_sha256,output_verified,detail) '
                       'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                       (ident, agent, action, status, started_at or '', completed_at or '',
                        source, source_link, output_path, output_sha256,
                        1 if output_verified else 0, detail))
        return ident

    def complete(self, ident, *, completed_at=None, status='completed',
                 output_path='', output_sha256='', output_verified=False, detail=None):
        """Finish an action that is already recorded."""
        with self.store.connect() as db:
            row = db.execute('SELECT agent,action,started_at,source,source_link,detail '
                             'FROM actions WHERE id=?', (ident,)).fetchone()
            if row is None:
                raise ValueError('That action is not in the history yet.')
            db.execute('UPDATE actions SET status=?,completed_at=?,output_path=?,output_sha256=?,'
                       'output_verified=?,detail=COALESCE(?,detail) WHERE id=?',
                       (status, completed_at or _iso_at(datetime.now(timezone.utc).timestamp()),
                        output_path, output_sha256, 1 if output_verified else 0,
                        detail, ident))
        return ident

    def entries(self, limit=200):
        """The recorded actions, newest first."""
        with self.store.connect() as db:
            rows = db.execute('SELECT * FROM actions ORDER BY created DESC, rowid DESC LIMIT ?',
                              (int(limit),)).fetchall()
        return [dict(row) for row in rows]

    def uncertain(self):
        """The recorded actions whose outcome is not known."""
        marks = ','.join('?' * len(UNCERTAIN))
        with self.store.connect() as db:
            rows = db.execute(f'SELECT * FROM actions WHERE status IN ({marks}) '
                              'ORDER BY created DESC, rowid DESC', UNCERTAIN).fetchall()
        return [dict(row) for row in rows]

    def record_receipt(self, receipt, *, agent='Personal Assistant', ident=None):
        """Record what an agent did, from its receipt."""
        data = receipt.as_dict() if hasattr(receipt, 'as_dict') else dict(receipt)
        details = data.get('details') or {}
        path, digest = _output_of(data)
        at = _iso_at(data.get('at'))
        return self.record(ident=ident or f'receipt:{data.get("action","")}:{at}',
                           agent=agent, action=data.get('action', ''),
                           status='completed', completed_at=at,
                           source=data.get('source', ''), source_link=str(data.get('source_link', '')),
                           output_path=path, output_sha256=digest,
                           output_verified=False,
                           detail=json.dumps({'outcome': data.get('outcome', ''),
                                              'details': details}, ensure_ascii=False))


def unified_rows(store, *, limit=300, verify_outputs=True, check=lambda: True, budget_seconds=3.0):
    """Every action from every agent, in one shape.

    A completion time is taken from the action's own row when it has one.
    For the older rows that never recorded one, it is read from the receipt
    in the detail when there is one. Otherwise it is unknown, and it is
    said to be unknown. It is never invented.
    """
    rows = {}

    def put(row):
        existing = rows.get(row['id'])
        if existing is None:
            rows[row['id']] = row
            return
        for key, value in row.items():
            if key == 'output_verified':
                existing[key] = bool(existing.get(key)) or bool(value)
            elif not existing.get(key) and value not in ('', None):
                existing[key] = value

    with store.connect() as db:
        for row in db.execute('SELECT * FROM actions ORDER BY rowid DESC LIMIT ?', (int(limit),)):
            put({'id': row['id'], 'agent': row['agent'], 'action': row['action'],
                 'status': row['status'], 'started_at': row['started_at'],
                 'completed_at': row['completed_at'], 'completed_at_exact': bool(row['completed_at']),
                 'source': row['source'], 'source_link': row['source_link'],
                 'output_path': row['output_path'], 'output_sha256': row['output_sha256'],
                 'output_verified': bool(row['output_verified']),
                 'detail': row['detail'], 'origin': 'action'})
        for row in db.execute('SELECT id,created,app,status,detail FROM jobs ORDER BY rowid DESC LIMIT ?',
                              (int(limit),)):
            data = _detail(row['detail'])
            at = _iso_at(data.get('at'))
            path, digest = _output_of(data)
            put({'id': row['id'], 'agent': row['app'],
                 'action': data.get('action') or data.get('kind', ''), 'status': row['status'],
                 'started_at': row['created'], 'completed_at': at, 'completed_at_exact': bool(at),
                 'source': data.get('source', ''), 'source_link': str(data.get('source_link', '')),
                 'output_path': path, 'output_sha256': digest,
                 'output_verified': bool(data.get('verified')) and bool(path) and bool(digest),
                 'detail': row['detail'], 'origin': 'job'})
        for row in db.execute('SELECT id,created,kind,status,detail FROM tasks ORDER BY rowid DESC LIMIT ?',
                              (int(limit),)):
            data = _detail(row['detail'])
            at = _iso_at(data.get('at'))
            path, digest = _output_of(data)
            put({'id': row['id'], 'agent': data.get('agent') or row['kind'],
                 'action': data.get('action') or row['kind'], 'status': row['status'],
                 'started_at': row['created'], 'completed_at': at, 'completed_at_exact': bool(at),
                 'source': data.get('source', ''), 'source_link': str(data.get('source_link', '')),
                 'output_path': path, 'output_sha256': digest,
                 'output_verified': bool(data.get('verified')) and bool(path) and bool(digest),
                 'detail': row['detail'], 'origin': 'task'})
    for receipt in store.get(RECEIPTS_KEY, []) or []:
        if not isinstance(receipt, dict):
            continue
        at = _iso_at(receipt.get('at'))
        path, digest = _output_of(receipt)
        ident = f"receipt:{receipt.get('action', '')}:{at}"
        put({'id': ident, 'agent': 'Personal Assistant', 'action': receipt.get('action', ''),
             'status': 'completed', 'started_at': at, 'completed_at': at, 'completed_at_exact': bool(at),
             'source': receipt.get('source', ''), 'source_link': str(receipt.get('source_link', '')),
             'output_path': path, 'output_sha256': digest,
             'output_verified': False,
             'detail': json.dumps({'outcome': receipt.get('outcome', '')}, ensure_ascii=False),
             'origin': 'receipt'})
    verified = {}
    deadline = time.monotonic() + budget_seconds
    def within_budget():
        return check() and time.monotonic() < deadline
    for row in rows.values():
        identity = (row.get('output_path'), row.get('output_sha256'))
        if identity not in verified:
            verified[identity] = bool(verify_output(*identity, check=within_budget).get('verified')) if verify_outputs else False
        row['output_verified'] = verified[identity]
    return sorted(rows.values(), key=lambda row: (row.get('completed_at') or row.get('started_at') or '',
                                                   row.get('id', '')), reverse=True)


def completed_today(rows, *, zone='system', now=None):
    """The actions that finished today, in the owner's own time zone.

    An action with no completion time is not counted. A day is not made up.
    """
    from core import timezones
    moment = now or datetime.now(timezone.utc)
    if zone == 'system':
        local = moment.astimezone()
    elif zone == 'UTC':
        local = moment.astimezone(timezone.utc)
    else:
        local = moment.astimezone(timezones.resolve(zone))
    today = local.date()
    counted = []
    for row in rows:
        if row.get('status') not in FINISHED:
            continue
        at = row.get('completed_at')
        if not at:
            continue
        try:
            moment_at = datetime.fromisoformat(at.replace('Z', '+00:00'))
        except ValueError:
            continue
        if moment_at.tzinfo is None:
            moment_at = moment_at.replace(tzinfo=local.tzinfo)
        if moment_at.astimezone(local.tzinfo).date() == today:
            counted.append(row)
    return counted


__all__ = ['ActionHistory', 'FINISHED', 'RECEIPTS_KEY', 'UNCERTAIN', 'completed_today',
           'unified_rows', 'verify_output']
