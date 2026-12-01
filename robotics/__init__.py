"""The future robotics extension for JARVIS M-CORE.

This package is the architecture, not the hardware. It defines the goal
contract, the local safety supervisor, the gateway and the simulator that
the rest of the system would talk to.

Physical movement is off by default. It stays off until a real robot has
passed its own validation, the owner has switched it on, and the safety
supervisor has allowed the particular goal.

Author: M. Mihran
"""
from robotics.contracts import (
    GOAL_KINDS, GOAL_STATES, REFUSAL_REASONS, GoalError, GoalResult, RobotGoal,
    RobotTelemetry, SafetyVerdict,
)
from robotics.gateway import RobotDriver, RobotGateway
from robotics.safety import SafetyConfig, SafetySupervisor
from robotics.simulation import Ros2Driver, SimulatedDriver

__all__ = [
    'GOAL_KINDS', 'GOAL_STATES', 'REFUSAL_REASONS', 'GoalError', 'GoalResult',
    'RobotGoal', 'RobotTelemetry', 'SafetyVerdict', 'RobotDriver', 'RobotGateway',
    'SafetyConfig', 'SafetySupervisor', 'Ros2Driver', 'SimulatedDriver',
]
