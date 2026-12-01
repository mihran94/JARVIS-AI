"""The rules for a spoken approval of a provider request.

These rules are here, and not in the window, because they are the part
that must not be wrong: a spoken word may only send a prompt when it
carries the code of the review that is on screen, said in the voice
session that armed it, with the same microphone consent, in the same
conversation, and before the review expires.

Nothing here needs Qt, so every rule is checked directly.
"""
from __future__ import annotations

from dataclasses import dataclass
import secrets
import time

#: How long a spoken review stays open.
REVIEW_SECONDS = 90

#: The problems a spoken decision may have. The window shows the reason.
NO_CODE = 'no-code'
WRONG_CODE = 'wrong-code'
STALE_SESSION = 'stale-session'
REVOKED_CONSENT = 'revoked-consent'
WRONG_ORIGIN = 'wrong-origin'
EXPIRED = 'expired'
STALE_PLAN = 'stale-plan'
CHANGED_REVIEW = 'changed-review'
STOPPED = 'stopped'


@dataclass(frozen=True)
class ApprovalBinding:
    """What one spoken review is bound to.

    The binding is what makes the code worth anything: it names the exact
    request, and it cannot be carried over to another one.
    """

    code: str
    request_id: str
    digest: str
    session: str
    consent_revision: int
    origin: str
    label: str
    expires_at: float

    def remaining(self, now: float) -> float:
        return max(0.0, self.expires_at - now)

    def expired(self, now: float) -> bool:
        return now >= self.expires_at


def new_code(used=()) -> str:
    """A six-digit code that is not one of the codes already in use."""
    taken = set(used)
    code = f'{secrets.randbelow(1_000_000):06d}'
    while code in taken:
        code = f'{secrets.randbelow(1_000_000):06d}'
    return code


def make_binding(*, request_id: str, digest: str, session: str, consent_revision: int,
                 origin: str, label: str, used=(), now: float = None,
                 code: str = None) -> ApprovalBinding:
    """Bind a new code to one request.

    ``label`` is the text the owner sees for this review, so the code and
    the label are the same review and a decision can be checked against
    both. A caller that has already chosen the code — because the code is
    part of the text on screen — passes it in; the code is then the
    caller's to keep out of circulation.
    """
    moment = time.monotonic() if now is None else now
    return ApprovalBinding(code=code or new_code(used), request_id=request_id, digest=digest,
                            session=session, consent_revision=consent_revision,
                            origin=origin, label=label,
                            expires_at=moment + REVIEW_SECONDS)


def decision_problem(binding: ApprovalBinding, decision, *, now: float = None,
                      session: str = '', consent_revision: int = -1, origin: str = '',
                      plan_digest: str = '', label: str = '', stopped: bool = False,
                      request_id: str = '') -> str:
    """Why a spoken decision may not be carried out, or '' when it may.

    Every condition is checked, and the first failure is reported, so the
    owner is told exactly why nothing happened.
    """
    moment = time.monotonic() if now is None else now
    if decision is None:
        return NO_CODE
    if stopped:
        return STOPPED
    if decision.code != binding.code:
        return WRONG_CODE
    if session != binding.session:
        return STALE_SESSION
    if consent_revision != binding.consent_revision:
        return REVOKED_CONSENT
    if origin != binding.origin:
        return WRONG_ORIGIN
    if binding.expired(moment):
        return EXPIRED
    if request_id and request_id != binding.request_id:
        return STALE_PLAN
    if plan_digest and plan_digest != binding.digest:
        return STALE_PLAN
    if label and label != binding.label:
        return CHANGED_REVIEW
    return ''


#: What the owner is told for each problem.
MESSAGES = {
    NO_CODE: 'No voice approval recorded. Use the exact code on the current action review.',
    WRONG_CODE: 'That code does not match the current action review. No action ran.',
    STALE_SESSION: 'The conversation changed, so the voice review no longer applies.',
    REVOKED_CONSENT: 'The microphone permission changed, so the voice review no longer applies.',
    WRONG_ORIGIN: 'That was a different voice session, so the voice review no longer applies.',
    EXPIRED: 'The voice review expired, so no action ran.',
    STALE_PLAN: 'The reviewed request is no longer current, so no action ran.',
    CHANGED_REVIEW: 'The review on screen changed, so no action ran.',
    STOPPED: 'Emergency stop is active, so no action ran.',
}


def spoken_digits(code: str) -> str:
    """The code, spaced out, for the spoken instruction."""
    return ' '.join(code)


class RequestRegistry:
    """Keeps track of the request that is current.

    A result that belongs to a request that is no longer current is
    dropped. A late callback may not publish a success, and it may not
    replace a newer request.
    """

    def __init__(self):
        self.request_id = ''
        self.counter = 0

    def start(self) -> str:
        """Begin a new request and return its identity."""
        self.counter += 1
        self.request_id = f'{self.counter:04d}-{secrets.token_hex(8)}'
        return self.request_id

    def is_current(self, request_id: str) -> bool:
        return bool(request_id) and request_id == self.request_id

    def clear(self) -> None:
        self.request_id = ''


__all__ = ['ApprovalBinding', 'CHANGED_REVIEW', 'EXPIRED', 'MESSAGES', 'NO_CODE',
           'REVIEW_SECONDS', 'REVOKED_CONSENT', 'RequestRegistry', 'STALE_PLAN',
           'STALE_SESSION', 'STOPPED', 'WRONG_CODE', 'WRONG_ORIGIN', 'decision_problem',
           'make_binding', 'new_code', 'spoken_digits']
