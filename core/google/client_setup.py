"""The owner's own Google Cloud client, and where its two halves live.

WHAT THIS IS
    The OAuth client the owner creates in the Google Cloud console has
    two halves: a **client id**, which is not a secret — it appears in
    the address bar of the browser — and a **client secret**, which is.

WHERE THEY GO
    * The client id goes in the ordinary store, under
      ``google:client_id``.
    * The client secret goes in the operating system's credential store,
      under ``google:client-secret``, and nowhere else.
    * The Maps key goes in the credential store too, under
      ``google:maps-key``.

WHAT IS NEVER DONE
    * A secret is never written to the ordinary store, never logged and
      never put in a receipt.
    * A client id is never invented. An empty client id means "not set
      up yet", and the tree says exactly that instead of failing later
      with a confusing error.
"""
from __future__ import annotations

#: The client id, in the ordinary store. It is not a secret.
CLIENT_ID_KEY = 'google:client_id'

#: The client secret, in the operating system's credential store.
CLIENT_SECRET_KEY = 'google:client-secret'

#: The Google Maps API key, in the operating system's credential store.
MAPS_KEY = 'google:maps-key'


def client_id(store) -> str:
    """The client id the owner configured, or an empty string."""
    value = store.get(CLIENT_ID_KEY, '') if store is not None else ''
    return value.strip() if isinstance(value, str) else ''


def client_secret(vault) -> str:
    """The client secret, from the credential store, or an empty string."""
    if vault is None:
        return ''
    try:
        value = vault.get(CLIENT_SECRET_KEY)
    except Exception:
        return ''
    return value.strip() if isinstance(value, str) else ''


def maps_key(vault) -> str:
    """The Maps key, from the credential store, or an empty string."""
    if vault is None:
        return ''
    try:
        value = vault.get(MAPS_KEY)
    except Exception:
        return ''
    return value.strip() if isinstance(value, str) else ''


def save_client(store, vault, client: str, secret: str = '') -> None:
    """Keep the client id, and the secret in the credential store.

    An empty client id clears the setting: the owner can undo it.
    The secret is only written when it is not empty, so that a client
    id can be saved before the secret has been copied.
    """
    client = (client or '').strip()
    if store is not None:
        store.set(CLIENT_ID_KEY, client)
    if secret and vault is not None:
        vault.put(CLIENT_SECRET_KEY, secret.strip())


def clear_client(store, vault) -> None:
    """Forget the client id and the secret."""
    if store is not None:
        store.set(CLIENT_ID_KEY, '')
    if vault is not None:
        try:
            vault.delete(CLIENT_SECRET_KEY)
        except Exception:
            pass


def save_maps_key(vault, key: str) -> None:
    """Keep the Maps key in the credential store, and nowhere else.

    An empty key clears it: the owner can undo it.
    """
    key = (key or '').strip()
    if vault is None:
        return
    if not key:
        try:
            vault.delete(MAPS_KEY)
        except Exception:
            pass
        return
    vault.put(MAPS_KEY, key)


def is_configured(store) -> bool:
    """Whether a client id has been put in."""
    return bool(client_id(store))


def describe(store, vault) -> dict:
    """What is set up, without ever carrying the secret itself."""
    identifier = client_id(store)
    return {
        'client_id': identifier,
        'configured': bool(identifier),
        'has_secret': bool(client_secret(vault)),
        'has_maps_key': bool(maps_key(vault)),
    }


__all__ = ['CLIENT_ID_KEY', 'CLIENT_SECRET_KEY', 'MAPS_KEY', 'clear_client',
           'client_id', 'client_secret', 'describe', 'is_configured', 'maps_key',
           'save_client', 'save_maps_key']