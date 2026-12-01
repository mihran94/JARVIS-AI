"""CapCut voice reviews and queued results cannot outlive their authority."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from security.policy import Stopped
from test_capcut_voice_approval import capcut, review, InertWorker


def approve(case, kind='visual', mode='local'):
    pending = review(case, mode, kind)
    case.turn(mode, 'approve action ' + pending['code'])
    assert case.window.capcut_voice_task_active()
    return case.workers[-1]


@pytest.mark.parametrize('kind', ['visual', 'export'])
@pytest.mark.parametrize('permission', [
    'plugin:CapCut', 'automation:self_control', 'input:mouse', 'input:keyboard',
])
def test_permission_revocation_while_reviewed_prevents_dispatch(capcut, kind, permission):
    pending = review(capcut, 'local', kind)
    capcut.window.store.set(permission, False)
    capcut.local_turn('approve action ' + pending['code'])
    assert capcut.workers == []
    assert capcut.window.chat_launch is None
    capcut.activated.assert_not_called()
    capcut.exporter.assert_not_called()


@pytest.mark.parametrize('kind', ['visual', 'export'])
def test_task_started_during_review_is_preserved(capcut, kind):
    pending = review(capcut, 'local', kind)
    other = InertWorker(capcut.window)
    capcut.window.worker = other
    capcut.window.worker_kind = 'news_briefing'
    capcut.window.chat_task = 'existing-news'
    try:
        capcut.local_turn('approve action ' + pending['code'])
        assert capcut.window.worker is other
        assert capcut.window.worker_kind == 'news_briefing'
        assert capcut.window.chat_task == 'existing-news'
        assert capcut.workers == []
        capcut.activated.assert_not_called()
        capcut.exporter.assert_not_called()
    finally:
        capcut.window.worker = None
        other.deleteLater()


@pytest.mark.parametrize('kind', ['visual', 'export'])
@pytest.mark.parametrize('command', ['Jarvis emergency stop.', 'Hey Jarvis emergency stop!'])
def test_sentence_ending_emergency_stop_reaches_running_task(capcut, kind, command):
    worker = approve(capcut, kind)
    capcut.local_turn(command)
    assert capcut.window.policy.stopped
    assert worker.interrupted


@pytest.mark.parametrize('mode', ['local', 'live'])
@pytest.mark.parametrize('command', ['release control', 'Jarvis stop control.'])
def test_release_control_keeps_its_global_meaning_during_capcut(capcut, mode, command):
    capcut.window.set_desktop_control(True)
    worker = approve(capcut, mode=mode)
    capcut.turn(mode, command)
    assert not capcut.window.desktop_control_active
    assert capcut.window.desktop_control_ticket is None
    assert not capcut.window.keep_desktop_control.isChecked()
    assert worker.interrupted


@pytest.mark.parametrize('mode', ['local', 'live'])
@pytest.mark.parametrize('stage', ['review', 'running'])
def test_capcut_stop_cancels_only_its_review_or_worker(capcut, mode, stage):
    value = review(capcut, mode, 'visual')
    if stage == 'running':
        capcut.turn(mode, 'approve action ' + value['code'])
    capcut.turn(mode, 'Jarvis stop CapCut.')
    assert not capcut.window.policy.stopped
    assert capcut.window.voice_desktop_approval is None
    assert capcut.window.chat_launch is None
    if stage == 'running':
        assert capcut.workers[0].interrupted
    else:
        assert capcut.workers == []


@pytest.mark.parametrize('kind', ['visual', 'export'])
@pytest.mark.parametrize('change', ['stop', 'mute', 'revoke', 'conversation', 'socket', 'cancel'])
def test_queued_success_cannot_survive_changed_authority(capcut, kind, change):
    worker = approve(capcut, kind, mode='live')
    task_id = capcut.window.chat_task
    if change == 'stop':
        capcut.window.stop()
    elif change == 'mute':
        capcut.window.set_microphone_muted(True)
    elif change == 'revoke':
        capcut.window.voice_panel.allow.setChecked(False)
    elif change == 'conversation':
        capcut.window.session = 'different-conversation'
    elif change == 'socket':
        live, _ = capcut.live_session()
        live.socket = SimpleNamespace(abort=Mock(), deleteLater=Mock())
    else:
        capcut.window.cancel_capcut_voice_task('Requested cancellation.')
    marker = 'LATE VERIFIED CAPCUT RESULT'
    worker.result.emit('completed', marker)
    row = next(row for row in capcut.window.store.tasks() if row['id'] == task_id)
    assert row['status'] == 'cancelled'
    assert marker not in capcut.window.video_status.text()
    assert all(marker not in item['content'] for item in capcut.window.store.messages(capcut.window.session))


@pytest.mark.parametrize('kind', ['visual', 'export'])
def test_real_worker_signal_can_publish_current_completion_then_release_ownership(capcut, kind):
    worker = approve(capcut, kind)
    task_id = capcut.window.chat_task
    worker.result.emit('completed', 'Synthetic verified result')
    assert next(row for row in capcut.window.store.tasks() if row['id'] == task_id)['status'] == 'completed'
    worker.finished.emit()
    assert capcut.window.worker is None
    assert capcut.window.capcut_voice_context is None


def test_late_worker_progress_result_and_finish_cannot_replace_new_worker(capcut):
    old = approve(capcut)
    task_id = capcut.window.chat_task
    replacement = InertWorker(capcut.window)
    capcut.window.worker = replacement
    try:
        old.progress.emit('STALE PROGRESS')
        old.result.emit('completed', 'STALE COMPLETION')
        old.finished.emit()
        assert capcut.window.worker is replacement
        assert capcut.window.capcut_voice_context is None
        assert next(row for row in capcut.window.store.tasks() if row['id'] == task_id)['status'] != 'completed'
        assert all('STALE ' not in item['content'] for item in capcut.window.store.messages(capcut.window.session))
    finally:
        capcut.window.worker = None
        replacement.deleteLater()


@pytest.mark.parametrize('stage', ['review', 'worker'])
def test_export_rejects_regular_folder_replacement_at_same_path(capcut, stage):
    value = review(capcut, 'local', 'export')
    if stage == 'worker':
        capcut.local_turn('approve action ' + value['code'])
    capcut.videos.rename(capcut.videos.with_name('OriginalVideos'))
    capcut.videos.mkdir()
    if stage == 'review':
        capcut.local_turn('approve action ' + value['code'])
        assert capcut.workers == []
    else:
        with pytest.raises(Stopped, match='folder changed'):
            capcut.workers[0].operation(lambda: None)
    capcut.exporter.assert_not_called()
    assert list(capcut.videos.iterdir()) == []


@pytest.mark.parametrize('stage', ['review', 'worker'])
def test_competing_output_file_is_never_overwritten(capcut, stage):
    value = review(capcut, 'local', 'export')
    if stage == 'worker':
        capcut.local_turn('approve action ' + value['code'])
    output = capcut.videos / 'Sunday clip.mp4'
    output.write_bytes(b'owner-owned-existing-file')
    if stage == 'review':
        capcut.local_turn('approve action ' + value['code'])
        assert capcut.workers == []
    else:
        with pytest.raises(ValueError, match='new MP4 filename'):
            capcut.workers[0].operation(lambda: None)
    capcut.exporter.assert_not_called()
    assert output.read_bytes() == b'owner-owned-existing-file'


def test_export_checkpoint_rejects_parent_change_during_native_setup(capcut):
    worker = approve(capcut, 'export')

    def replace_before_input(output, check, *, expected_target):
        capcut.videos.rename(capcut.videos.with_name('PreviousVideos'))
        capcut.videos.mkdir()
        check()
        pytest.fail('An input cannot run with a replaced reviewed folder')

    capcut.exporter.side_effect = replace_before_input
    with pytest.raises(Stopped, match='folder changed'):
        worker.operation(lambda: None)


def test_missing_export_parent_cancels_a_queued_completion(capcut):
    worker = approve(capcut, 'export')
    task_id = capcut.window.chat_task
    capcut.videos.rename(capcut.videos.with_name('MovedVideos'))
    worker.result.emit('completed', 'UNTRUSTED LATE OUTPUT')
    row = next(row for row in capcut.window.store.tasks() if row['id'] == task_id)
    assert row['status'] == 'cancelled'
    assert 'UNTRUSTED LATE OUTPUT' not in capcut.window.video_status.text()


@pytest.mark.parametrize('permission', ['plugin:CapCut', 'automation:self_control', 'input:mouse', 'input:keyboard'])
def test_visual_native_checkpoint_rechecks_permissions_during_work(capcut, permission):
    worker = approve(capcut)
    capcut.window.store.set(permission, False)
    with pytest.raises(Stopped):
        worker.check()


def test_configured_local_listening_can_rearm_for_stop_during_capcut(capcut, monkeypatch):
    approve(capcut)
    listen = Mock()
    monkeypatch.setattr(capcut.window.voice_panel, 'listen', listen)
    monkeypatch.setattr(capcut.window, 'local_voice_allowed', lambda: True)
    capcut.window.schedule_local_voice_rearm()
    assert capcut.window.voice_rearm_timer.isActive()
    capcut.window.rearm_local_voice()
    listen.assert_called_once_with('dialogue')


def test_capcut_does_not_enable_unconfigured_local_listening(capcut, monkeypatch):
    approve(capcut)
    listen = Mock()
    monkeypatch.setattr(capcut.window.voice_panel, 'listen', listen)
    monkeypatch.setattr(capcut.window, 'local_voice_allowed', lambda: False)
    capcut.window.voice_rearm_timer.stop()
    capcut.window.schedule_local_voice_rearm()
    capcut.window.rearm_local_voice()
    assert not capcut.window.voice_rearm_timer.isActive()
    listen.assert_not_called()


@pytest.mark.parametrize('stage', ['calculator', 'capcut', 'visual', 'export', 'ordinary'])
def test_hidden_wake_timeout_preserves_only_current_live_review_or_work(capcut, stage):
    from test_voice_action_approval import COMMAND

    window = capcut.window
    live, socket = capcut.live_session()
    window.wake_standby = window.overlay_voice_session = True
    window.display_m_overlay('listening')
    if stage == 'calculator':
        capcut.live_turn(COMMAND)
    elif stage == 'capcut':
        review(capcut, 'live', 'visual')
    elif stage in ('visual', 'export'):
        approve(capcut, stage, 'live')
    pending = window.voice_desktop_approval
    expiry = pending['expires'] if pending else None
    window.finish_wake_overlay()
    if stage == 'ordinary':
        assert not window.overlay_voice_session
        assert not live.active
        return
    assert window.overlay_voice_session and live.socket is socket and live.active
    if stage in ('calculator', 'capcut'):
        assert pending is not None and window.voice_desktop_approval is pending
        assert pending['expires'] == expiry
        pending['expires'] = 0
        window.expire_voice_desktop_approval()
    else:
        assert window.capcut_voice_task_active()
        assert not capcut.workers[-1].interrupted
        window.cancel_capcut_voice_task('Stop')
    window.finish_wake_overlay()
    assert not live.active


def test_headset_loss_retires_review_without_scheduling_network_retry(capcut, monkeypatch):
    window = capcut.window
    pending = review(capcut, 'live', 'visual')
    revision = window.voice_panel.consent.revision
    window.live_network_unavailable = False
    automatic = Mock()
    window.store.set('voice:auto_gemini', True)
    monkeypatch.setattr(window, 'start_automatic_voice', automatic)
    selected = SimpleNamespace(isNull=lambda: True)
    monkeypatch.setattr(window.audio_test, 'audio_device', lambda _mode: selected)

    window.on_audio_endpoints_changed()
    assert window.voice_desktop_approval is None
    assert window.voice_panel.microphone_muted
    assert window.voice_panel.consent.revision > revision
    assert not window.live_network_unavailable
    assert not hasattr(window, 'live_reconnect_timer') or not window.live_reconnect_timer.isActive()
    window.set_microphone_muted(False)
    assert window.voice_panel.microphone_muted
    automatic.assert_not_called()

    selected.isNull = lambda: False
    window.on_audio_endpoints_changed()
    assert window.voice_panel.microphone_muted
    automatic.assert_not_called()
    window.set_microphone_muted(False)
    assert not window.voice_panel.microphone_muted
    automatic.assert_called_once()
    capcut.live_turn('approve action ' + pending['code'])
    assert capcut.workers == []
