"""CapCut completion requires a complete, unchanged local media file."""
from contextlib import nullcontext
import os
from shutil import which
import subprocess
from types import SimpleNamespace

import pytest

from automation import capcut_export
from security.policy import Stopped
from video_studio.verification import MediaInfo, Verification


MEDIA_TOOLS = pytest.mark.skipif(
    not (which('ffmpeg') and which('ffprobe')), reason='FFmpeg and ffprobe are required')


@pytest.fixture
def faststart_mp4(tmp_path):
    source = tmp_path / 'complete.mp4'
    subprocess.run([
        'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
        'testsrc2=size=192x108:rate=24:duration=5',
        '-f', 'lavfi', '-i', 'sine=frequency=440:duration=5',
        '-c:v', 'mpeg4', '-c:a', 'aac', '-movflags', '+faststart', str(source),
    ], check=True)
    return source.read_bytes()


class Clock:
    def __init__(self, after_sleep=lambda _: None, step=0.5):
        self.now = 0.0
        self.sleeps = 0
        self.after_sleep = after_sleep
        self.step = step

    def monotonic(self):
        return self.now

    def sleep(self, _seconds):
        self.now += self.step
        self.sleeps += 1
        self.after_sleep(self.sleeps)


def native_export(monkeypatch, contents, clock):
    ui = SimpleNamespace(bind_existing=lambda: None,
                         export=lambda path: path.write_bytes(contents))
    # Replace this module's platform reference, not the shared sys module.
    monkeypatch.setattr(capcut_export, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(capcut_export, '_capcut_ui', lambda _: nullcontext(ui))
    monkeypatch.setattr(capcut_export, 'time', clock)


@MEDIA_TOOLS
def test_truncated_faststart_mp4_does_not_pass_metadata_only_verification(tmp_path, faststart_mp4):
    output = tmp_path / 'incomplete.mp4'
    output.write_bytes(faststart_mp4[:len(faststart_mp4) // 10])
    result = capcut_export._verify_export(output, None)
    assert result.info.has_video and result.info.has_audio
    assert result.info.duration == pytest.approx(5, abs=0.1)
    assert not result.ok
    assert 'decod' in result.message.casefold()


@MEDIA_TOOLS
def test_export_waits_for_complete_faststart_data(tmp_path, faststart_mp4, monkeypatch):
    output = tmp_path / 'saved.mp4'
    clock = Clock(lambda sleeps: output.write_bytes(faststart_mp4) if sleeps == 2 else None)
    native_export(monkeypatch, faststart_mp4[:len(faststart_mp4) // 10], clock)
    result = capcut_export.save_open_capcut_export(output, lambda: None)
    assert result == output
    assert output.read_bytes() == faststart_mp4
    assert clock.sleeps >= 3


@MEDIA_TOOLS
def test_permanently_incomplete_export_times_out(tmp_path, faststart_mp4, monkeypatch):
    output = tmp_path / 'incomplete.mp4'
    native_export(monkeypatch, faststart_mp4[:len(faststart_mp4) // 10], Clock(step=300))
    with pytest.raises(RuntimeError, match='no playable MP4 was verified'):
        capcut_export.save_open_capcut_export(output, lambda: None)


@pytest.mark.parametrize('change', ['identity', 'mtime', 'size'])
def test_export_is_rechecked_if_file_changes_during_verification(tmp_path, monkeypatch, change):
    output = tmp_path / 'changed.mp4'
    native_export(monkeypatch, b'first contents', Clock())
    monkeypatch.setattr(capcut_export, 'media_tools', lambda: ('ffmpeg', 'ffprobe'))
    calls = []

    def verify(path, source_info, *_args, **_kwargs):
        calls.append(path)
        before = path.stat()
        if len(calls) == 1:
            if change == 'identity':
                replacement = tmp_path / 'replacement.mp4'
                replacement.write_bytes(path.read_bytes())
                os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
                os.replace(replacement, path)
            elif change == 'mtime':
                os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000_000))
            else:
                path.write_bytes(path.read_bytes() + b'changed')
        return Verification(ok=True, info=MediaInfo(has_video=True))

    monkeypatch.setattr(capcut_export, '_verify_export', verify)
    assert capcut_export.save_open_capcut_export(output, lambda: None) == output
    assert len(calls) == 2


@MEDIA_TOOLS
def test_complete_export_matches_existing_duration_and_audio_contract(tmp_path, faststart_mp4):
    output = tmp_path / 'complete.mp4'
    output.write_bytes(faststart_mp4)
    assert capcut_export._verify_export(output, MediaInfo(duration=5, has_audio=True)).ok
    wrong_duration = capcut_export._verify_export(output, MediaInfo(duration=10, has_audio=True))
    assert not wrong_duration.ok
    assert '10.0 seconds were asked' in wrong_duration.message


@MEDIA_TOOLS
def test_stop_during_complete_decode_propagates(tmp_path, faststart_mp4, monkeypatch):
    output = tmp_path / 'complete.mp4'
    output.write_bytes(faststart_mp4)
    stopped = False

    def check():
        if stopped:
            raise Stopped('Owner stopped the export verification.')

    def decode(args, directory, check_cancelled):
        nonlocal stopped
        assert '-xerror' in args
        assert directory == output.parent
        stopped = True
        check_cancelled()

    monkeypatch.setattr(capcut_export, 'run_media_command', decode)
    with pytest.raises(Stopped, match='Owner stopped'):
        capcut_export._verify_export(output, None, check)


@MEDIA_TOOLS
def test_export_deadline_also_bounds_complete_decode(tmp_path, faststart_mp4, monkeypatch):
    output = tmp_path / 'exported.mp4'
    clock = Clock()
    native_export(monkeypatch, faststart_mp4, clock)

    def decode(_args, _directory, check_cancelled):
        clock.now = 601
        check_cancelled()

    monkeypatch.setattr(capcut_export, 'run_media_command', decode)
    with pytest.raises(RuntimeError, match='no playable MP4 was verified'):
        capcut_export.save_open_capcut_export(output, lambda: None)
