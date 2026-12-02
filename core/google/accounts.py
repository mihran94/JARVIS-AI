"""The Google account connection: one service at a time, on the owner's word.

WHAT THIS IS
    A connection to the owner's own Google account, made with the official
    OAuth flow for a desktop application (PKCE with S256 and a loopback
    redirect), so that JARVIS can read — and, only where the owner has
    said so, change — Calendar, Tasks, Gmail, Contacts, Drive, Docs,
    Sheets and Meet.

WHAT THIS IS NOT
    * It never asks for, reads or stores a password. The owner signs in at
      Google, in Google's own window, and only Google's authorization code
      comes back.
    * It never takes a scope the owner did not ask for. Every service is
      granted on its own, one at a time, and a service that has not been
      granted refuses to run.
    * It never keeps a secret in the ordinary store or in a log. The
      tokens live in the operating system's credential store, and nothing
      here writes them anywhere else.
    * It never assumes that an installed application may take a new scope
      silently. A scope that is not already granted needs the owner to
      consent again.

THE SCOPES
    Each service asks for the least it can do its job with. Calendar is
    read-only unless the owner grants the write scope; the same is true
    of Gmail, Tasks, Contacts and Drive.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
import secrets
import time
from urllib.parse import urlencode

#: Where Google sends the authorization code back. The loopback address
#: belongs to the machine, and the port is chosen at random.
LOOPBACK_REDIRECT = 'http://127.0.0.1:{port}/oauth2/callback'

#: Google's authorization endpoint and its token endpoint.
AUTHORIZE_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
REVOKE_URL = 'https://oauth2.googleapis.com/revoke'

#: How long an authorization request may sit unfinished.
STATE_SECONDS = 600


class GoogleService(str, Enum):
    """The services the owner may connect, one by one."""

    CALENDAR = 'calendar'
    TASKS = 'tasks'
    GMAIL = 'gmail'
    CONTACTS = 'contacts'
    DRIVE = 'drive'
    DOCS = 'docs'
    SHEETS = 'sheets'
    MEET = 'meet'
    MAPS = 'maps'

    def label(self) -> str:
        return {
            'calendar': 'Google Calendar',
            'tasks': 'Google Tasks',
            'gmail': 'Gmail',
            'contacts': 'Google Contacts',
            'drive': 'Google Drive',
            'docs': 'Google Docs',
            'sheets': 'Google Sheets',
            'meet': 'Google Meet',
            'maps': 'Google Maps',
        }[self.value]


#: The scope each service needs, and the extra scope it needs to change
#: anything rather than only read.
READ_SCOPES = {
    GoogleService.CALENDAR: 'https://www.googleapis.com/auth/calendar.readonly',
    GoogleService.TASKS: 'https://www.googleapis.com/auth/tasks.readonly',
    GoogleService.GMAIL: 'https://www.googleapis.com/auth/gmail.readonly',
    GoogleService.CONTACTS: 'https://www.googleapis.com/auth/contacts.readonly',
    GoogleService.DRIVE: 'https://www.googleapis.com/auth/drive.readonly',
    GoogleService.DOCS: 'https://www.googleapis.com/auth/documents.readonly',
    GoogleService.SHEETS: 'https://www.googleapis.com/auth/spreadsheets.readonly',
    GoogleService.MEET: 'https://www.googleapis.com/auth/meetings.space.readonly',
    GoogleService.MAPS: 'https://www.googleapis.com/auth/maps-geolocation.readonly',
}

WRITE_SCOPES = {
    GoogleService.CALENDAR: 'https://www.googleapis.com/auth/calendar',
    GoogleService.TASKS: 'https://www.googleapis.com/auth/tasks',
    GoogleService.GMAIL: 'https://www.googleapis.com/auth/gmail.send',
    GoogleService.CONTACTS: 'https://www.googleapis.com/auth/contacts',
    GoogleService.DRIVE: 'https://www.googleapis.com/auth/drive',
    GoogleService.DOCS: 'https://www.googleapis.com/auth/documents',
    GoogleService.SHEETS: 'https://www.googleapis.com/auth/spreadsheets',
}


class GoogleAccountError(RuntimeError):
    """The account connection could not do what was asked."""


def requested_scopes(service: GoogleService, *, write: bool = False) -> tuple:
    """The scopes one service needs, and nothing more.

    Reading is the default. The extra scope that allows changes is only
    asked for when the owner has chosen it, and never for a service that
    has no extra scope to give.
    """
    read = READ_SCOPES.get(service, '')
    if not write:
        return (read,) if read else ()
    extra = WRITE_SCOPES.get(service, '')
    if read and extra:
        return (read, extra)
    return (read,) if read else ()


@dataclass
class Authorization:
    """One authorization request that is waiting for the owner."""

    service: GoogleService
    state: str
    verifier: str
    redirect_uri: str
    port: int
    created_at: float
    scopes: tuple = ()
    write: bool = False


@dataclass
class GoogleAccount:
    """What is granted, and for which services."""

    email: str = ''
    services: dict = field(default_factory=dict)
    granted_at: float = 0.0

    def has(self, service: GoogleService, *, write: bool = False) -> bool:
        """Whether the owner granted this service (and the write scope)."""
        entry = self.services.get(service.value)
        if not entry:
            return False
        return bool(entry.get('write')) if write else True

    def as_dict(self) -> dict:
        return {
            'email': self.email,
            'services': {name: dict(entry) for name, entry in self.services.items()},
            'granted_at': self.granted_at,
        }


class GoogleAccounts:
    """The owner's Google account, service by service.

    The tokens live in the operating system's credential store. Nothing is
    written to the ordinary store and nothing is logged.
    """

    VAULT_PREFIX = 'google-account:'
    ACCOUNT_KEY = 'google:account'

    def __init__(self, store, vault=None, *, client_id: str = '',
                 client_secret: str = '', now=None):
        self.store = store
        self._credential_store = vault
        # The client id is not a secret, so it lives in the ordinary store
        # and is read from there when it is not given. The secret lives in
        # the operating system's credential store, and is read from there
        # only when it is needed.
        self.client_id = (client_id or '').strip() or self._stored_client_id()
        self.client_secret = (client_secret or '').strip()
        self._now = now or time.time
        self.pending: dict = {}

    def _stored_client_id(self) -> str:
        from core.google.client_setup import client_id as stored_client_id

        return stored_client_id(self.store)

    def configured(self) -> bool:
        """Whether the owner has put their own client id in."""
        return bool(self.client_id)

    def describe(self) -> dict:
        """What is set up, without carrying the secret itself."""
        from core.google.client_setup import describe as describe_client

        return describe_client(self.store, self._credential_store)

    def set_client(self, client_id: str, secret: str = '') -> dict:
        """Keep the owner's own client id, and the secret in the vault.

        The client id goes in the ordinary store; the secret goes in the
        operating system's credential store, and nowhere else.
        """
        from core.google.client_setup import save_client

        save_client(self.store, self._vault(), client_id, secret)
        self.client_id = (client_id or '').strip()
        if secret:
            self.client_secret = secret.strip()
        return self.describe()

    def stored_secret(self) -> str:
        """The client secret, from the credential store, or nothing."""
        if self.client_secret:
            return self.client_secret
        from core.google.client_setup import client_secret as stored_secret

        return stored_secret(self._vault())

    # -- the credential store ------------------------------------------------

    def _vault_key(self, name: str) -> str:
        return f'{self.VAULT_PREFIX}{name}'

    def _vault(self):
        """The operating system's credential store."""
        if self._credential_store is None:
            from security.vault import Vault

            self._credential_store = Vault()
        return self._credential_store

    def _write_token(self, name: str, payload: dict) -> None:
        """Keep the token in the credential store, and nowhere else."""
        self._vault().put(self._vault_key(name), json.dumps(payload))

    def _read_token(self, name: str) -> dict:
        raw = self._vault().get(self._vault_key(name))
        if not raw:
            return {}
        try:
            value = json.loads(raw)
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}

    def _delete_token(self, name: str) -> None:
        self._vault().delete(self._vault_key(name))

    # -- what is connected --------------------------------------------------

    def account(self) -> GoogleAccount:
        """What the owner has connected, from the ordinary store."""
        stored = self.store.get(self.ACCOUNT_KEY, {}) or {}
        services = stored.get('services', {}) if isinstance(stored, dict) else {}
        return GoogleAccount(email=stored.get('email', '') if isinstance(stored, dict) else '',
                             services=services if isinstance(services, dict) else {},
                             granted_at=stored.get('granted_at', 0.0)
                             if isinstance(stored, dict) else 0.0)

    def connected(self, service: GoogleService) -> bool:
        """Whether the owner has connected this service."""
        return self.account().has(service)

    def connected_services(self) -> list:
        """The services the owner has connected, in a stable order."""
        account = self.account()
        return [service for service in GoogleService
                if account.services.get(service.value)]

    def token(self, service: GoogleService) -> dict:
        """The stored token for a service, or nothing."""
        if not self.connected(service):
            return {}
        return self._read_token(service.value)

    def access_token(self, service: GoogleService) -> str:
        """The access token for a service, or an empty string."""
        return self.token(service).get('access_token', '')

    # -- the authorization ---------------------------------------------------

    def scopes_for(self, service: GoogleService, *, write: bool = False) -> tuple:
        """The scopes this connection needs, and nothing more."""
        return requested_scopes(service, write=write)

    def _verifier(self) -> tuple:
        verifier = secrets.token_urlsafe(64)
        challenge = hashlib.sha256(verifier.encode('ascii')).digest()
        import base64

        return verifier, base64.urlsafe_b64encode(challenge).rstrip(b'=').decode('ascii')

    def begin(self, service: GoogleService, *, write: bool = False,
              port: int = 0) -> Authorization:
        """Start one authorization, and return where the owner is to go.

        Only one service is asked for at a time, and only the scope that
        service needs is asked for.
        """
        # An authorization that is too old to be finished is not
             # waited for any more: it is dropped, so that the owner can
             # start again.
        self.drop_expired()
        if not self.client_id:
            raise GoogleAccountError(
                'The Google client id is not configured. The owner has to put '
                'their own OAuth client id in the settings first.')
        if self.pending:
            waiting = next(iter(self.pending.values()))
            raise GoogleAccountError(
                f'{waiting.service.label()} is already waiting for the owner to sign in. '
                'Finish that one first.')
        scopes = self.scopes_for(service, write=write)
        if not scopes:
            raise GoogleAccountError(f'{service.label()} needs no permission.')
        verifier, challenge = self._verifier()
        port = port or (49152 + secrets.randbelow(16000))
        redirect = LOOPBACK_REDIRECT.format(port=port)
        state = secrets.token_urlsafe(24)
        request = Authorization(service=service, state=state, verifier=verifier,
                                redirect_uri=redirect, port=port,
                                created_at=self._now(), scopes=scopes, write=write)
        self.pending[state] = request
        return request

    def authorization_url(self, request: Authorization) -> str:
        """The Google page where the owner signs in and says yes."""
        _, challenge = self._verifier_from(request.verifier)
        params = {
            'client_id': self.client_id,
            'response_type': 'code',
            'redirect_uri': request.redirect_uri,
            'scope': ' '.join(request.scopes),
            'access_type': 'offline',
            'prompt': 'consent',
            'include_granted_scopes': 'true',
            'state': request.state,
            'code_challenge': challenge,
            'code_challenge_method': 'S256',
        }
        return f'{AUTHORIZE_URL}?{urlencode(params)}'

    @staticmethod
    def _verifier_from(verifier: str) -> tuple:
        import base64

        challenge = hashlib.sha256(verifier.encode('ascii')).digest()
        return verifier, base64.urlsafe_b64encode(challenge).rstrip(b'=').decode('ascii')

    def drop_expired(self) -> int:
        """Forget the authorizations that can no longer be finished.

        An authorization is given ten minutes. After that the callback
        would be refused anyway, so it is dropped, and another one may
        be started straight away.
        """
        now = self._now()
        expired = [state for state, request in self.pending.items()
                   if now - request.created_at > STATE_SECONDS]
        for state in expired:
            self.pending.pop(state, None)
        return len(expired)

    def cancel(self, state: str) -> bool:
        """Give up on one authorization.

        The owner may change their mind at any point before the
        callback arrives. After this, another service may be connected
        straight away.
        """
        return self.pending.pop(state or '', None) is not None

    def take_state(self, state: str) -> Authorization:
        """The authorization a callback belongs to.

        The state has to match, and it has to be one that is still
        waiting: a callback that arrives late, or that was never asked
        for, is refused.
        """
        request = self.pending.get(state or '')
        if request is None:
            raise GoogleAccountError('That Google sign-in does not match a waiting request.')
        if self._now() - request.created_at > STATE_SECONDS:
            self.pending.pop(state, None)
            raise GoogleAccountError('That Google sign-in took too long. Start it again.')
        return request

    def finish(self, state: str, code: str, *, token_exchange=None) -> GoogleAccount:
        """Complete an authorization and keep the token.

        ``token_exchange`` is the function that trades the code for the
        token; it is a parameter so that the rule can be tested without
        Google, and so that the real one is the only path that reaches
        the network.
        """
        request = self.take_state(state)
        if not code:
            raise GoogleAccountError('Google did not return an authorization code.')
        exchange = token_exchange or self.exchange_code
        payload = exchange(request, code)
        token = payload.get('access_token', '')
        if not token:
            raise GoogleAccountError('Google did not return an access token.')
        self._write_token(request.service.value, {
            'access_token': token,
            'refresh_token': payload.get('refresh_token', ''),
            'scope': payload.get('scope', ' '.join(request.scopes)),
            'expires_at': self._now() + float(payload.get('expires_in', 3600) or 3600),
            'write': request.write,
        })
        account = self.account()
        entry = account.services.get(request.service.value, {})
        entry.update({'write': request.write, 'granted_at': self._now(),
                      'scopes': list(request.scopes)})
        account.services[request.service.value] = entry
        account.granted_at = account.granted_at or self._now()
        self.store.set(self.ACCOUNT_KEY, account.as_dict())
        self.pending.pop(state, None)
        return account

    def exchange_code(self, request: Authorization, code: str) -> dict:
        """Trade the authorization code for the token, at Google."""
        import httpx

        secret = self.stored_secret()
        data = {
            'client_id': self.client_id,
            'code': code,
            'code_verifier': request.verifier,
            'grant_type': 'authorization_code',
            'redirect_uri': request.redirect_uri,
        }
        if secret:
            data['client_secret'] = secret
        with httpx.Client(timeout=30, trust_env=False) as client:
            response = client.post(TOKEN_URL, data=data,
                                   headers={'Content-Type': 'application/x-www-form-urlencoded'})
        if response.status_code != 200:
            raise GoogleAccountError('Google did not accept the authorization code.')
        try:
            payload = response.json()
        except ValueError:
            raise GoogleAccountError('Google did not return a readable token.') from None
        return payload if isinstance(payload, dict) else {}

    # -- the boundary -------------------------------------------------------

    def require(self, service: GoogleService, *, write: bool = False) -> str:
        """The access token for a service, or a refusal.

        Nothing runs against a service the owner has not connected, and
        nothing writes with a read-only connection.
        """
        account = self.account()
        if not account.has(service, write=write):
            if write and account.has(service):
                raise GoogleAccountError(
                    f'{service.label()} is connected for reading only. The owner has to '
                    'allow changes for it before anything is written.')
            raise GoogleAccountError(
                f'{service.label()} is not connected. The owner has to connect it first.')
        token = self.access_token(service)
        if not token:
            raise GoogleAccountError(
                f'The {service.label()} connection has no token. Connect it again.')
        return token

    def revoke(self, service: GoogleService, *, token_request=None) -> bool:
        """Disconnect one service and throw its token away."""
        token = self.access_token(service)
        if token:
            request = token_request or self._revoke_at_google
            try:
                request(service, token)
            except Exception:
                # The local token is dropped even when Google is not
                # reachable: a service that cannot be reached is not
                # connected on this machine either.
                pass
        self._delete_token(service.value)
        account = self.account()
        account.services.pop(service.value, None)
        self.store.set(self.ACCOUNT_KEY, account.as_dict())
        return True

    def _revoke_at_google(self, service: GoogleService, token: str) -> None:
        import httpx

        with httpx.Client(timeout=20, trust_env=False) as client:
            client.post(REVOKE_URL, data={'token': token})

    def disconnect_all(self) -> list:
        """Disconnect every service."""
        names = [service for service in self.connected_services()]
        for service in names:
            self.revoke(service)
        return names


__all__ = ['AUTHORIZE_URL', 'Authorization', 'GoogleAccount', 'GoogleAccountError',
           'GoogleAccounts', 'GoogleService', 'LOOPBACK_REDIRECT', 'READ_SCOPES',
           'REVOKE_URL', 'STATE_SECONDS', 'TOKEN_URL', 'WRITE_SCOPES',
           'requested_scopes']
