"""Output integrity bounds, cancellation, and off-UI hashing."""
import hashlib
from threading import Event
from unittest.mock import patch

from PySide6.QtCore import QThread
from core.action_history import ActionHistory, verify_output, unified_rows
from core.store import Store
from test_personal_panel_gaps import window, spin


def test_limits_cancel_and_mid_read_changes_never_verify(tmp_path):
    path = tmp_path / 'output.bin'
    data = b'a' * 200000
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    assert verify_output(path, digest)['verified']
    assert not verify_output(path, digest, max_bytes=10)['verified']
    assert not verify_output(path, digest, timeout=0)['verified']
    assert not verify_output(path, digest, check=lambda: False)['verified']
    calls = [0]
    def change():
        calls[0] += 1
        if calls[0] == 3:
            path.write_bytes(b'b' * len(data))
        return True
    assert not verify_output(path, digest, check=change)['verified']
    path.unlink()
    assert not verify_output(path, digest)['verified']


def test_recording_and_metadata_reads_do_not_hash(tmp_path):
    store = Store(tmp_path / 'history.sqlite3')
    with patch('core.action_history.verify_output', side_effect=AssertionError('unexpected disk IO')):
        ActionHistory(store).record_receipt({'action': 'saved', 'at': 1000,
            'details': {'path': str(tmp_path / 'output'), 'sha256': 'fixture'}})
        assert not unified_rows(store, verify_outputs=False)[0]['output_verified']


def test_history_hashes_off_ui_and_rejects_changed_publication(window, tmp_path):
    panel = window.personal_assistant_panel
    path = tmp_path / 'export.txt'
    path.write_bytes(b'original')
    digest = hashlib.sha256(b'original').hexdigest()
    ActionHistory(window.store).record(ident='background-output', status='completed',
        output_path=str(path), output_sha256=digest, output_verified=True)
    entered, release = Event(), Event()
    main_thread = QThread.currentThread()
    real = verify_output
    def delayed(*args, **kwargs):
        assert QThread.currentThread() is not main_thread
        result = real(*args, **kwargs)
        entered.set()
        assert release.wait(5)
        return result
    with patch('core.action_history.verify_output', side_effect=delayed):
        panel.refresh_activity()
        spin(entered.is_set)
        path.write_bytes(b'changed after worker hashed')
        release.set()
        spin(lambda: panel._verification_worker is None)
    rows = [panel.activity_list.item(i).data(256) for i in range(panel.activity_list.count())]
    assert not next(r for r in rows if r['id'] == 'background-output')['output_verified']


def test_emergency_stop_cancels_hash_worker_and_allows_later_refresh(window, tmp_path):
    panel = window.personal_assistant_panel
    path = tmp_path / 'export.txt'
    path.write_bytes(b'payload')
    ActionHistory(window.store).record(ident='cancel-output', status='completed',
        output_path=str(path), output_sha256=hashlib.sha256(b'payload').hexdigest())
    entered, release = Event(), Event()
    def delayed(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return {'verified': False}
    with patch('core.action_history.verify_output', side_effect=delayed):
        panel.refresh_activity()
        spin(entered.is_set)
        window.stop()
        release.set()
        spin(lambda: panel._verification_worker is None)
    panel.refresh_activity()
    spin(lambda: panel._verification_worker is None)


def test_emergency_stop_cancels_pending_google_sign_in(window):
    panel=window.personal_assistant_panel
    panel.connect_service()
    wizard=panel._wizard
    from core.google.accounts import GoogleService
    accounts=window.google_accounts
    accounts.client_id='synthetic-client'
    request=accounts.begin(GoogleService.CALENDAR)
    wizard._request=request
    window.stop()
    assert request.state not in accounts.pending
    assert wizard._request is None
    wizard.close()


def test_unchanged_files_are_not_rehashed_on_every_refresh_but_changes_and_expiry_are(window, tmp_path):
    panel=window.personal_assistant_panel
    path=tmp_path/'cache-output.txt';path.write_bytes(b'original')
    digest=hashlib.sha256(b'original').hexdigest()
    ActionHistory(window.store).record(ident='cache-output', status='completed',
        output_path=str(path),output_sha256=digest)
    def row():
        return next(panel.activity_list.item(i).data(256) for i in range(panel.activity_list.count())
                    if panel.activity_list.item(i).data(256)['id']=='cache-output')
    with patch('core.action_history.verify_output', wraps=verify_output) as hashing:
        panel.refresh_activity()
        worker=panel._verification_worker
        spin(lambda:panel._verification_worker is None)
        from core.action_history import output_identity
        assert row()['output_verified'], {'cache':panel._verification_cache,
            'identity':output_identity(path),'worker_error':worker.error if worker else 'no worker'}
        assert hashing.call_count==1
        for _ in range(10):panel.refresh_activity()
        assert hashing.call_count==1
        assert row()['output_verified']
        path.write_bytes(b'changed')
        panel.refresh_activity()
        assert not row()['output_verified']
        spin(lambda:panel._verification_worker is None)
        assert hashing.call_count==2
        assert not row()['output_verified']
        panel._verification_cache[(str(path),digest)]['checked_at']-=31
        panel.refresh_activity();spin(lambda:panel._verification_worker is None)
        assert hashing.call_count==3
        assert not row()['output_verified']
        path.unlink()
        panel.refresh_activity();spin(lambda:panel._verification_worker is None)
        assert not row()['output_verified']


def test_stop_blocks_followup_google_requests_from_a_background_read(window):
    import httpx
    from core.google.services import GoogleServices
    from core.google.accounts import GoogleService, GoogleAccount
    entered,release=Event(),Event();calls=[];done=[]
    accounts=window.google_accounts
    accounts.client_id='synthetic-client'
    # Use the real account operation context, without reading any credential store.
    accounts.token=lambda _: {'access_token':'synthetic','consent_id':'fixture'}
    accounts.account=lambda:GoogleAccount(services={GoogleService.CALENDAR.value:{'consent_id':'fixture'}})
    def respond(request):
        calls.append(request.url.path);entered.set();assert release.wait(5)
        return httpx.Response(200,json={})
    services=GoogleServices(accounts,transport=respond);window.google_services=services
    def read():
        services._request('GET','https://www.googleapis.com/calendar/v3/first',token='synthetic',service=GoogleService.CALENDAR)
        accounts.require(GoogleService.CALENDAR)  # Must stop before another token/network subrequest.
        services._request('GET','https://www.googleapis.com/calendar/v3/second',token='synthetic',service=GoogleService.CALENDAR)
    worker=window.start_personal_assistant_work(read,lambda *_:done.append(True))
    spin(entered.is_set)
    window.stop();release.set()
    spin(lambda:not window._assistant_workers)
    assert calls==['/calendar/v3/first']
    assert 'cancelled' in worker.error.lower()
    assert done==[]


def test_stable_path_and_descriptor_timestamp_views_can_differ(tmp_path, monkeypatch):
    import os
    from types import SimpleNamespace
    path=tmp_path/'native-views.bin';path.write_bytes(b'expected')
    expected=hashlib.sha256(b'expected').hexdigest();real=os.fstat
    def descriptor_view(fd):
        info=real(fd)
        return SimpleNamespace(st_mode=info.st_mode,st_dev=info.st_dev,st_ino=info.st_ino,
            st_size=info.st_size,st_mtime_ns=info.st_mtime_ns+100,st_ctime_ns=info.st_ctime_ns+200)
    monkeypatch.setattr(os,'fstat',descriptor_view)
    assert verify_output(path,expected)['verified']


def test_descriptor_metadata_change_is_rejected_even_with_unchanged_path_snapshot(tmp_path, monkeypatch):
    import os
    from types import SimpleNamespace
    path=tmp_path/'changed-descriptor.bin';path.write_bytes(b'expected')
    expected=hashlib.sha256(b'expected').hexdigest();real=os.fstat;calls=[0]
    def descriptor_view(fd):
        info=real(fd);calls[0]+=1
        return SimpleNamespace(st_mode=info.st_mode,st_dev=info.st_dev,st_ino=info.st_ino,
            st_size=info.st_size,st_mtime_ns=info.st_mtime_ns+calls[0],st_ctime_ns=info.st_ctime_ns)
    monkeypatch.setattr(os,'fstat',descriptor_view)
    assert not verify_output(path,expected)['verified']
    assert calls[0]>=2
