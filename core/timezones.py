"""Named time zones, including on Windows where the OS has no zone database.

WHAT THIS IS
    One place that decides what a named time zone means, so the desktop,
    the scheduler, the owner's preflight report and the tests all agree.

WHAT THIS IS NOT
    * It never guesses a fixed UTC offset for a zone it cannot resolve. A
      named zone that is missing stays missing, with a readable reason.
    * It never silently falls back to UTC or to the system clock.
    * It never installs anything. `tzdata` is the owner's decision.
"""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

#: The operating system's own time zone. Always available.
SYSTEM = 'system'

#: UTC. Always available: it needs no database.
UTC = 'UTC'

#: Zones probed to decide whether a zone database is usable at all.
PROBE_ZONES = ('Asia/Kolkata', 'Europe/London', 'America/New_York')

#: The command the owner runs, after they approve it, to get named zones.
TZDATA_COMMAND = 'python -m pip install tzdata'


class TimezoneUnavailable(ValueError):
    """A named time zone cannot be resolved on this machine."""


def tzdata_installed() -> bool:
    """The `tzdata` package is importable: the Windows path to named zones."""
    from importlib.util import find_spec
    try:
        return find_spec('tzdata') is not None
    except (ImportError, ValueError):
        return False


def usable_zones() -> list:
    """The named zones this machine can actually resolve, sorted."""
    try:
        return sorted(available_timezones())
    except Exception:
        return []


def zone_database_available() -> bool:
    """True when at least one named zone resolves here."""
    for name in PROBE_ZONES:
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, KeyError):
            continue
        return True
    return False


def unavailable_message(name: str) -> str:
    """Why a zone is missing, and what the owner may do about it."""
    return (
        f'Time zone "{name}" is not available on this machine. '
        'Windows has no built-in time zone database, so named zones need the '
        f'tzdata package. After you approve it: {TZDATA_COMMAND}. '
        'System and UTC always work. Nothing was installed automatically.'
    )


def resolve(name: str):
    """The zone for a name, or a readable refusal.

    `system` and `UTC` always work: the system clock is the operating
    system's own zone, and UTC needs no database.
    """
    if name == SYSTEM:
        return SYSTEM
    if name == UTC:
        return timezone.utc
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as error:
        raise TimezoneUnavailable(unavailable_message(name)) from error


def is_gap(moment: datetime) -> bool:
    """True when a wall time does not exist in its own zone.

    A spring-forward day skips an hour. A reminder set inside that hour
    has no real instant to fire at.
    """
    if moment.tzinfo is None:
        return False
    roundtrip = moment.astimezone(timezone.utc).astimezone(moment.tzinfo)
    return roundtrip.replace(tzinfo=None) != moment.replace(tzinfo=None)


def wall_moment(day, clock: str, zone: str = SYSTEM) -> datetime:
    """The instant a wall-clock date and time names, with DST handled.

    A time inside a spring-forward gap rolls forward past the transition,
    so it fires once and never twice. An ambiguous autumn time takes the
    first of its two instants.
    """
    naive = datetime.combine(day, datetime.strptime(clock, '%H:%M').time())
    if zone == SYSTEM:
        local = naive.astimezone()
    elif zone == UTC:
        local = naive.replace(tzinfo=timezone.utc)
    else:
        local = naive.replace(tzinfo=resolve(zone), fold=0)
    if is_gap(local):
        local = local.astimezone(timezone.utc).astimezone(local.tzinfo)
    return local


def describe(name: str) -> str:
    """One line about a zone, for the panel and the preflight report."""
    if name == SYSTEM:
        return "The operating system's own time zone."
    if name == UTC:
        return 'UTC. Always available.'
    try:
        zone = resolve(name)
    except TimezoneUnavailable as error:
        return str(error)
    return f'{name} is available on this machine.'


def status() -> dict:
    """What this machine can do with time zones, in plain facts."""
    zones = usable_zones()
    return {
        'system_timezone': datetime.now().astimezone().tzname(),
        'system_utc_offset': datetime.now().astimezone().strftime('%z'),
        'zone_database_available': zone_database_available(),
        'tzdata_package_installed': tzdata_installed(),
        'named_zone_count': len(zones),
        'always_available': [SYSTEM, UTC],
        'probe_zones': {name: name in zones for name in PROBE_ZONES},
        'install_command_for_owner': TZDATA_COMMAND,
        'installation_performed_by_this_tool': False,
    }


__all__ = ['PROBE_ZONES', 'SYSTEM', 'TZDATA_COMMAND', 'TimezoneUnavailable', 'UTC',
           'describe', 'is_gap', 'resolve', 'status', 'tzdata_installed',
           'usable_zones', 'wall_moment', 'zone_database_available']
