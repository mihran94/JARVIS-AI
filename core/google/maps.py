"""Google Maps, and the owner's own limit on what it may cost.

WHAT THIS IS
    The one place that calls a billable Google API. It does three things
    that the plain API call cannot do by itself:

    * it takes the key out of the operating system's credential store, so
      the key is never written to the ordinary store, to a log or to a
      receipt;
    * it keeps to the daily call limit the owner approved, and says so
      when the limit has been reached — a refused call costs nothing,
      because it is never made;
    * it counts what was spent, so the number in the panel is the real
      one.

WHAT IT DOES NOT DO
    * It does not raise the owner's Google limits. It only stays inside
      the limit the owner approved.
    * It does not guess. Without a key, or without the limit, the travel
      time is not known and the tree says so.
"""
from __future__ import annotations

from core.google.accounts import GoogleAccountError, GoogleService
from core.google.services import GoogleServiceError, GoogleServices
from core.google.usage import DailyLimit


class MapsController:
    """The billable Google calls, inside the owner's own limit."""

    def __init__(self, services: GoogleServices, accounts, store, *, vault=None,
                 now=None):
        self.services = services
        self.accounts = accounts
        self.store = store
        self._vault = vault
        self._now = now
        self.limit = DailyLimit(store, now=now)

    # -- the key -------------------------------------------------------------

    def _credential_store(self):
        if self._vault is None:
            from security.vault import Vault

            self._vault = Vault()
        return self._vault

    def api_key(self) -> str:
        """The owner's Maps key, from the credential store."""
        from core.google.client_setup import maps_key

        return maps_key(self._credential_store())

    def has_key(self) -> bool:
        return bool(self.api_key())

    def set_key(self, key: str) -> bool:
        """Keep the Maps key in the credential store, and nowhere else."""
        from core.google.client_setup import save_maps_key

        save_maps_key(self._credential_store(), key)
        return self.has_key()

    # -- the limit -----------------------------------------------------------

    def daily_cap(self) -> int:
        """The number of billable calls the owner allows in one day."""
        return self.limit.cap()

    def set_daily_cap(self, value: int) -> int:
        """Set the daily limit, and say what it is now."""
        return self.limit.set_cap(value)

    def used_today(self) -> int:
        """How many billable calls have been made today."""
        return self.limit.used()

    # -- the calls -----------------------------------------------------------

    def travel_time(self, *, origin: str, destination: str, mode: str = 'driving', traffic: bool = False) -> dict:
        """How long the way takes, inside the owner's own limit.

        Without a key, or with the daily limit reached, nothing is sent
        to Google and the reason is returned in the error.
        """
        key = self.api_key()
        if not key:
            raise GoogleServiceError(
                'No Google Maps key is configured, so the travel time cannot be '
                'estimated. The owner has to add one, or approve the route '
                'without an estimate.')
        if not self.limit.reserve():
            raise GoogleServiceError(
                f'The daily limit of {self.daily_cap()} Google Maps calls has been '
                'reached for today, so no route was asked for.')
        # The call is counted before it is made: Google charges for the
        # request whether or not it answered with a route.
        return self.services.travel_time(origin=origin, destination=destination,
                                         mode=mode, api_key=key, **({'traffic':True} if traffic else {}))

    def geocode(self, address: str) -> dict:
        """What a place is, in the owner's own limit."""
        key = self.api_key()
        if not key:
            raise GoogleServiceError(
                'No Google Maps key is configured, so the place cannot be looked '
                'up.')
        if not self.limit.reserve():
            raise GoogleServiceError(
                f'The daily limit of {self.daily_cap()} Google Maps calls has been '
                'reached for today, so no place was looked up.')
        # The call is counted before it is made: Google charges for the
        # request whether or not it answered with a place.
        return self.services.geocode(address, api_key=key)


__all__ = ['MapsController']
