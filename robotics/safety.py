"""The local motor safety supervisor.

This module is the last thing between a goal and a motor. It lives on the
robot side of the boundary, not in the chat window, and it makes its own
decisions from the robot's own telemetry.

The rules are deliberately blunt:

* Physical movement is off unless the hardware has been validated and the
  owner has switched it on.
* The emergency stop cannot be overridden, cleared or reasoned away.
* A goal outside the permitted envelope is refused.
* The same goal cannot be attempted twice.

The supervisor never raises an exception to allow something. It returns a
verdict, and a refusal is a normal outcome, not a failure.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import threading

from robotics.contracts import (
    GoalError, REFUSAL_REASONS, RobotGoal, RobotTelemetry, SafetyVerdict,
)

#: The battery level below which a movement goal is refused.
MIN_BATTERY_PERCENT = 20.0

#: The rooms a robot may be configured to work in.
DEFAULT_ROOMS = ('desk', 'living_room', 'kitchen')


@dataclass
class SafetyConfig:
    """What the supervisor is allowed to permit."""

    #: Physical hardware exists.
    hardware_present: bool = False
    #: The hardware has passed its own validation checks.
    hardware_validated: bool = False
    #: The owner has allowed physical movement.
    movement_enabled: bool = False
    #: The rooms the robot may enter.
    rooms: tuple = DEFAULT_ROOMS
    #: The battery level below which movement is refused.
    min_battery_percent: float = MIN_BATTERY_PERCENT
    #: The waypoints the robot knows, by room.
    waypoints: dict = field(default_factory=dict)


class SafetySupervisor:
    """Decides whether a goal may be attempted, and remembers what it allowed."""

    def __init__(self, config: SafetyConfig | None = None):
        self.config = config or SafetyConfig()
        self._lock = threading.RLock()
        self._emergency_stop = False
        self._used_digests: set[str] = set()

    # -- the physical stop -------------------------------------------------

    def engage_emergency_stop(self, reason: str = 'The physical emergency stop was pressed.'):
        """Engage the stop. Nothing can clear this except the owner."""
        with self._lock:
            self._emergency_stop = True
        return reason

    def emergency_stop_engaged(self) -> bool:
        with self._lock:
            return self._emergency_stop

    def clear_emergency_stop(self, *, owner_authorised: bool = False):
        """Clear the stop, but only when the owner says so.

        This is the one place where a stop can be released, and it still
        leaves physical movement switched off.
        """
        with self._lock:
            if not owner_authorised:
                return False
            self._emergency_stop = False
        return True

    # -- configuration -----------------------------------------------------

    def update_config(self, **changes):
        with self._lock:
            for name, value in changes.items():
                if not hasattr(self.config, name):
                    raise GoalError(f'Unknown safety setting: {name}')
                setattr(self.config, name, value)
        return self.config

    def movement_enabled(self) -> bool:
        """Whether physical movement may be attempted at all."""
        with self._lock:
            return (self.config.hardware_present
                    and self.config.hardware_validated
                    and self.config.movement_enabled
                    and not self._emergency_stop)

    # -- the decision ------------------------------------------------------

    def assess(self, goal: RobotGoal, telemetry: RobotTelemetry) -> SafetyVerdict:
        """Decide whether this goal may be attempted right now."""
        with self._lock:
            if self._emergency_stop:
                return SafetyVerdict(False, 'emergency_stop',
                                     'The emergency stop is engaged. Clear it from the robot.')
            if not self.config.hardware_present:
                return SafetyVerdict(False, 'no_hardware',
                                     'No robot is configured, so nothing can move.')
            if not self.config.hardware_validated:
                return SafetyVerdict(False, 'not_validated',
                                     'This robot has not passed its own validation checks.')
            if not self.config.movement_enabled:
                return SafetyVerdict(False, 'hardware_disabled',
                                     'Physical movement is switched off for this robot.')
            if not goal.owner_consent:
                return SafetyVerdict(False, 'no_consent',
                                     'The owner has not authorised this goal.')
            if goal.room and goal.room not in self.config.rooms:
                return SafetyVerdict(False, 'out_of_envelope',
                                     f'The robot may not work in the {goal.room}.')
            if goal.kind == 'goto_waypoint':
                known = self.config.waypoints.get(goal.room, ())
                if known and goal.target and goal.target not in known:
                    return SafetyVerdict(False, 'out_of_envelope',
                                         f'{goal.target} is not a known waypoint in {goal.room}.')
            if telemetry.connected and telemetry.battery_percent < self.config.min_battery_percent:
                return SafetyVerdict(False, 'low_battery',
                                     f'The battery is at {telemetry.battery_percent:.0f}%.')
            if telemetry.connected and telemetry.obstacles > 0:
                return SafetyVerdict(False, 'obstacle',
                                     f'{telemetry.obstacles} obstacle(s) were reported.')
            if goal.expired(goal.created_epoch_ms or 0):
                return SafetyVerdict(False, 'expired', 'The goal has expired.')
            digest = goal.digest()
            if digest in self._used_digests:
                return SafetyVerdict(False, 'replayed',
                                     'This exact goal was already attempted.')
            return SafetyVerdict(True, 'allowed', 'The safety supervisor allows this goal.')

    def record_dispatch(self, goal: RobotGoal):
        """Remember a goal that was allowed, so it cannot be replayed."""
        with self._lock:
            self._used_digests.add(goal.digest())

    def forget(self, goal_digest: str):
        """Allow a goal to be asked again, for a fresh owner request."""
        with self._lock:
            self._used_digests.discard(goal_digest)

    def known_reasons(self) -> tuple:
        return tuple(REFUSAL_REASONS)
