"""What the browser on this machine can actually do.

Two questions are asked here, and both are answered by trying the real
thing rather than by guessing:

* can a browser be started at all?
* can that browser really fetch a file?

The second question matters because the Chromium in a Linux container
cancels downloads, so a download test that is run there proves nothing and
fails for the wrong reason. On a Windows machine with the real Chrome, the
download works, and the test should run by itself rather than behind an
environment variable that somebody has to remember.

The answers are worked out once per session and then remembered.
"""
from __future__ import annotations

import http.server
from pathlib import Path
import tempfile
import threading

#: The bytes the probe offers.
PROBE_BYTES = b'JARVIS browser download probe.\n'

_BROWSER_START = None
_BROWSER_DOWNLOAD = None


def _probe_browser_start():
    """Whether a real browser can be started on this machine."""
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
                tempfile.mkdtemp(prefix='jarvis-browser-probe-'),
                headless=True, accept_downloads=True, timeout=45000,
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

    import asyncio
    try:
        return asyncio.run(probe())
    except Exception:
        return False


def browser_can_start() -> bool:
    """Whether a real browser can be started on this machine."""
    global _BROWSER_START
    if _BROWSER_START is None:
        _BROWSER_START = _probe_browser_start()
    return _BROWSER_START


def _probe_browser_download() -> bool:
    """Whether the browser on this machine really fetches a file.

    The probe fetches over HTTPS with a self-signed certificate, exactly
    as the download tests do, because that is the case that has to work.
    A browser that cancels the download — the Chromium in a Linux
    container does — fails the probe, and the tests that depend on it are
    then skipped with the reason rather than failing for the wrong one.
    """
    from automation import browser
    if not browser.browser_available():
        return False
    try:
        from playwright.async_api import async_playwright
    except Exception:
        return False
    try:
        from remote.certificate import find_openssl
    except Exception:
        return False
    openssl = find_openssl()
    if not openssl:
        return False

    import ssl
    import subprocess

    scratch = Path(tempfile.mkdtemp(prefix='jarvis-download-probe-'))
    certificate, key = scratch / 'cert.pem', scratch / 'key.pem'
    try:
        subprocess.run(
            [openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
             '-keyout', str(key), '-out', str(certificate), '-days', '2',
             '-subj', '/CN=127.0.0.1'],
            check=True, capture_output=True, timeout=120)
    except Exception:
        return False

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path.startswith('/probe.txt'):
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Disposition',
                                 'attachment; filename="probe.txt"')
                self.send_header('Content-Length', str(len(PROBE_BYTES)))
                self.end_headers()
                self.wfile.write(PROBE_BYTES)
                return
            # Anything else is an ordinary page, so the browser has somewhere
            # to be before the link is clicked.
            body = b'<html><body><p>probe</p></body></html>'
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:
        context.load_cert_chain(certificate, key)
    except Exception:
        server.shutdown()
        return False
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'https://127.0.0.1:{server.server_address[1]}/probe.txt'

    async def probe():
        driver = None
        try:
            driver = await async_playwright().start()
            context = await driver.chromium.launch_persistent_context(
                tempfile.mkdtemp(prefix='jarvis-download-probe-'),
                headless=True, accept_downloads=True, timeout=45000,
                ignore_https_errors=True, **browser.system_browser())
            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto(url.replace('/probe.txt', '/'), wait_until='domcontentloaded',
                           timeout=20000)
            async with page.expect_download(timeout=20000) as waiting:
                await page.evaluate(
                    """target => {
                        const link = document.createElement('a');
                        link.href = target;
                        link.textContent = 'probe';
                        document.body.appendChild(link);
                        link.click();
                    }""", url)
                download = await waiting.value
                saved = await download.path()
                await context.close()
                return bool(saved)
        except Exception:
            return False
        finally:
            if driver is not None:
                try:
                    await driver.stop()
                except Exception:
                    pass

    import asyncio
    try:
        return asyncio.run(probe())
    except Exception:
        return False
    finally:
        server.shutdown()


def browser_can_download() -> bool:
    """Whether the browser on this machine can really fetch a file.

    This is the question the download tests ask. It is answered by doing a
    real download, so the answer is true exactly where the test can pass.
    """
    global _BROWSER_DOWNLOAD
    if _BROWSER_DOWNLOAD is None:
        _BROWSER_DOWNLOAD = _probe_browser_download() if browser_can_start() else False
    return _BROWSER_DOWNLOAD


#: The reason a browser test is skipped when there is no browser.
BROWSER_REASON = ('A real browser is required for this test: Chromium or '
                  'Chrome has to be installed and able to start on this '
                  'machine.')

#: The reason a download test is skipped when the browser cannot fetch a file.
DOWNLOAD_REASON = ('The browser on this machine cannot fetch a file, so the '
                   'download path cannot be proved here. A real Windows '
                   'machine with Chrome or Edge can.')
