"""Robot simulators and the ROS 2 seam.

Two things live here:

``SimulatedDriver``
    A small, deterministic robot that obeys the same rules as a real one.
    It is what the development machine runs, and it is what the tests use.
    It moves nothing, because there is nothing to move.

``Ros2Driver``
    The adapter that would talk to a ROS 2 node. ROS is not a dependency of
    this project, so the import happens inside the class and the class
    reports plainly when ROS is not installed rather than pretending.

The point of the simulation layer is that the whole robotic path can be
exercised — the goal, the safety verdict, the telemetry, the receipts —
before any hardware is bought.
"""
from __future__ import annotations

import math

from robotics.contracts import GoalResult, RobotGoal, RobotTelemetry, now_ms
from robotics.gateway import RobotDriver


class SimulatedDriver(RobotDriver):
    """A deterministic robot in a room with waypoints."""

    name = 'simulation'

    def __init__(self, *, rooms=('desk', 'living_room', 'kitchen'), battery=92.0,
                 waypoints=None, obstacles=0, connected=True, validated=False):
        self.rooms = tuple(rooms)
        self.waypoints = dict(waypoints or {
            'desk': ('desk_front', 'desk_side'),
            'living_room': ('sofa', 'window'),
            'kitchen': ('counter', 'table'),
        })
        self.battery = float(battery)
        self.obstacles = int(obstacles)
        self.connected = bool(connected)
        self.validated = bool(validated)
        self.position = 'origin'
        self.stopped = True
        self.commands = []

    # -- reading -----------------------------------------------------------

    def telemetry(self) -> RobotTelemetry:
        return RobotTelemetry(
            connected=self.connected,
            battery_percent=self.battery,
            charging=False,
            room=self.rooms[0] if self.rooms else '',
            pose=(0.0, 0.0),
            obstacles=self.obstacles,
            emergency_stop=self.stopped,
            validated=self.validated,
            reported_at_epoch_ms=now_ms(),
        )

    # -- doing -------------------------------------------------------------

    def execute(self, goal: RobotGoal) -> GoalResult:
        self.commands.append(goal.kind)
        self.stopped = False
        if goal.kind == 'stop':
            self.stopped = True
            return GoalResult(goal.id, 'succeeded', 'The robot is stopped.', now_ms())
        if goal.kind == 'standby':
            return GoalResult(goal.id, 'succeeded', 'The robot is standing by.', now_ms())
        if goal.kind == 'observe':
            return GoalResult(goal.id, 'succeeded',
                              f'Observed {goal.target or "the room"}.', now_ms())
        if goal.kind == 'dock':
            self.position = 'dock'
            return GoalResult(goal.id, 'succeeded', 'The robot is on the dock.', now_ms())
        if goal.kind == 'goto_waypoint':
            if goal.target not in self.waypoints.get(goal.room, ()):
                return GoalResult(goal.id, 'failed',
                                  f'{goal.target} is not a known waypoint.', now_ms())
            distance = math.hypot(len(goal.target), 1.0)
            self.battery = max(0.0, self.battery - distance * 0.1)
            self.position = goal.target
            return GoalResult(goal.id, 'succeeded',
                              f'Reached {goal.target} in {goal.room}.', now_ms())
        return GoalResult(goal.id, 'failed', 'Unknown goal.', now_ms())

    def stop(self) -> GoalResult:
        self.stopped = True
        self.commands.append('stop')
        return GoalResult('', 'succeeded', 'The robot is stopped.', now_ms())

    def close(self):
        self.stopped = True


class Ros2Driver(RobotDriver):
    """The adapter that would talk to a ROS 2 node.

    ROS is not installed with this project, and it is not needed to develop
    anything above the gateway. When it is missing, the driver says so
    rather than failing in a way that looks like a robot fault.
    """

    name = 'ros2'

    def __init__(self, node_name: str = 'jarvis_robot'):
        self.node_name = node_name
        self._node = None
        self._available = False
        self._reason = 'ROS 2 is not installed on this machine.'
        try:  # pragma: no cover - depends on a machine that has ROS 2
            import rclpy  # noqa: F401
            from rclpy.node import Node  # noqa: F401
        except Exception as error:  # pragma: no cover - the usual path here
            self._reason = f'ROS 2 is not available on this machine ({error}).'
        else:  # pragma: no cover - depends on a machine that has ROS 2
            self._available = True

    def available(self) -> bool:
        return self._available

    def reason(self) -> str:
        return self._reason

    def telemetry(self) -> RobotTelemetry:
        return RobotTelemetry(connected=False, reported_at_epoch_ms=now_ms())

    def execute(self, goal: RobotGoal) -> GoalResult:  # pragma: no cover
        return GoalResult(goal.id, 'failed', self._reason, now_ms())

    def stop(self) -> GoalResult:  # pragma: no cover
        return GoalResult('', 'failed', self._reason, now_ms())
