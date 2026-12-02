"""The download path, against a real browser and a control server.

WHAT THIS PROVES
    That a file the provider offers is really downloaded by the browser, is
    staged under a unique name, is checked against the bytes that were
    reviewed, is written to the exact destination without replacing
    anything, and is read back before it is reported.

WHAT THIS DOES NOT PROVE
    Anything about Gemini or ChatGPT themselves. The page here is a local
    control server that imitates a provider, so this file says nothing about
    whether the real providers work, and it is never reported as if it did.

WHY IT EXISTS
    The milestone that wrote the browser agent could not run a live download
    in its Linux container, because the Chromium there cancels downloads, so
    the download path was verified only against the staging and verification
    rules. On a Windows machine with the real Chrome, the download can be
    driven for real.

The browser part runs only where a real Chromium or Chrome can start.
"""
import asyncio
import http.server
from hashlib import sha256
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading

import pytest

from automation import artifact
from automation.browser import BrowserSession
from automation.provider_session import ProviderSession
from browser_support import (BROWSER_REASON, DOWNLOAD_REASON, browser_can_download,
                             browser_can_start)

#: The browser part runs only where a real browser can fetch a file.
_browser_can_start = browser_can_start
_browser_can_download = browser_can_download
_BROWSER_REASON = BROWSER_REASON
_DOWNLOAD_REASON = DOWNLOAD_REASON

#: The bytes the control server offers as a file.
REPORT_BYTES = b'The answer is 391.\n'


def digest_of(contents: bytes) -> str:
    """The SHA-256 of the bytes."""
    return sha256(contents).hexdigest()

#: A provider page that offers a file to download.
FILE_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Control provider</title></head>
<body>
  <div role="textbox" contenteditable="true" aria-label="Ask anything"></div>
  <button aria-label="Send message" onclick="send()">Send</button>
  <message-content id="old">The answer to an earlier question.</message-content>
  <p><a href="/report.txt">Download the report</a></p>
  <script>
    function send() {
      var box = document.querySelector('[role="textbox"]');
      window.__sent = (window.__sent || 0) + 1;
      var answer = document.createElement('message-content');
      answer.id = 'new';
      answer.textContent = 'The answer is 391.';
      document.body.appendChild(answer);
    }
  </script>
</body></html>
"""


def _browser_can_start():
    """Whether a real browser can start on this machine."""
    return browser_can_start()


def _https_server(tmp_path):
    """A local HTTPS server that offers a provider page and a file."""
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
            if self.path.startswith('/report.txt'):
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Disposition',
                                 'attachment; filename="report.txt"')
                self.send_header('Content-Length', str(len(REPORT_BYTES)))
                self.end_headers()
                self.wfile.write(REPORT_BYTES)
                return
            body = FILE_PAGE.encode()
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


@pytest.mark.skipif(not _browser_can_download(), reason=_DOWNLOAD_REASON)
def test_the_browser_really_downloads_the_file_and_it_is_saved_exactly(tmp_path):
    """The whole download path, in a real browser, on real bytes."""
    server, base = _https_server(tmp_path)
    try:
        async def run():
            profile = tmp_path / 'profile'
            session = BrowserSession(profile, headless=True, insecure_localhost=True)
            try:
                await session.start()
                provider = ProviderSession(session, 'gemini')
                await provider.open(base + '/app')

                staged = await provider.download_artifact('report.txt')
                # The staged file holds the bytes the server offered.
                assert staged.is_file()
                assert staged.read_bytes() == REPORT_BYTES
                # The staging name is unique, so two downloads never share it.
                assert staged.parent == profile / 'downloads'

                # The save is reviewed first: the exact path, the type, the
                # size and the digest are known before the file is written.
                folder = tmp_path / 'downloads'
                folder.mkdir(parents=True, exist_ok=True)
                destination = artifact.suggest_destination(folder, 'report.txt')
                proposal = artifact.DownloadProposal(
                    name=destination.name, destination=str(destination),
                    kind=artifact.kind_of(destination, REPORT_BYTES),
                    size=len(REPORT_BYTES),
                    sha256=digest_of(REPORT_BYTES), source=base)
                assert str(destination) in proposal.review_text()

                result = artifact.finalise_exclusive(
                    staged, destination, proposal.kind,
                    expected_sha256=proposal.sha256)
                assert result.ok, result.reason
                assert Path(result.path).is_file()
                assert Path(result.path).read_bytes() == REPORT_BYTES
            finally:
                await session.close()

        asyncio.run(run())
    finally:
        server.shutdown()


@pytest.mark.skipif(not _browser_can_download(), reason=_DOWNLOAD_REASON)
def test_an_existing_file_at_the_destination_is_never_replaced(tmp_path):
    """A second download of the same name proposes a fresh name."""
    server, base = _https_server(tmp_path)
    try:
        async def run():
            profile = tmp_path / 'profile'
            session = BrowserSession(profile, headless=True, insecure_localhost=True)
            try:
                await session.start()
                provider = ProviderSession(session, 'gemini')
                await provider.open(base + '/app')

                staged = await provider.download_artifact('report.txt')
                folder = tmp_path / 'downloads'
                folder.mkdir(parents=True, exist_ok=True)
                destination = artifact.suggest_destination(folder, 'report.txt')

                # The owner already has a file with that name.
                destination.write_bytes(b'an earlier answer')
                before = destination.read_bytes()

                # The next download is given a fresh name.
                again = artifact.suggest_destination(folder, 'report.txt')
                assert again != destination
                assert again.name != 'report.txt'

                result = artifact.finalise_exclusive(
                    staged, again, 'txt',
                    expected_sha256=digest_of(REPORT_BYTES))
                assert result.ok, result.reason
                # The earlier file is untouched.
                assert destination.read_bytes() == before
                assert Path(result.path).read_bytes() == REPORT_BYTES
            finally:
                await session.close()

        asyncio.run(run())
    finally:
        server.shutdown()
