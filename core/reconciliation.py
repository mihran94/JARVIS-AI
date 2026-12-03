"""Settling an action whose outcome is unknown.

WHAT THIS IS
    The owner's way to close an action that may or may not have reached
    the service: they look at the service, and they say what happened.

WHAT THIS IS NOT
    * It never re-runs the action. A reconciliation is a decision, and the
      decision is the owner's. Nothing here dispatches anything.
    * It never guesses. An unsettled action stays unsettled until the
      owner says what happened.
    * It never destroys the evidence. The plan, the outcome and the
      decision are all kept.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from core.action_history import ActionHistory

#: The two things the owner can say about an unsettled action.
DETERMINATIONS = ('completed', 'not_completed')

#: What each determination does to the queued action.
STATUS = {'completed': 'reconciled', 'not_completed': 'cancelled'}

#: What each determination means, in words.
MESSAGE = {
    'completed': 'The owner checked the service and the action did happen.',
    'not_completed': 'The owner checked the service and the action did not happen.',
}

#: The statuses that are waiting for the owner.
WAITING = ('outcome unknown', 'interrupted')


def _plan(detail):
    """The stored plan of an action, as a dictionary."""
    try:
        data = json.loads(detail or '{}')
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


class Reconciler:
    """The owner's way to settle an action whose outcome is unknown."""

    def __init__(self, store):
        self.store = store
        self.history = ActionHistory(store)

    def pending(self):
        """The actions that still need the owner to say what happened."""
        rows = []
        with self.store.connect() as db:
            for row in db.execute(
                    "SELECT id,status,detail FROM jobs WHERE app='Personal Assistant' "
                    "AND status IN ('outcome unknown','interrupted') ORDER BY rowid DESC"):
                plan = _plan(row['detail'])
                arguments = plan.get('arguments') or {}
                rows.append({'id': row['id'], 'status': row['status'],
                             'kind': plan.get('kind', ''), 'arguments': arguments,
                             'at': plan.get('at', ''), 'detail': row['detail']})
        return rows

    def resolve(self, ident, determination, note=''):
        """Record what the owner saw, without running anything again.

        ``completed`` keeps the action in the way of a second one, because
        it did happen and doing it again would be a duplicate.
        ``not_completed`` frees the way for a fresh request, because the
        owner has said it never reached the service.
        """
        if determination not in DETERMINATIONS:
            raise ValueError('Say whether the action happened or not.')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT status,detail FROM jobs WHERE id=? AND app='Personal Assistant'",
                             (ident,)).fetchone()
            if row is None:
                raise ValueError('Choose an action that is waiting to be reconciled.')
            if row['status'] not in WAITING:
                raise ValueError('That action is already settled.')
            plan = _plan(row['detail'])
            if not plan:
                raise ValueError('That action has no recoverable review. Inspect the service by hand.')
            stamp = datetime.now(timezone.utc).isoformat()
            plan['reconciliation'] = determination
            plan['reconciled_at'] = stamp
            if note:
                plan['reconciliation_note'] = str(note)[:500]
            detail = json.dumps(plan, ensure_ascii=False)
            status = STATUS[determination]
            db.execute('UPDATE jobs SET status=?,detail=? WHERE id=?', (status, detail, ident))
            db.execute('UPDATE tasks SET status=?,detail=? WHERE id=?', (status, detail, ident))
        arguments = plan.get('arguments') or {}
        self.history.record(ident=ident, agent='Personal Assistant',
                            action=plan.get('kind', ''), status=status,
                            completed_at='',
                            source='Reconciliation',
                            source_link=str(arguments.get('id', '') or arguments.get('source_link', '')),
                            detail=json.dumps({'determination': determination,
                                               'reconciled_at': stamp,
                                               'message': MESSAGE[determination],
                                               'note': str(note)[:500]}, ensure_ascii=False))
        return {'id': ident, 'status': status, 'determination': determination,
                                               'reconciled_at': stamp,
                'at': stamp, 'message': MESSAGE[determination]}


__all__ = ['DETERMINATIONS', 'MESSAGE', 'Reconciler', 'STATUS', 'WAITING']
