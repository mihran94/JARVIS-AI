"""The robot gateway.

The gateway is the seam between JARVIS and a robot. It takes a goal,
checks it against the safety supervisor, hands it to a driver and reports
what actually happened.

It is written so that the driver can be anything: the built-in simulator,
a ROS 2 node, or a vendor SDK. Nothing about the gateway depends on ROS
being installed, which is what keeps this testable on a development
machine.

The gateway never moves a robot by itself. It can only ask a driver to do
so, and it only does that after the safety supervisor has allowed the goal.
"""
from __future__ import annotations

from dataclasses import dataclass
import threading

from robotics.contracts import (
    GOAL_KINDS, GoalError, GoalResult, RobotGoal, RobotTelemetry, SafetyVerdict,
    new_goal_id, now_ms,
)
from robotics.safety import SafetyConfig, SafetySupervisor


class RobotDriver:
    """The interface every robot or simulator implements."""

    name = 'driver'

    def telemetry(self) -> RobotTelemetry:
        """What the robot reports about itself right now."""
        raise NotImplementedError

    def execute(self, goal: RobotGoal) -> GoalResult:
        """Carry out one goal. The caller has already checked it."""
        raise NotImplementedError

    def stop(self) -> GoalResult:
        """Stop everything, now."""
        raise NotImplementedError

    def close(self):
        """Release whatever the driver holds."""


@dataclass
class RobotGateway:
    """Routes a goal from JARVIS to a robot, under the safety supervisor."""

    driver: RobotDriver
    supervisor: SafetySupervisor
    ttl_ms: int = 120_000

    def __post_init__(self):
        self._lock = threading.RLock()
        self._history: list[GoalResult] = []

    # -- describing -------------------------------------------------------

    def propose(self, kind: str, room: str = '', target: str = '', *,
                arguments: dict | None = None, owner_consent: bool = False,
                ttl_ms: int | None = None) -> RobotGoal:
        """Describe a goal. This does not move anything."""
        if kind not in GOAL_KINDS:
            raise GoalError(f'Unknown robot goal: {kind}')
        if not isinstance(room, str) or not isinstance(target, str):
            raise GoalError('The room and the target must be text.')
        if arguments is not None and not isinstance(arguments, dict):
            raise GoalError('The goal arguments must be a mapping.')
        moment = now_ms()
        window = self.ttl_ms if ttl_ms is None else int(ttl_ms)
        return RobotGoal(
            id=new_goal_id(),
            kind=kind,
            room=room,
            target=target,
            arguments=dict(arguments or {}),
            owner_consent=bool(owner_consent),
            created_epoch_ms=moment,
            expires_epoch_ms=moment + max(1000, window),
        )

    def telemetry(self) -> RobotTelemetry:
        return self.driver.telemetry()

    def status(self) -> dict:
        """The honest status of the robot link."""
        telemetry = self.driver.telemetry()
        return {
            'driver': self.driver.name,
            'movement_enabled': self.supervisor.movement_enabled(),
            'emergency_stop': self.supervisor.emergency_stop_engaged(),
            'telemetry': telemetry.to_json(),
            'results': [result.to_json() for result in self._history[-20:]],
        }

    # -- the decision ------------------------------------------------------

    def assess(self, goal: RobotGoal) -> SafetyVerdict:
        """Ask the safety supervisor about a goal, without running it."""
        return self.supervisor.assess(goal, self.driver.telemetry())

    def dispatch(self, goal: RobotGoal) -> GoalResult:
        """Run a goal, if the safety supervisor allows it.

        A refusal is returned as a result, not raised: refusing is the
        correct behaviour, not an error.
        """
        with self._lock:
            telemetry = self.driver.telemetry()
            verdict = self.supervisor.assess(goal, telemetry)
            if not verdict.allowed:
                result = GoalResult(goal.id, 'refused',
                                    f'{verdict.reason}: {verdict.detail}',
                                    now_ms())
                self._history.append(result)
                return result
            self.supervisor.record_dispatch(goal)
            try:
                result = self.driver.execute(goal)
            except Exception as error:
                result = GoalResult(goal.id, 'failed', f'The robot could not run the goal: {error}',
                                    now_ms())
            self._history.append(result)
            return result

    def emergency_stop(self, reason: str = ''):
        """Stop the robot and hold the stop until the owner clears it."""
        self.supervisor.engage_emergency_stop(
            reason or 'The emergency stop was engaged from JARVIS.')
        try:
            return self.driver.stop()
        except Exception:
            return GoalResult('', 'failed', 'The robot did not confirm the stop.', now_ms())

    def history(self) -> tuple:
        with self._lock:
            return tuple(self._history)
