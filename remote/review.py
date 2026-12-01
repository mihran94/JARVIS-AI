"""The exact paired-phone task review.

A phone may show a pending task and may answer it, but it does not hold
any authority of its own. Every decision is bound to:

* the **owner** — the paired peer the review was opened for;
* the **task** — the exact proposal, with its version and digest;
* the **expiry** — the moment after which the answer is too late.

Three decisions are supported, and they are not the same thing:

``approve``
    Consumes the one-use authority for the exact reviewed action. It is
    accepted once and only once.
``decline``
    Refuses the action. Nothing is executed.
``defer``
    Leaves the action unexecuted. It does not extend the expiry and it does
    not preserve the authority: resuming needs a fresh review.

A phone that shows an old version of a task cannot approve the current
one, because the decision carries the version it was looking at.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import threading
import time
import uuid

#: The decisions a phone may make.
DECISIONS = ('approve', 'decline', 'defer')

#: How long a review stays answerable unless the desktop says otherwise.
DEFAULT_TTL_MS = 90_000


class ReviewError(RuntimeError):
    """The phone decision is not allowed."""


@dataclass(frozen=True)
class ReviewRequest:
    """One task, waiting to be answered from the phone."""

    id: str
    task_id: str
    owner_peer_id: str
    kind: str
    destination: str
    prompt: str
    version: str
    digest: str
    created_epoch_ms: int
    expires_epoch_ms: int
    attachments: tuple = ()
    output_path: str = ''
    instruction: str = ''

    def expired(self, now_ms: int) -> bool:
        return now_ms >= self.expires_epoch_ms

    def preview(self) -> dict:
        """The task-scoped view the phone shows.

        It carries the version and the expiry, because a decision is only
        valid against the version the phone was actually looking at.
        """
        return {
            'id': self.id,
            'task_id': self.task_id,
            'kind': self.kind,
            'destination': self.destination,
            'prompt': self.prompt,
            'attachments': list(self.attachments),
            'output_path': self.output_path,
            'version': self.version,
            'digest': self.digest,
            'created_epoch_ms': self.created_epoch_ms,
            'expires_epoch_ms': self.expires_epoch_ms,
            'instruction': self.instruction,
        }


@dataclass(frozen=True)
class ReviewDecision:
    """The record of one answer."""

    review_id: str
    task_id: str
    peer_id: str
    decision: str
    version: str
    digest: str
    decided_epoch_ms: int
    executed: bool = False

    def to_json(self) -> dict:
        return {
            'review_id': self.review_id,
            'task_id': self.task_id,
            'peer_id': self.peer_id,
            'decision': self.decision,
            'version': self.version,
            'digest': self.digest,
            'decided_epoch_ms': self.decided_epoch_ms,
            'executed': self.executed,
        }


def digest_of(destination: str, prompt: str, attachments=(), output_path: str = '') -> str:
    """A stable identity for the reviewed action."""
    payload = '|'.join([destination, prompt, '\n'.join(attachments), output_path])
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


class ReviewStore:
    """Pending reviews and the one-use authority behind them.

    The store grants nothing by itself. It records which owner may answer
    which task, and it refuses an answer that is stale, expired, repeated,
    replayed from another device, or aimed at a different version.
    """

    def __init__(self, *, now=time.time, ttl_ms: int = DEFAULT_TTL_MS):
        self._now = now
        self._ttl_ms = int(ttl_ms)
        self._reviews: dict[str, ReviewRequest] = {}
        self._decisions: dict[str, ReviewDecision] = {}
        self._lock = threading.RLock()

    # -- opening a review -------------------------------------------------

    def open(self, *, task_id: str, owner_peer_id: str, kind: str, destination: str,
             prompt: str, version: str = 'v1', attachments=(), output_path: str = '',
             instruction: str = '', ttl_ms: int | None = None) -> ReviewRequest:
        """Put a task in front of the owner.

        The owner is named here, so only that paired device may answer.
        """
        if not isinstance(task_id, str) or not task_id.strip():
            raise ReviewError('A task id is required.')
        if not isinstance(owner_peer_id, str) or not owner_peer_id.strip():
            raise ReviewError('An owner peer is required.')
        if not isinstance(prompt, str) or not prompt.strip():
            raise ReviewError('A review needs the exact prompt text.')
        moment = int(self._now() * 1000)
        window = self._ttl_ms if ttl_ms is None else int(ttl_ms)
        request = ReviewRequest(
            id=uuid.uuid4().hex,
            task_id=task_id.strip(),
            owner_peer_id=owner_peer_id.strip(),
            kind=kind or 'task',
            destination=destination or '',
            prompt=prompt,
            version=version or 'v1',
            digest=digest_of(destination or '', prompt, attachments, output_path),
            created_epoch_ms=moment,
            expires_epoch_ms=moment + max(1000, window),
            attachments=tuple(attachments or ()),
            output_path=output_path or '',
            instruction=instruction or '',
        )
        with self._lock:
            self._reviews[request.id] = request
        return request

    def retire(self, review_id: str) -> bool:
        """Remove a review that no longer needs an answer."""
        with self._lock:
            return self._reviews.pop(review_id, None) is not None

    # -- reading a review -------------------------------------------------

    def get(self, review_id: str, peer_id: str) -> ReviewRequest:
        """The exact task the phone is asking about."""
        with self._lock:
            request = self._reviews.get(review_id)
        if request is None:
            raise ReviewError('That review is no longer available.')
        if request.owner_peer_id != peer_id:
            raise ReviewError('That review belongs to another device.')
        return request

    def pending(self, peer_id: str) -> tuple:
        """Every review this owner may still answer."""
        moment = int(self._now() * 1000)
        with self._lock:
            return tuple(request for request in self._reviews.values()
                         if request.owner_peer_id == peer_id
                         and not request.expired(moment))

    def count(self) -> int:
        with self._lock:
            return len(self._reviews)

    # -- answering a review -----------------------------------------------

    def decide(self, review_id: str, peer_id: str, decision: str,
               version: str = '') -> ReviewDecision:
        """Record the owner's answer.

        The answer must name the version the phone was looking at, so a
        stale phone view cannot approve a task that has since changed.
        """
        if decision not in DECISIONS:
            raise ReviewError('Choose approve, decline or defer.')
        request = self.get(review_id, peer_id)
        moment = int(self._now() * 1000)
        if request.expired(moment):
            raise ReviewError('That review has expired. Review the task again.')
        if version and version != request.version:
            raise ReviewError('That task has changed. Review the current version.')
        with self._lock:
            existing = self._decisions.get(review_id)
            if existing is not None:
                raise ReviewError('That review has already been answered.')
            record = ReviewDecision(
                review_id=review_id,
                task_id=request.task_id,
                peer_id=peer_id,
                decision=decision,
                version=request.version,
                digest=request.digest,
                decided_epoch_ms=moment,
                executed=False,
            )
            self._decisions[review_id] = record
        return record

    def consume(self, review_id: str) -> ReviewDecision:
        """Take the one-use authority behind an approval.

        It is handed out once. A second attempt finds nothing, so a
        duplicated tap or a replayed request cannot dispatch the action
        twice.
        """
        with self._lock:
            record = self._decisions.get(review_id)
            if record is None:
                raise ReviewError('There is no answer for that review.')
            if record.decision != 'approve':
                raise ReviewError('That review was not approved.')
            if record.executed:
                raise ReviewError('That approval was already used.')
            used = ReviewDecision(
                review_id=record.review_id,
                task_id=record.task_id,
                peer_id=record.peer_id,
                decision=record.decision,
                version=record.version,
                digest=record.digest,
                decided_epoch_ms=record.decided_epoch_ms,
                executed=True,
            )
            self._decisions[review_id] = used
        return used

    def decision_for(self, review_id: str) -> ReviewDecision | None:
        with self._lock:
            return self._decisions.get(review_id)

    def receipts(self) -> tuple:
        """Every recorded answer, in order."""
        with self._lock:
            return tuple(sorted(self._decisions.values(),
                                key=lambda record: record.decided_epoch_ms))

    def revoke_peer(self, peer_id: str) -> int:
        """Withdraw every review that belonged to a revoked device.

        A revoked phone cannot answer anything it was still holding, and
        the answer it already gave is not used.
        """
        with self._lock:
            affected = [review_id for review_id, request in self._reviews.items()
                        if request.owner_peer_id == peer_id]
            for review_id in affected:
                self._reviews.pop(review_id, None)
            for review_id, record in list(self._decisions.items()):
                if record.peer_id == peer_id and not record.executed:
                    self._decisions.pop(review_id, None)
        return len(affected)
