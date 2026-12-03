"""Desktop integration: visible setup, real loopback, responsive stop and exit."""
import json
from threading import Event, Thread
import time
import urllib.request

import pytest
from PySide6.QtCore import QTimer, QThread
from PySide6.QtWidgets import QApplication

from core.google.accounts import GoogleAccounts, GoogleService
from core.location import Location, LocationSource
from desktop.app import Window
from desktop.google_wizard import GoogleConnectionWizard
from tests.test_google_lifecycle import FakeVault


def spin(until, timeout=5):
    deadline=time.monotonic()+timeout
    while not until() and time.monotonic()<deadline:
        QApplication.processEvents()
        time.sleep(.005)
    assert until()


@pytest.fixture
def window(tmp_path, monkeypatch):
    from core.local_model import LocalModelStatus, LocalModelSupervisor

    # These are Google/phone UI tests, not discovery of an owner's model.
    monkeypatch.setattr(LocalModelSupervisor, 'status', lambda self: LocalModelStatus())
    window=Window(tmp_path)
    yield window
    window.exit_requested=True
    window.close()
    spin(lambda: not window._assistant_workers)
    QApplication.processEvents()
    window.deleteLater()
    QApplication.processEvents()


def test_setup_button_shows_and_retains_the_wizard(window):
    panel=window.personal_assistant_panel
    panel.setup_button.click()
    assert panel._wizard.isVisible()
    first=panel._wizard
    panel.setup_button.click()
    assert panel._wizard is first
    first.close()


def test_voice_connect_opens_the_callback_capable_wizard_for_that_service(window):
    replies=[]
    window.show_local_system_reply=lambda text, reply:replies.append(reply)
    assert window.handle_personal_assistant_command('connect calendar')
    wizard=window.personal_assistant_panel._wizard
    assert wizard.isVisible()
    assert wizard.chosen_service() is GoogleService.CALENDAR
    assert not window.google_accounts.pending
    wizard.close()


def test_saved_phone_location_renders_a_real_key_free_maps_link(window):
    service=window.location_service
    service.permission.allow()
    service.remember(Location(48.85,2.35,LocationSource.PHONE,captured_at=time.time()))
    window.personal_assistant_panel.refresh()
    link=window.personal_assistant_panel.location_link.text()
    assert '<a href="https://www.google.com/maps/search/?' in link
    assert '48.85' in link
    assert 'key=' not in link


def test_slow_command_keeps_qt_responsive_and_stop_discards_reply(window):
    entered,release=Event(),Event()
    replies=[]
    def slow(*args):
        entered.set()
        release.wait(5)
        return 'stale reply'
    window.personal_assistant_reply=slow
    window.show_local_system_reply=lambda *args:replies.append(args)
    assert window.handle_personal_assistant_command('brief me')
    assert entered.wait(1)
    tick=[]
    QTimer.singleShot(0,lambda:tick.append(True))
    QApplication.processEvents()
    assert tick
    try:
        window.stop()
        assert window._assistant_command_worker.cancelled.is_set()
    finally:
        release.set()
    spin(lambda:not window._assistant_workers)
    assert replies==[]


def test_close_waits_for_network_worker_without_blocking_qt(window):
    entered,release=Event(),Event()
    def slow():
        entered.set()
        release.wait(5)
    worker=window.start_personal_assistant_work(slow,lambda *args:None)
    assert entered.wait(1)
    try:
        started=time.monotonic()
        window.exit_requested=True
        window.close()
        assert time.monotonic()-started < .5
        assert window.close_when_done
        assert worker in window._assistant_workers
    finally:
        release.set()
    spin(lambda:not window._assistant_workers)


def test_phone_location_wait_cancels_and_drops_the_queued_request(window):
    window.location_service.permission.allow()
    replies=[]
    window.show_local_system_reply=lambda *args:replies.append(args)
    assert window.handle_personal_assistant_command('where am I')
    jobs=window.bridge.bridge._jobs
    spin(lambda:any(job.kind=='LOCATION' for job in jobs.list()))
    window.stop()
    spin(lambda:not window._assistant_workers)
    assert all(job.state=='CANCELLED' for job in jobs.list() if job.kind=='LOCATION')
    assert replies==[]


def test_bridge_location_is_delivered_on_the_gui_thread(window,monkeypatch):
    threads=[]
    monkeypatch.setattr(window.personal_assistant_panel,'refresh',lambda:threads.append(QThread.currentThread()))
    window.location_service.permission.allow()
    thread=Thread(target=lambda:window.phone_location.emit({'latitude':48.85,'longitude':2.35}))
    thread.start();thread.join()
    spin(lambda:bool(threads))
    assert threads==[window.thread()]


def test_real_loopback_is_polled_after_a_slow_token_exchange(tmp_path,monkeypatch):
    from core.store import Store
    from desktop import google_wizard
    entered,release=Event(),Event()
    accounts=GoogleAccounts(Store(tmp_path/'test.sqlite3'),FakeVault(),client_id='test-client')
    def exchange(request,code):
        entered.set()
        release.wait(5)
        return {'access_token':'synthetic-token','refresh_token':'synthetic-refresh'}
    monkeypatch.setattr(accounts,'exchange_code',exchange)
    monkeypatch.setattr(google_wizard.QDesktopServices,'openUrl',lambda url:True)
    wizard=GoogleConnectionWizard(accounts)
    try:
        assert wizard.begin_connection()
        request=wizard._request
        url=f'http://127.0.0.1:{request.port}/oauth2/callback?code=synthetic-code&state={request.state}'
        with urllib.request.urlopen(url,timeout=2) as response:
            assert response.status==200
        wizard.check_callback()
        assert entered.wait(1)
        wizard.check_callback()
        assert wizard.poll_timer.isActive()
        release.set()
        spin(lambda:wizard.steps.currentIndex()==3)
        assert accounts.connected(GoogleService.CALENDAR)
    finally:
        release.set()
        if wizard._thread: wizard._thread.join(2)
        wizard.close()


def test_close_retains_provider_worker_until_it_exits_without_blocking_qt(window):
    """A blocked browser teardown must not freeze Qt or destroy its thread."""
    import threading
    entered, release = Event(), Event()
    class BrowserWorker(QThread):
        def __init__(self):
            super().__init__(window)
            self.halt = threading.Event()
        def run(self):
            entered.set()
            release.wait(5)
    worker = BrowserWorker()
    window.browser_provider.workers['fixture'] = worker
    worker.start()
    assert entered.wait(1)
    try:
        window.exit_requested = True
        window.close()
        assert window.close_when_done
        assert worker.halt.is_set()
        assert window.browser_provider.workers['fixture'] is worker
        tick = []
        QTimer.singleShot(0, lambda: tick.append(True))
        QApplication.processEvents()
        assert tick
    finally:
        release.set()
        assert worker.wait(5000)
    spin(lambda: not window.browser_provider.has_running_workers())
    window.close()
    assert not window.browser_provider.workers


def test_retired_provider_worker_remains_owned_until_it_really_stops(window):
    import threading
    from desktop.provider_browser import ProviderThread
    entered, release = Event(), Event()
    class Retired(QThread):
        def __init__(self):
            super().__init__(window.browser_provider)
            self.halt = threading.Event()
        def run(self):
            entered.set()
            release.wait(5)
    retired = Retired()
    retired.halt.set()
    retired.start()
    assert entered.wait(1)
    control = window.browser_provider
    control.workers['gemini'] = retired
    replacement = control._worker_for('gemini')
    try:
        assert replacement is not retired
        assert retired in control.retired_workers
        control.shutdown()
        assert retired in control.retired_workers
        assert control.has_running_workers()
    finally:
        release.set()
        assert retired.wait(5000)
        replacement.halt.set()
        assert replacement.wait(5000)
    control.shutdown()
    assert not control.retired_workers
    assert not control.has_running_workers()


def test_acceptance_page_sweep_never_opens_the_credential_backend(monkeypatch):
    from security.vault import Vault
    from scripts.windows_live_acceptance import agent_sweep
    accessed = []
    def forbidden(*args):
        accessed.append(True)
        raise AssertionError('The collector must not open the real credential backend')
    monkeypatch.setattr(Vault, '_backend', forbidden)
    results = agent_sweep()
    assert results and all(row['status'] == 'PASS' for row in results)
    assert accessed == []
