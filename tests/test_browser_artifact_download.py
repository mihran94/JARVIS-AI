"""The reviewed download path, against a real browser.

The browser part runs only where a real Chromium or Chrome is available. The
artifact rules — the review, the collision refusal, the freshness check and
the type check — are checked separately and always.
"""
import asyncio
from hashlib import sha256
import os
from pathlib import Path
import shutil
import tempfile

import pytest

from automation import artifact
from automation import browser
from automation.browser import BrowserAction, BrowserSession, BrowserTaskError

PDF_BYTES = b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n'


#: The result of the launch probe, once it has run.
_BROWSER_PROBE = None


def _browser_can_start():
    """Whether a real browser actually *starts* on this machine.

    The binary being on the PATH is not the same as the browser being
    able to run. A container that has Chromium installed but cannot bring
    it up times out on launch, and a test that needs a browser has
    nothing to prove there.

    So the browser is started once, for real, before the browser tests
    run. If it does not come up, those tests skip and say why, instead of
    failing on the environment rather than on the code.
    """
    global _BROWSER_PROBE
    if _BROWSER_PROBE is None:
        _BROWSER_PROBE = _probe_browser_start()
    return _BROWSER_PROBE


def _probe_browser_start():
    """Start the browser once and close it again."""
    # The tree's own resolution is used, so a Windows machine with Edge or
    # Chrome installed is treated as having a browser.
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


_BROWSER_REASON = ('A real browser is required for this test: Chromium or '
                   'Chrome has to be installed and able to start on this '
                   'machine.')


# -- the artifact rules, always checked ------------------------------------

def test_a_verified_file_reports_its_type_and_digest(tmp_path):
    target = tmp_path / 'report.pdf'
    target.write_bytes(PDF_BYTES)
    result = artifact.verify_artifact(target, 'pdf')
    assert result.ok
    assert result.kind == 'pdf'
    assert result.sha256 == sha256(PDF_BYTES).hexdigest()
    assert result.size == len(PDF_BYTES)


def test_an_empty_file_is_not_a_result(tmp_path):
    target = tmp_path / 'empty.pdf'
    target.write_bytes(b'')
    result = artifact.verify_artifact(target, 'pdf')
    assert not result.ok
    assert 'empty' in result.reason.lower()


def test_a_file_of_the_wrong_type_is_refused(tmp_path):
    target = tmp_path / 'report.pdf'
    target.write_bytes(b'this is plain text, not a pdf')
    result = artifact.verify_artifact(target, 'pdf')
    assert not result.ok
    assert 'pdf' in result.reason


def test_a_file_older_than_the_download_is_refused(tmp_path):
    target = tmp_path / 'old.pdf'
    target.write_bytes(PDF_BYTES)
    old = artifact.now() - 3600
    os.utime(target, (old, old))
    result = artifact.verify_artifact(target, 'pdf', since=artifact.now())
    assert not result.ok
    assert 'older' in result.reason


def test_a_symlinked_destination_is_refused(tmp_path):
    real = tmp_path / 'real.pdf'
    real.write_bytes(PDF_BYTES)
    link = tmp_path / 'link.pdf'
    try:
        link.symlink_to(real)
    except OSError as exc:
        # Windows only allows a symbolic link when Developer Mode is on or the
        # process holds SeCreateSymbolicLinkPrivilege. Without it the link
        # cannot be built at all, so there is nothing to refuse here. The
        # check still runs on every machine that can make the link.
        pytest.skip('this machine cannot create symbolic links: %s' % exc)
    result = artifact.verify_artifact(link, 'pdf')
    assert not result.ok
    assert 'link' in result.reason


def test_an_existing_file_is_never_overwritten(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(PDF_BYTES)
    destination = tmp_path / 'out.pdf'
    destination.write_bytes(b'previous content')
    result = artifact.finalise(staged, destination, 'pdf')
    assert not result.ok
    assert 'already' in result.reason
    assert destination.read_bytes() == b'previous content'


def test_a_failed_verification_leaves_no_file_behind(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(b'not really a pdf')
    destination = tmp_path / 'out.pdf'
    result = artifact.finalise(staged, destination, 'pdf')
    assert not result.ok
    assert not destination.exists()


def test_a_successful_save_writes_a_verified_file(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(PDF_BYTES)
    destination = tmp_path / 'out.pdf'
    result = artifact.finalise(staged, destination, 'pdf')
    assert result.ok
    assert destination.read_bytes() == PDF_BYTES
    assert result.path == str(destination)


def test_the_review_names_the_exact_destination_and_type(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(PDF_BYTES)
    proposal = artifact.propose(staged, tmp_path / 'saved.pdf', source='https://example.com')
    text = proposal.review_text()
    assert str(tmp_path / 'saved.pdf') in text
    assert 'pdf' in text
    assert str(len(PDF_BYTES)) in text
    assert proposal.digest() == artifact.propose(
        staged, tmp_path / 'saved.pdf', source='https://example.com').digest()
    assert proposal.digest() != artifact.propose(
        staged, tmp_path / 'other.pdf', source='https://example.com').digest()


def test_a_collision_is_proposed_as_a_fresh_name(tmp_path):
    (tmp_path / 'report.pdf').write_bytes(b'old')
    destination = artifact.suggest_destination(tmp_path, 'report.pdf')
    assert destination.name == 'report (1).pdf'
    assert destination.parent == tmp_path.resolve()


def test_a_remote_name_cannot_escape_the_destination(tmp_path):
    assert artifact.safe_name('../../etc/passwd') == 'passwd'
    assert artifact.safe_name('C:\\Windows\\System32\\evil.dll') == 'evil.dll'


# -- the session staging and saving ----------------------------------------

def test_a_staged_artifact_is_described_for_the_save_review(tmp_path):
    session = BrowserSession(tmp_path / 'profile')
    staged = session._stage_artifact('report.pdf', PDF_BYTES)
    assert staged['name'] == 'report.pdf'
    assert staged['kind'] == 'pdf'
    assert staged['size'] == len(PDF_BYTES)
    assert staged['sha256'] == sha256(PDF_BYTES).hexdigest()
    assert Path(staged['staged']).exists()


def test_a_reviewed_artifact_is_saved_and_verified(tmp_path):
    session = BrowserSession(tmp_path / 'profile')
    staged = session._stage_artifact('report.pdf', PDF_BYTES)
    destination = tmp_path / 'saved-report.pdf'
    action = BrowserAction('save', target='pdf', value=str(destination),
                           asset_hash=staged['sha256'])
    status, message, _ = session._save_artifact(action, None)
    assert status == 'verified'
    assert destination.read_bytes() == PDF_BYTES
    assert session.staged_artifact is None
    assert 'verified' in message.lower()


def test_a_staged_artifact_that_changed_is_refused(tmp_path):
    session = BrowserSession(tmp_path / 'profile')
    session._stage_artifact('report.pdf', PDF_BYTES)
    action = BrowserAction('save', target='pdf', value=str(tmp_path / 'out.pdf'),
                           asset_hash='0' * 64)
    with pytest.raises(BrowserTaskError, match='changed'):
        session._save_artifact(action, None)
    assert not (tmp_path / 'out.pdf').exists()


def test_saving_with_no_reviewed_artifact_is_refused(tmp_path):
    session = BrowserSession(tmp_path / 'profile')
    action = BrowserAction('save', target='pdf', value=str(tmp_path / 'out.pdf'),
                           asset_hash='0' * 64)
    with pytest.raises(BrowserTaskError, match='no reviewed download'):
        session._save_artifact(action, None)


def test_saving_never_overwrites_an_existing_file(tmp_path):
    session = BrowserSession(tmp_path / 'profile')
    staged = session._stage_artifact('report.pdf', PDF_BYTES)
    destination = tmp_path / 'taken.pdf'
    destination.write_bytes(b'previous')
    action = BrowserAction('save', target='pdf', value=str(destination),
                           asset_hash=staged['sha256'])
    with pytest.raises(BrowserTaskError, match='already'):
        session._save_artifact(action, None)
    assert destination.read_bytes() == b'previous'


def test_saving_to_a_wrong_type_destination_is_refused(tmp_path):
    session = BrowserSession(tmp_path / 'profile')
    staged = session._stage_artifact('report.pdf', b'plain text, not a pdf')
    destination = tmp_path / 'out.pdf'
    action = BrowserAction('save', target='pdf', value=str(destination),
                           asset_hash=staged['sha256'])
    with pytest.raises(BrowserTaskError, match='not pdf'):
        session._save_artifact(action, None)
    assert not destination.exists()


# -- the browser part ------------------------------------------------------

def _https_server(tmp_path):
    """A real HTTPS server, so Chromium performs a genuine download.

    A fulfilled route is not enough: Chromium cancels a download that never
    came from a server, so the artifact would never be a real artifact.
    """
    import http.server
    import ssl
    import subprocess
    import threading

    from remote.certificate import find_openssl

    certificate = tmp_path / 'cert.pem'
    key = tmp_path / 'key.pem'
    # OpenSSL is not always on the PATH on Windows. The tree already knows
    # where Windows keeps it, so the same lookup is used here.
    openssl = find_openssl()
    if not openssl:
        pytest.skip('OpenSSL is not on this machine, so the HTTPS download '
                    'server cannot be given a certificate.')
    subprocess.run(
        [openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
         '-keyout', str(key), '-out', str(certificate), '-days', '2',
         '-subj', '/CN=127.0.0.1'],
        check=True, capture_output=True, timeout=120)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path.startswith('/report.pdf'):
                body = PDF_BYTES
                self.send_response(200)
                self.send_header('Content-Type', 'application/pdf')
                self.send_header('Content-Disposition', 'attachment; filename="report.pdf"')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = (b'<a href="/report.pdf">Download report</a>'
                    b'<a href="/other">Plain link</a>')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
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
def test_a_reviewed_download_is_staged_then_saved_and_verified(tmp_path):
    """The whole browser path, on a machine whose browser can download."""
    if os.environ.get('JARVIS_BROWSER_DOWNLOAD_ACCEPTANCE') != '1':
        pytest.skip('Chromium in this environment cancels downloads; run explicitly '
                    'on a machine whose browser can fetch a file.')
    server, base = _https_server(tmp_path)
    try:
        async def run():
            session = BrowserSession(tmp_path / 'profile', headless=True,
                                     insecure_localhost=True)
            try:
                await session.start()
                status, _, doc = await session.perform(
                    BrowserAction('open', base + '/page'), None, lambda: None)
                assert status == 'verified'
                assert session.staged_artifact is None

                status, message, _ = await session.perform(
                    BrowserAction('download', 'Download report'), doc, lambda: None)
                assert status == 'downloaded'
                assert session.staged_artifact['kind'] == 'pdf'
                assert session.staged_artifact['size'] == len(PDF_BYTES)

                destination = tmp_path / 'saved-report.pdf'
                action = BrowserAction('save', target='pdf', value=str(destination),
                                       asset_hash=session.staged_artifact['sha256'])
                status, message, _ = await session.perform(action, doc, lambda: None)
                assert status == 'verified'
                assert destination.read_bytes() == PDF_BYTES
                assert session.staged_artifact is None
            finally:
                await session.close()

        asyncio.run(run())
    finally:
        server.shutdown()


@pytest.mark.skipif(not _browser_can_start(), reason=_BROWSER_REASON)
def test_a_link_that_does_not_download_is_refused(tmp_path):
    """A link that starts no download must not look like a staged artifact."""
    server, base = _https_server(tmp_path)
    try:
        async def run():
            session = BrowserSession(tmp_path / 'profile', headless=True,
                                     insecure_localhost=True)
            try:
                await session.start()
                await session.perform(BrowserAction('open', base + '/page'), None,
                                      lambda: None)
                doc = session.document()
                with pytest.raises(BrowserTaskError, match='did not start a download'):
                    await session.perform(BrowserAction('download', 'Plain link'), doc,
                                          lambda: None)
                assert session.staged_artifact is None
            finally:
                await session.close()

        asyncio.run(run())
    finally:
        server.shutdown()
