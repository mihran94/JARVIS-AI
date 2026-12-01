"""The contracts a robot gateway speaks.

These are the shapes that travel between JARVIS and a robot, and between
JARVIS and a simulator. They are deliberately plain data so that the
gateway, the safety supervisor and the simulator can all be checked without
ROS, without a robot and without a network.

Nothing here moves anything. A goal is a description; the safety
supervisor decides whether it may be attempted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import time
import uuid

#: The kinds of goal the gateway understands.
GOAL_KINDS = (
    'standby',        # do nothing but report health
    'goto_waypoint',  # move to a named place in a permitted room
    'observe',        # point a camera at something and hold it
    'dock',           # go to the charger
    'stop',           # stop everything, now
)

#: The states a goal may be in.
GOAL_STATES = (
    'proposed',   # described, not yet allowed
    'allowed',    # safety supervisor has accepted it
    'active',     # running
    'succeeded',
    'failed',
    'refused',    # the safety supervisor said no
    'expired',
)

#: The states from which a goal will not change again.
TERMINAL_STATES = ('succeeded', 'failed', 'refused', 'expired')

#: The reasons a goal may be refused.
REFUSAL_REASONS = (
    'no_hardware',        # no robot is configured at all
    'hardware_disabled',  # hardware exists but movement is switched off
    'not_validated',      # the hardware has not passed its own checks
    'emergency_stop',     # the stop is engaged
    'out_of_envelope',    # the goal leaves the permitted area
    'low_battery',        # not enough charge to attempt it
    'obstacle',           # something is in the way
    'no_consent',         # the owner has not authorised this goal
    'replayed',           # the same goal was already used
)


class GoalError(RuntimeError):
    """The goal is not allowed to exist in this form."""


@dataclass(frozen=True)
class RobotGoal:
    """One bounded instruction for a robot."""

    id: str
    kind: str
    room: str
    target: str = ''
    arguments: dict = field(default_factory=dict)
    owner_consent: bool = False
    created_epoch_ms: int = 0
    expires_epoch_ms: int = 0
    waypoint_digest: str = ''

    def digest(self) -> str:
        """A stable identity for this goal.

        Replay protection uses it: the same goal, asked twice, has the same
        digest and the second attempt is refused.
        """
        payload = '|'.join([self.kind, self.room, self.target,
                             ','.join(sorted(self.arguments)),
                             str(self.owner_consent)])
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()

    def expired(self, now_ms: int) -> bool:
        return bool(self.expires_epoch_ms) and now_ms >= self.expires_epoch_ms

    def to_json(self) -> dict:
        return {
            'id': self.id,
            'kind': self.kind,
            'room': self.room,
            'target': self.target,
            'arguments': dict(self.arguments),
            'owner_consent': self.owner_consent,
            'created_epoch_ms': self.created_epoch_ms,
            'expires_epoch_ms': self.expires_epoch_ms,
        }


@dataclass(frozen=True)
class RobotTelemetry:
    """What the robot reports about itself."""

    connected: bool = False
    battery_percent: float = 0.0
    charging: bool = False
    room: str = ''
    pose: tuple = ()
    obstacles: int = 0
    emergency_stop: bool = False
    validated: bool = False
    reported_at_epoch_ms: int = 0

    def to_json(self) -> dict:
        return {
            'connected': self.connected,
            'battery_percent': self.battery_percent,
            'charging': self.charging,
            'room': self.room,
            'pose': list(self.pose),
            'obstacles': self.obstacles,
            'emergency_stop': self.emergency_stop,
            'validated': self.validated,
            'reported_at_epoch_ms': self.reported_at_epoch_ms,
        }


@dataclass(frozen=True)
class SafetyVerdict:
    """The safety supervisor's answer to one goal."""

    allowed: bool
    reason: str
    detail: str = ''

    def to_json(self) -> dict:
        return {'allowed': self.allowed, 'reason': self.reason, 'detail': self.detail}


@dataclass(frozen=True)
class GoalResult:
    """The outcome of one goal."""

    goal_id: str
    state: str
    detail: str = ''
    at_epoch_ms: int = 0

    def to_json(self) -> dict:
        return {
            'goal_id': self.goal_id,
            'state': self.state,
            'detail': self.detail,
            'at_epoch_ms': self.at_epoch_ms,
        }


def new_goal_id() -> str:
    return uuid.uuid4().hex


def now_ms() -> int:
    return int(time.time() * 1000)
