"""The robotics architecture: goals, safety and the simulation path.

Nothing here moves a real robot. The point of these checks is that the
whole path — the goal, the verdict, the dispatch and the receipt — works
before any hardware exists, and that the safety rules hold at every step.
"""
import pytest

from robotics import (
    GoalError, RobotGateway, SafetyConfig, SafetySupervisor, SimulatedDriver,
)
from robotics.contracts import GOAL_KINDS, REFUSAL_REASONS


def _ready_gateway(**config_changes):
    """A gateway with a simulated robot that has passed its checks."""
    driver = SimulatedDriver(validated=True)
    supervisor = SafetySupervisor(SafetyConfig(
        hardware_present=True,
        hardware_validated=True,
        movement_enabled=True,
        waypoints=dict(driver.waypoints)))
    for name, value in config_changes.items():
        setattr(supervisor.config, name, value)
    return RobotGateway(driver=driver, supervisor=supervisor), driver


def test_the_goal_kinds_are_the_documented_ones():
    assert GOAL_KINDS == ('standby', 'goto_waypoint', 'observe', 'dock', 'stop')


def test_proposing_a_goal_moves_nothing():
    gateway, driver = _ready_gateway()
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front')
    assert goal.id
    assert driver.commands == []
    assert goal.digest()


def test_an_unknown_goal_kind_is_refused():
    gateway, _ = _ready_gateway()
    with pytest.raises(GoalError, match='Unknown robot goal'):
        gateway.propose('launch_missiles')


def test_no_hardware_means_nothing_moves():
    driver = SimulatedDriver(validated=True)
    gateway = RobotGateway(driver=driver, supervisor=SafetySupervisor(SafetyConfig()))
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert result.state == 'refused'
    assert 'no_hardware' in result.detail
    assert driver.commands == []


def test_unvalidated_hardware_means_nothing_moves():
    driver = SimulatedDriver(validated=False)
    supervisor = SafetySupervisor(SafetyConfig(hardware_present=True,
                                               movement_enabled=True))
    gateway = RobotGateway(driver=driver, supervisor=supervisor)
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert 'not_validated' in result.detail
    assert driver.commands == []


def test_movement_stays_off_until_the_owner_switches_it_on():
    driver = SimulatedDriver(validated=True)
    supervisor = SafetySupervisor(SafetyConfig(hardware_present=True,
                                               hardware_validated=True))
    gateway = RobotGateway(driver=driver, supervisor=supervisor)
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    assert 'hardware_disabled' in gateway.dispatch(goal).detail
    assert driver.commands == []


def test_a_goal_without_owner_consent_is_refused():
    gateway, driver = _ready_gateway()
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=False)
    result = gateway.dispatch(goal)
    assert 'no_consent' in result.detail
    assert driver.commands == []


def test_an_owner_consented_goal_is_allowed():
    gateway, driver = _ready_gateway()
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert result.state == 'succeeded'
    assert driver.commands == ['goto_waypoint']


def test_a_room_outside_the_envelope_is_refused():
    gateway, driver = _ready_gateway()
    goal = gateway.propose('goto_waypoint', room='garage', target='workbench',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert 'out_of_envelope' in result.detail
    assert driver.commands == []


def test_an_unknown_waypoint_is_refused():
    gateway, driver = _ready_gateway()
    goal = gateway.propose('goto_waypoint', room='desk', target='the_bin',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert 'out_of_envelope' in result.detail
    assert driver.commands == []


def test_a_low_battery_is_refused():
    gateway, driver = _ready_gateway()
    driver.battery = 5.0
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert 'low_battery' in result.detail
    assert driver.commands == []


def test_a_reported_obstacle_is_refused():
    gateway, driver = _ready_gateway()
    driver.obstacles = 2
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert 'obstacle' in result.detail
    assert driver.commands == []


def test_the_same_goal_cannot_be_run_twice():
    gateway, driver = _ready_gateway()
    gateway.propose('goto_waypoint', room='desk', target='desk_front',
                    owner_consent=True)
    first = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    assert gateway.dispatch(first).state == 'succeeded'
    second = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                             owner_consent=True)
    result = gateway.dispatch(second)
    assert 'replayed' in result.detail
    assert driver.commands == ['goto_waypoint']


def test_the_emergency_stop_holds_every_goal():
    gateway, driver = _ready_gateway()
    gateway.emergency_stop()
    assert gateway.supervisor.emergency_stop_engaged()
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert 'emergency_stop' in result.detail
    assert 'goto_waypoint' not in driver.commands


def test_the_emergency_stop_cannot_be_cleared_without_the_owner():
    gateway, _ = _ready_gateway()
    gateway.emergency_stop()
    assert gateway.supervisor.clear_emergency_stop(owner_authorised=False) is False
    assert gateway.supervisor.emergency_stop_engaged()


def test_the_owner_can_clear_the_stop_but_movement_stays_off():
    gateway, _ = _ready_gateway()
    gateway.emergency_stop()
    assert gateway.supervisor.clear_emergency_stop(owner_authorised=True) is True
    assert not gateway.supervisor.emergency_stop_engaged()
    gateway.supervisor.update_config(movement_enabled=False)
    assert gateway.supervisor.movement_enabled() is False


def test_a_refusal_is_a_result_not_an_exception():
    gateway, _ = _ready_gateway()
    goal = gateway.propose('goto_waypoint', room='garage', target='bench',
                            owner_consent=True)
    result = gateway.dispatch(goal)
    assert result.state == 'refused'
    assert result.goal_id == goal.id


def test_the_status_reports_the_truth():
    gateway, driver = _ready_gateway()
    status = gateway.status()
    assert status['driver'] == 'simulation'
    assert status['movement_enabled'] is True
    assert status['emergency_stop'] is False
    assert status['telemetry']['battery_percent'] == pytest.approx(92.0)


def test_the_status_of_a_disabled_robot_says_so():
    driver = SimulatedDriver()
    gateway = RobotGateway(driver=driver, supervisor=SafetySupervisor(SafetyConfig()))
    status = gateway.status()
    assert status['movement_enabled'] is False
    assert status['telemetry']['connected'] is True


def test_every_refusal_reason_is_a_known_one():
    gateway, _ = _ready_gateway()
    gateway.supervisor.update_config(hardware_present=False)
    goal = gateway.propose('standby', owner_consent=True)
    verdict = gateway.assess(goal)
    assert verdict.reason in REFUSAL_REASONS


def test_the_simulated_robot_reaches_a_known_waypoint():
    gateway, driver = _ready_gateway()
    goal = gateway.propose('goto_waypoint', room='desk', target='desk_front',
                            owner_consent=True)
    gateway.dispatch(goal)
    assert driver.position == 'desk_front'
    assert driver.battery < 92.0


def test_the_simulated_robot_docks():
    gateway, driver = _ready_gateway()
    goal = gateway.propose('dock', room='desk', owner_consent=True)
    assert gateway.dispatch(goal).state == 'succeeded'
    assert driver.position == 'dock'


def test_the_ros_adapter_says_plainly_when_ros_is_missing():
    from robotics.simulation import Ros2Driver
    driver = Ros2Driver()
    assert isinstance(driver.available(), bool)
    if not driver.available():
        assert 'ROS 2' in driver.reason()
        assert driver.telemetry().connected is False


def test_the_robot_link_is_planned_until_the_hardware_exists():
    """The HUD must label the robot as Planned, not as connected."""
    from desktop import mcore_hud_state as hud
    snapshot = hud.derive(hud.HudFacts())
    assert 'Robot' in snapshot.indicator(hud.INDICATOR_FUTURE)
    assert 'Planned' in snapshot.indicator(hud.INDICATOR_FUTURE)
