import json
from types import SimpleNamespace
from unittest.mock import Mock
from contextlib import nullcontext

import pytest
from PySide6.QtCore import QObject, Signal

from desktop import episode_native as native


@pytest.mark.parametrize('color,expected', [([0, 1, .09], False), ([1, 1, 1], False),
    ([0, 0, 0], False), ([.1, .7, .9], True), ([0, .3, 1], True)])
def test_cyan_style_distinguishes_green_and_monochrome(color, expected):
    assert native.cyan_style({'styles': [{'stroke': {'color': color}}]}) is expected


def test_fresh_draft_is_distinguished_from_previous_import_attempt(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    root = tmp_path / 'CapCut/User Data/Projects/com.lveditor.draft'
    source = tmp_path / 'source.mp4'
    data = {'materials': {'videos': [{'path': str(source)}]},
            'tracks': [{'type': 'video', 'segments': [{'material_id': 'video'}]}]}
    paths = []
    for name in ('old-attempt', 'fresh'):
        path = root / name / 'draft_content.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(data), encoding='utf-8')
        paths.append(path)
    with pytest.raises(RuntimeError, match='Several'):
        native.project_for_source(source, lambda: None, timeout=0)
    assert native.project_for_source(source, lambda: None, timeout=0, exclude={paths[0]})[0] == paths[1]


def test_capture_runs_on_editing_thread_without_gui_queue(monkeypatch):
    import threading
    from desktop import capcut_visual as visual
    geometry = (100, 50, 640, 360)
    threads = []
    def pixels(rectangle):
        assert rectangle == geometry
        threads.append(threading.get_ident())
        return bytes(640 * 360 * 4)
    monkeypatch.setattr(visual, 'visible_pixels', pixels)
    session = SimpleNamespace(check=Mock(), geometry=Mock(return_value=geometry))
    capture = visual.CapCutCapture()
    frames = []
    worker = threading.Thread(target=lambda: frames.append(capture.frame(session)))
    worker.start()
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert threads and threads[0] != threading.get_ident()
    assert frames[0].geometry == geometry and frames[0].image
    assert session.check.call_count == 3
    capture.deleteLater()


@pytest.mark.parametrize('geometry', [(-1, 0, 100, 100), (0, 0, 0, 1), (0, 0, 8193, 10), (0, 0, 5000, 5000)])
def test_capture_rejects_invalid_rectangles_before_windows_calls(geometry):
    from automation.capcut_capture import visible_pixels
    with pytest.raises(ValueError):
        visible_pixels(geometry)


def test_native_visual_worker_is_created_on_gui_thread_and_joined(monkeypatch, qt_application_session):
    import threading
    import time
    from PySide6.QtCore import QThread
    class Worker(QThread):
        result = Signal(str, str)
        progress = Signal(str)
        def __init__(self, *args, **kwargs):
            super().__init__(args[7])
            assert QThread.currentThread() == qt_application_session.thread()
            self.key = 'test-key'
        def run(self):
            self.result.emit('completed', 'Observed editable title')
    monkeypatch.setattr(native, 'CapCutVisualWorker', Worker)
    bridge = native.EpisodeNativeVisual()
    results = []
    thread = threading.Thread(target=lambda: results.append(bridge.perform('goal', 'key', 'model',
        lambda: None, lambda kind: True, (42, 24), lambda text: None)))
    thread.start()
    deadline = time.monotonic() + 3
    while thread.is_alive() and time.monotonic() < deadline:
        qt_application_session.processEvents()
        time.sleep(.01)
    thread.join(timeout=1)
    assert results == ['Observed editable title']
    assert not thread.is_alive()
    bridge.deleteLater()


def test_episode_worker_keeps_qobject_connect_method(tmp_path):
    from PySide6.QtWidgets import QMainWindow
    from desktop.episode_worker import EpisodeWorker
    window = QMainWindow()
    window.store, window.root = object(), tmp_path
    window.policy = SimpleNamespace(ticket=lambda: object())
    worker = EpisodeWorker(window, connect='flow')
    assert callable(worker.connect)  # Required by PySide6 6.8 signal connections.
    worker.progress.connect(lambda text: None)
    worker.deleteLater()
    window.deleteLater()


@pytest.mark.parametrize('changed_media', [False, True])
@pytest.mark.parametrize('resume', [False, True])
@pytest.mark.parametrize('blue', [False, True])
def test_native_title_must_be_saved_without_changing_media_before_bound_export(tmp_path, monkeypatch, changed_media, resume, blue):
    source, output = tmp_path / 'source.mp4', tmp_path / 'final.mp4'
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    path = tmp_path / 'CapCut/User Data/Projects/com.lveditor.draft/partial/draft_content.json'
    path.parent.mkdir(parents=True)
    video = {'type': 'video', 'segments': [{'material_id': 'video'}]}
    before = {'duration': 8_000_000, 'tracks': [video], 'materials': {'videos': [{'path': str(source)}]}}
    path.write_text(json.dumps(before), encoding='utf-8')
    after = {'duration': 8_000_000, 'tracks': [video, {'type': 'text', 'segments': [
        {'material_id': 'title', 'target_timerange': {'start': 0, 'duration': 3_000_000}}]}],
        'materials': {'texts': [{'id': 'title', 'content': json.dumps({'text': 'KAAVALAN AI',
            'styles': [{'fill': {'solid': {'color': [.1, .7, .9] if blue else [1, 1, 1]}}}]})}]}}
    if changed_media:
        after['tracks'][0] = {'type': 'video', 'segments': []}
    class Worker(QObject):
        result = Signal(str, str)
        progress = Signal(str)
        def __init__(self, *args, **kwargs):
            super().__init__()
        def run(self):
            path.write_text(json.dumps(after), encoding='utf-8')
            self.result.emit('completed', 'Observed the title')
    monkeypatch.setattr(native, 'CapCutVisualWorker', Worker)
    prepare = Mock(return_value=(42, 24))
    export = Mock()
    monkeypatch.setattr(native, 'prepare_capcut_project', prepare)
    monkeypatch.setattr(native, 'project_for_source', lambda *args, **kwargs: (path, before))
    monkeypatch.setattr(native, 'save_open_capcut_export', export)
    monkeypatch.setattr(native, 'probe', lambda _: SimpleNamespace(duration=8, has_audio=True))
    monkeypatch.setattr(native, '_capcut_ui', lambda _: nullcontext(SimpleNamespace(bind_existing=Mock(), pid=42, editor=24)))
    def run():
        return native.native_episode_edit(source, output, {'series': 'KAAVALAN AI'}, lambda: None,
            'capcut.exe', object(), 'test-key', 'model', lambda text: None, lambda kind: True,
            existing_project=path.parent if resume else None)
    if not blue:
        with pytest.raises(RuntimeError, match='cyan/blue style'):
            run()
        export.assert_not_called()
    elif changed_media:
        with pytest.raises(RuntimeError, match='video or audio track'):
            run()
        export.assert_not_called()
    else:
        assert run()['title'] == 'KAAVALAN AI'
        assert export.call_args.kwargs == {'expected_target': (42, 24)}
    if resume:
        prepare.assert_not_called()


def test_resuming_unrelated_project_never_edits_or_exports(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    folder = tmp_path / 'CapCut/User Data/Projects/com.lveditor.draft/other'
    folder.mkdir(parents=True)
    (folder / 'draft_content.json').write_text(json.dumps({'materials': {'videos': [{'path': str(tmp_path / 'unrelated.mp4')}]}}))
    edit, export = Mock(), Mock()
    monkeypatch.setattr(native, 'save_open_capcut_export', export)
    with pytest.raises(ValueError, match='different source'):
        native.native_episode_edit(tmp_path / 'source.mp4', tmp_path / 'final.mp4', {}, lambda: None,
            '', None, 'key', 'model', print, lambda _: True, visual_editor=edit, existing_project=folder)
    edit.assert_not_called()
    export.assert_not_called()
