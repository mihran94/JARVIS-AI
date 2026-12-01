"""The provider driver, against a real browser and a control server.

WHAT THIS PROVES
    That the driver works: it opens the page the plan named, puts the
    approved prompt in the prompt box, presses send once, reads the answer
    back, refuses a second sending, and stops when the provider asks the
    owner to sign in.

WHAT THIS DOES NOT PROVE
    Anything about Gemini or ChatGPT themselves. The page here is a local
    control server that imitates a provider, so this file says nothing about
    whether the real providers work, and it is never reported as if it did.
    The real-provider acceptance is the checklist in
    ``docs/BROWSER_AGENT_PROVIDER_WORKFLOW.md``.

The browser part runs only where a real Chromium or Chrome can start.
"""
import asyncio
import http.server
import ssl
import subprocess
import tempfile
import threading

import pytest

from automation.browser import BrowserSession, BrowserTaskError
from automation.provider_session import ProviderBoundaryError, ProviderSession

_BROWSER_PROBE = None
_BROWSER_REASON = ('A real browser is required for this test: Chromium or '
                   'Chrome has to be installed and able to start on this '
                   'machine.')


def _browser_can_start():
    global _BROWSER_PROBE
    if _BROWSER_PROBE is None:
        _BROWSER_PROBE = _probe_browser_start()
    return _BROWSER_PROBE


def _probe_browser_start():
    from automation import browser
    if not browser.browser_available():
        return False
    try:
        from playwright.async_api import async_playwright
    except Exception:
        return False

    async def probe():
        driver = None
        try:
            driver = await async_playwright().start()
            context = await driver.chromium.launch_persistent_context(
                tempfile.mkdtemp(prefix='jarvis-provider-probe-'),
                headless=True, accept_downloads=False, timeout=45000,
                **browser.system_browser())
            await context.close()
            return True
        except Exception:
            return False
        finally:
            if driver is not None:
                try:
                    await driver.stop()
                except Exception:
                    pass

    try:
        return asyncio.run(probe())
    except Exception:
        return False


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Control provider</title></head>
<body>
  <div id="log"></div>
  <div role="textbox" contenteditable="true" aria-label="Ask anything"></div>
  <button aria-label="Send message" onclick="send()">Send</button>
  <message-content id="answer"></message-content>
  <script>
    function send() {
      var box = document.querySelector('[role="textbox"]');
      var log = document.getElementById('log');
      log.textContent = log.textContent + '|sent:' + box.innerText;
      window.__sent = (window.__sent || 0) + 1;
      setTimeout(function () {
        document.getElementById('answer').textContent = 'The answer is 391.';
      }, 300);
    }
  </script>
</body></html>
"""

SIGN_IN_PAGE = """<!doctype html>
<html><body>
  <h1>Sign in</h1>
  <input type="password" aria-label="Password">
</body></html>
"""


def _https_server(tmp_path):
    """A local HTTPS server that imitates a provider page."""
    from remote.certificate import find_openssl

    certificate = tmp_path / 'cert.pem'
    key = tmp_path / 'key.pem'
    openssl = find_openssl()
    if not openssl:
        pytest.skip('OpenSSL is not on this machine, so the control server cannot '
                    'be given a certificate.')
    subprocess.run(
        [openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
         '-keyout', str(key), '-out', str(certificate), '-days', '2',
         '-subj', '/CN=127.0.0.1'],
        check=True, capture_output=True, timeout=120)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path.startswith('/signin'):
                body = SIGN_IN_PAGE.encode()
            else:
                body = PAGE.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f'https://127.0.0.1:{server.server_address[1]}'


@pytest.mark.skipif(not _browser_can_start(), reason=_BROWSER_REASON)
def test_the_driver_sends_once_and_reads_the_answer(tmp_path):
    """The whole driver path, on a page that behaves like a provider."""
    server, base = _https_server(tmp_path)
    try:
        async def run():
            session = BrowserSession(tmp_path / 'profile', headless=True,
                                     insecure_localhost=True)
            try:
                await session.start()
                provider = ProviderSession(session, 'gemini')
                await provider.open(base + '/app')
                assert provider.page_state.url.startswith(base)

                await provider.fill_prompt('what is 17 times 23')
                # The prompt is on the page, but nothing has been sent yet.
                assert await session.page.evaluate('window.__sent || 0') == 0

                await provider.submit()
                assert await session.page.evaluate('window.__sent || 0') == 1

                answer = await provider.wait_for_answer(timeout=20, settle=1.0, poll=0.2)
                assert '391' in answer

                # A second sending is refused by the driver itself.
                with pytest.raises(BrowserTaskError, match='already sent'):
                    await provider.submit()
                assert await session.page.evaluate('window.__sent || 0') == 1
            finally:
                await session.close()

        asyncio.run(run())
    finally:
        server.shutdown()


@pytest.mark.skipif(not _browser_can_start(), reason=_BROWSER_REASON)
def test_a_sign_in_page_is_never_typed_into(tmp_path):
    """A provider that asks for a password stops the workflow."""
    server, base = _https_server(tmp_path)
    try:
        async def run():
            session = BrowserSession(tmp_path / 'profile', headless=True,
                                     insecure_localhost=True)
            try:
                await session.start()
                provider = ProviderSession(session, 'gemini')
                with pytest.raises(ProviderBoundaryError, match='password'):
                    await provider.open(base + '/signin')
            finally:
                await session.close()

        asyncio.run(run())
    finally:
        server.shutdown()
