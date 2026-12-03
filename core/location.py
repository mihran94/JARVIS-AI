"""Where the owner is, and how sure of it we are.

WHAT THIS IS
    One place that answers "where is the owner", and says **how** it
    knows. Four things are kept apart, because they are not the same
    answer:

    ``phone``        the owner's own phone answered, through the paired
                     bridge, with the accuracy the phone reported
    ``pc``           this computer's own location service — the room the
                     computer is in, which is *not* the owner
    ``stale``        a reading that was true, but is older than the
                     freshness budget
    ``approximate``  the city guessed from the public network address,
                     which is nobody's exact place

WHAT THIS IS NOT
    * It never tracks the owner in the background without their say so.
      A phone reading is asked for, once, and is kept with the time it
      was taken.
    * It never presents the computer's location as the owner's, and never
      presents an IP guess as a place.
    * It never keeps a reading after the permission is taken away.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import time

#: The key the owner's permission is kept under.
PERMISSION_KEY = 'location:permission'

#: How long a reading is still worth answering with.
DEFAULT_FRESHNESS_SECONDS = 600

#: How old a reading has to be before it is called stale.
STALE_SECONDS = 120


class LocationError(RuntimeError):
    """The location could not be given, and the reason is known."""


class LocationSource(str, Enum):
    """Where a reading came from."""
    PHONE = 'phone'
    PC = 'pc'
    STALE = 'stale'
    APPROXIMATE = 'approximate'

    def label(self) -> str:
        return {
            'phone': 'your phone',
            'pc': 'this computer',
            'stale': 'an older reading',
            'approximate': 'the network address',
        }[self.value]

    def is_precise(self) -> bool:
        """Whether this source knows a real place rather than an area."""
        return self.value in ('phone', 'pc')


@dataclass
class Location:
    """One reading, with everything that makes it believable."""

    latitude: float
    longitude: float
    source: LocationSource
    captured_at: float = 0.0
    accuracy: float = 0.0
    label: str = ''
    device: str = ''
    note: str = ''

    def age(self, now: float) -> float:
        """How old the reading is, in seconds."""
        return max(0.0, now - self.captured_at)

    def is_stale(self, now: float, *, stale_seconds: int = STALE_SECONDS) -> bool:
        """Whether the reading is too old to answer with."""
        return self.age(now) > stale_seconds

    def as_dict(self) -> dict:
        return {
            'latitude': self.latitude,
            'longitude': self.longitude,
            'source': self.source.value,
            'captured_at': self.captured_at,
            'accuracy': self.accuracy,
            'label': self.label,
            'device': self.device,
            'note': self.note,
        }


class LocationPermission:
    """Whether the owner has allowed the location, and when they did."""

    def __init__(self, store):
        self.store = store

    def allowed(self) -> bool:
        return bool(self.store.get(PERMISSION_KEY, False))

    def allow(self) -> None:
        self.store.set(PERMISSION_KEY, True)

    def revoke(self) -> None:
        """Take the permission away, and everything read under it."""
        self.store.set(PERMISSION_KEY, False)
        self.store.set('location:last', {})

    def source_allowed(self, source: LocationSource) -> bool:
        """Whether this source may be used at all.

        The IP guess needs no permission of its own — it is nobody's
        exact place — but it is never given in place of a real one.
        """
        if source is LocationSource.APPROXIMATE:
            return True
        return self.allowed()


class LocationService:
    """The readings, and the rule about which one may be used."""

    LAST_KEY = 'location:last'

    def __init__(self, store, *, now=None, permission=None):
        self.store = store
        self._now = now or time.time
        self.permission = permission or LocationPermission(store)

    # -- the readings -------------------------------------------------------

    def last(self) -> Location:
        """The reading that was taken last, or nothing."""
        stored = self.store.get(self.LAST_KEY, {}) or {}
        if not isinstance(stored, dict) or 'latitude' not in stored:
            return None
        try:
            return Location(
                latitude=float(stored['latitude']),
                longitude=float(stored['longitude']),
                source=LocationSource(stored.get('source', 'phone')),
                captured_at=float(stored.get('captured_at', 0.0)),
                accuracy=float(stored.get('accuracy', 0.0)),
                label=stored.get('label', ''),
                device=stored.get('device', ''),
                note=stored.get('note', ''),
            )
        except (TypeError, ValueError):
            return None

    def remember(self, location: Location) -> Location:
        """Keep a reading, with the time it was taken."""
        self.store.set(self.LAST_KEY, location.as_dict())
        return location

    def forget(self) -> None:
        """Throw the last reading away."""
        self.store.set(self.LAST_KEY, {})

    # -- the sources --------------------------------------------------------

    def from_phone(self, payload: dict) -> Location:
        """A reading the owner's phone answered with.

        The bridge brings the answer over the authenticated channel; the
        accuracy and the time come from the phone itself.
        """
        if not isinstance(payload, dict):
            raise ValueError('The phone did not answer with a location.')
        try:
            latitude = float(payload['latitude'])
            longitude = float(payload['longitude'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('The phone did not answer with a location.') from None
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError('The phone answered with a position that is not on the map.')
        accuracy = float(payload.get('accuracy', 0.0) or 0.0)
        return Location(
            latitude=latitude, longitude=longitude,
            source=LocationSource.PHONE,
            captured_at=float(payload.get('captured_at', self._now()) or self._now()),
            accuracy=accuracy,
            label=str(payload.get('label', ''))[:120],
            device=str(payload.get('device', 'phone'))[:60],
            note='answered by the phone on request',
        )

    def from_pc(self, payload: dict) -> Location:
        """This computer's own reading.

        It is the room the computer is in. It is never presented as the
        owner's own position.
        """
        if not isinstance(payload, dict):
            raise ValueError('The computer did not answer with a location.')
        try:
            latitude = float(payload['latitude'])
            longitude = float(payload['longitude'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('The computer did not answer with a location.') from None
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError('The computer answered with a position that is not on the map.')
        return Location(
            latitude=latitude, longitude=longitude,
            source=LocationSource.PC,
            captured_at=float(payload.get('captured_at', self._now()) or self._now()),
            accuracy=float(payload.get('accuracy', 0.0) or 0.0),
            label=str(payload.get('label', ''))[:120],
            device=str(payload.get('device', 'this computer'))[:60],
            note="this computer's own place, not necessarily the owner's",
        )

    def approximate_from_ip(self, city: str, latitude: float, longitude: float) -> Location:
        """The city guessed from the public network address."""
        try:
            latitude = float(latitude)
            longitude = float(longitude)
        except (TypeError, ValueError):
            raise ValueError('The network address did not answer with a place.') from None
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError('The network address did not answer with a place.')
        return Location(latitude=latitude, longitude=longitude,
                        source=LocationSource.APPROXIMATE,
                        captured_at=self._now(), accuracy=0.0,
                        label=str(city or '')[:120], device='network address',
                        note='the area of the network, not the owner\'s place')

    # -- the answer ---------------------------------------------------------

    def current(self, *, phone=None, pc=None, approximate=None,
                stale_seconds: int = STALE_SECONDS) -> Location:
        """The best reading that may be given right now.

        The phone wins, then the computer, then the last reading, and
        the network guess only when there is nothing else — and it says
        that it is the network guess.
        """
        if phone is not None:
            if not self.permission.source_allowed(LocationSource.PHONE):
                raise LocationError('The location permission has been taken away.')
            return self.remember(phone)
        if pc is not None:
            if not self.permission.source_allowed(LocationSource.PC):
                raise LocationError('The location permission has been taken away.')
            return self.remember(pc)
        previous = self.last()
        if previous is not None:
            if previous.is_stale(self._now(), stale_seconds=stale_seconds):
                stale = Location(
                    latitude=previous.latitude, longitude=previous.longitude,
                    source=LocationSource.STALE, captured_at=previous.captured_at,
                    accuracy=previous.accuracy, label=previous.label,
                    device=previous.device,
                    note=f'taken {int(previous.age(self._now()))} seconds ago')
                return stale
            return previous
        if approximate is not None:
            return approximate
        raise LocationError('There is no location to give.')

    def describe(self, location: Location) -> str:
        """The reading as the owner hears it."""
        if location.source is LocationSource.APPROXIMATE:
            where = location.label or 'the area of this network'
            return (f'This is an approximate location — {where}, from the network '
                    'address. It is not your exact place.')
        if location.source is LocationSource.STALE:
            where = location.label or 'the last known place'
            return (f'The last place I have is {where}, and it is old: '
                    f'{int(location.age(self._now()))} seconds ago. Ask your phone again '
                    'for a current answer.')
        if location.source is LocationSource.PC:
            where = location.label or 'where this computer is'
            return (f'This computer is at {where}. That is the computer\'s place, '
                    'not necessarily yours.')
        where = location.label or 'your last known place'
        accuracy = f', accurate to about {int(location.accuracy)} metres' if location.accuracy else ''
        return (f'You are at {where}{accuracy}, from your phone. '
                f'Accuracy is {int(location.accuracy)} metres.' if location.accuracy
                else f'You are at {where}, from your phone.')

    def maps_url(self, location: Location, *, destination=None, travel_mode=None) -> str:
        """A Google Maps link for the reading, or for the way there.

        The URL is a plain link: it opens the owner's own Maps, and it
        carries no key and no secret.
        """
        from urllib.parse import urlencode

        if destination:
            params = {'api': '1', 'destination': destination}
            if travel_mode:
                params['travelmode'] = travel_mode
            return f'https://www.google.com/maps/dir/?{urlencode(params)}'
        params = {'api': '1', 'query': f'{location.latitude},{location.longitude}'}
        return f'https://www.google.com/maps/search/?{urlencode(params)}'


__all__ = ['DEFAULT_FRESHNESS_SECONDS', 'Location', 'LocationError', 'LocationPermission',
           'LocationService', 'LocationSource', 'PERMISSION_KEY', 'STALE_SECONDS']
