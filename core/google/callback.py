"""Where Google sends the owner back after they have said yes.

WHAT THIS IS
    A tiny HTTP server on the loopback address (127.0.0.1), on a port
    chosen at random, that waits for exactly one request: the redirect
    Google makes after the owner has signed in and allowed a service.
    It takes the authorization code out of that request and hands it to
    the account connection, in memory.

WHAT IT IS NOT
    * It is not reachable from the network: it binds to 127.0.0.1 only.
    * It is not a general web server: it answers one path, once, and then
      it stops.
    * It never writes the code anywhere. The code is not logged, not
      stored and not put in a URL that is shown again.

WHAT IT REFUSES
    * A request for any other path.
    * A second request: the first one is the only one that counts.

The state is not checked here. The state belongs to the authorization
that is waiting, and the account connection checks it, because only it
knows which authorization a callback belongs to.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
from urllib.parse import parse_qs, urlparse

#: The path Google is asked to send the owner back to.
CALLBACK_PATH = '/oauth2/callback'

#: How long the callback waits, in seconds.
DEFAULT_TIMEOUT = 600

#: The page the owner sees in the browser when the callback arrives.
THANK_YOU_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>JARVIS</title></head>
<body style="font-family:system-ui;background:#0b0f14;color:#d7e3f4;padding:3rem">
<h1 style="font-size:1.4rem">%(title)s</h1>
<p>You can close this tab and go back to JARVIS.</p>
</body></html>"""


class CallbackError(RuntimeError):
    """The callback could not be used."""


class LoopbackCallback:
    """The one request that completes an authorization."""

    def __init__(self, *, path: str = CALLBACK_PATH, port: int = 0,
                 timeout: float = DEFAULT_TIMEOUT, title: str = 'JARVIS is connected.'):
        self.path = path
        self.timeout = timeout
        self.title = title
        self._requested_port = port
        self.port = port
        self._server = None
        self._thread = None
        self._done = threading.Event()
        self._lock = threading.Lock()
        self.code = ''
        self.state = ''
        self.error = ''

    # -- the server ----------------------------------------------------------

    def start(self) -> int:
        """Start listening, and return the port."""
        if self._server is not None:
            return self.port
        callback = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                # Nothing is logged: the request carries the code.
                pass

            def do_GET(self):  # noqa: N802 - the name is the standard's
                callback.handle(self)

        self._server = HTTPServer(('127.0.0.1', self._requested_port), Handler)
        self.port = self._server.server_address[1]
        self._server.timeout = 0.25
        self._thread = threading.Thread(target=self._serve, name='google-oauth-callback',
                                        daemon=True)
        self._thread.start()
        return self.port

    def _serve(self):
        while not self._done.is_set():
            try:
                self._server.handle_request()
            except Exception:
                break

    def handle(self, handler) -> None:
        """Take the code out of the request, once."""
        parsed = urlparse(handler.path)
        if parsed.path != self.path:
            handler.send_response(404)
            handler.end_headers()
            handler.wfile.write(b'Not found')
            return
        with self._lock:
            if self._done.is_set():
                already = True
            else:
                already = False
                query = parse_qs(parsed.query)
                self.code = (query.get('code') or [''])[0]
                self.state = (query.get('state') or [''])[0]
                self.error = (query.get('error') or [''])[0]
                self._done.set()
        body = THANK_YOU_PAGE % {'title': self.title if not already else 'Already done.'}
        payload = body.encode('utf-8')
        handler.send_response(200)
        handler.send_header('Content-Type', 'text/html; charset=utf-8')
        handler.send_header('Content-Length', str(len(payload)))
        handler.end_headers()
        handler.wfile.write(payload)

    # -- the waiting ---------------------------------------------------------

    @property
    def done(self) -> bool:
        """Whether the callback has arrived."""
        return self._done.is_set()

    def wait(self, timeout: float = None) -> bool:
        """Wait for the callback. True when the code arrived."""
        limit = self.timeout if timeout is None else timeout
        return self._done.wait(limit)

    def result(self) -> dict:
        """What the callback carried."""
        return {'code': self.code, 'state': self.state, 'error': self.error}

    def stop(self) -> None:
        """Stop listening, and let the port go."""
        self._done.set()
        server, self._server = self._server, None
        if server is not None:
            try:
                server.server_close()
            except Exception:
                pass
        thread, self._thread = self._thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_exc):
        self.stop()
        return False


__all__ = ['CALLBACK_PATH', 'DEFAULT_TIMEOUT', 'CallbackError', 'LoopbackCallback']