import json
import time
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from automation import capcut_visual as visual
from automation.input import InputRefused


@pytest.mark.parametrize('action', [
    {'action': 'click', 'x': -1, 'y': 1, 'reason': 'bad'},
    {'action': 'click', 'x': float('nan'), 'y': 1, 'reason': 'bad'},
    {'action': 'click', 'x': True, 'y': 1, 'reason': 'bad'},
    {'action': 'key', 'key': 'alt+f4', 'reason': 'bad'},
    {'action': 'key', 'key': 'delete', 'reason': 'bad'},
    {'action': 'type', 'text': 'hello\nworld', 'reason': 'bad'},
    {'action': 'click', 'x': 1, 'y': 2, 'reason': 'bad', 'script': 'bad'},
    {'action': 'shell', 'reason': 'bad'},
    {'action': 'scroll', 'x': 900, 'y': 400, 'amount': 6, 'reason': 'bad'},
    {'action': 'scroll', 'x': 900, 'y': 400, 'amount': True, 'reason': 'bad'},
    {'action': 'scroll', 'x': 900, 'y': 400, 'amount': 0, 'reason': 'bad'},
])
def test_model_output_cannot_escape_bounded_input(action):
    with pytest.raises(InputRefused):
        visual.decision(json.dumps(action))


def test_split_shortcut_and_trim_drag_have_exact_arguments():
    assert visual.decision('{"action":"key","key":"ctrl+b","reason":"Split clip"}')['key'] == 'ctrl+b'
    assert visual.decision(json.dumps(dict(action='drag', x=900, y=750, to_x=600, to_y=750,
                                          reason='Trim end')))['to_x'] == 600


def session():
    value = object.__new__(visual.CapCutSession)
    value.pid, value.hwnd, value.target = 42, 24, visual.InputTarget(42, 'CapCut')
    value.check = Mock(return_value=42)
    value.geometry = Mock(return_value=(10, 10, 1000, 800))
    return value


@pytest.mark.parametrize('authorized', [False, True])
def test_only_reviewed_episode_can_activate_from_another_app(monkeypatch, authorized):
    value = session()
    value.checkpoint = Mock()
    value.ui = SimpleNamespace(user=SimpleNamespace(ShowWindow=Mock(), SetForegroundWindow=Mock()))
    monkeypatch.setattr(visual.win_controls, 'foreground_window', Mock(side_effect=[99, 24] if authorized else [99]))
    monkeypatch.setattr(visual.win_controls, 'foreground_process', lambda: 9999)
    if authorized:
        value.activate(authorized=True)
        value.ui.user.SetForegroundWindow.assert_called_once_with(24)
    else:
        with pytest.raises(InputRefused, match='Another application'):
            value.activate()
        value.ui.user.SetForegroundWindow.assert_not_called()


def test_stale_or_moved_frames_cannot_send_a_key(monkeypatch):
    value = session()
    key = Mock()
    monkeypatch.setattr(visual, 'press_key', key)
    action = dict(action='key', key='space', reason='Preview')
    for frame in [visual.Frame((10, 10, 1000, 800), time.monotonic() - 31, ''),
                  visual.Frame((11, 10, 1000, 800), time.monotonic(), '')]:
        with pytest.raises(InputRefused):
            value.apply(action, frame)
    key.assert_not_called()


def test_fresh_frame_checks_target_before_keyboard_input(monkeypatch):
    value = session()
    calls = []
    def press(key, target, foreground):
        calls.append((key, target.process_id, foreground()))
    monkeypatch.setattr(visual, 'press_key', press)
    value.apply(dict(action='key', key='ctrl+b', reason='Split'),
                visual.Frame(value.geometry(), time.monotonic(), ''))
    assert calls == [('ctrl+b', 42, 42)]


def test_route_uses_visual_editor_before_plain_chat(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from desktop.app import Window
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    run = Mock()
    monkeypatch.setattr(window, 'start_capcut_visual', run)
    try:
        window.prompt.setPlainText('/capcut trim the test clip to 5 seconds')
        window.send()
        run.assert_called_once_with('trim the test clip to 5 seconds')
        assert window.prompt.toPlainText() == ''
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


@pytest.mark.parametrize('allowed', [True, False])
def test_worker_observes_again_after_input_and_respects_input_settings(monkeypatch, allowed):
    from desktop import capcut_visual as desktop
    capture = SimpleNamespace(frame=Mock(return_value=visual.Frame((0, 0, 100, 100), time.monotonic(), 'AA==')))
    native = SimpleNamespace(activate=Mock(), apply=Mock(), validate_frame=Mock())
    monkeypatch.setattr(desktop, '_capcut_ui', lambda check: nullcontext(object()))
    monkeypatch.setattr(desktop, 'CapCutSession', lambda *a: native)
    answers = iter([dict(action='key', key='space', reason='Play preview'),
                    dict(action='done', verified=True, reason='Preview is playing')])
    def model(provider, model, key, messages, check, emit, **kwargs):
        check()
        assert messages[-1]['content'][1]['type'] == 'image_url'
        emit(json.dumps(next(answers)))
    monkeypatch.setattr(desktop, 'stream_chat', model)
    monkeypatch.setattr(desktop.time, 'sleep', lambda _: None)
    worker = desktop.CapCutVisualWorker('test preview', 'secret', 'test-model', capture,
                                       lambda: None, lambda _: allowed, (42, 24))
    results = []
    worker.result.connect(lambda status, detail: results.append(status))
    worker.run()
    assert results == (['completed'] if allowed else ['cancelled'])
    assert native.apply.call_count == (1 if allowed else 0)
    assert capture.frame.call_count == (2 if allowed else 1)
    assert worker.key == ''


def test_done_must_explicitly_report_verification():
    with pytest.raises(InputRefused):
        visual.decision('{"action":"done","reason":"Probably complete"}')
    assert visual.decision('{"action":"done","verified":false,"reason":"Blocked"}')['verified'] is False


@pytest.mark.parametrize('startup_failure', [False, True])
def test_reviewed_task_reaches_worker_start(tmp_path, monkeypatch, startup_failure):
    from PySide6.QtWidgets import QApplication
    from automation import capcut_export
    from desktop import capcut_visual as desktop
    from desktop.app import Window
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    native = SimpleNamespace(bind_existing=Mock(), pid=42, editor=24)
    monkeypatch.setattr(capcut_export, '_capcut_ui', lambda check: nullcontext(native))
    monkeypatch.setattr('automation.capcut_visual.CapCutSession', lambda *args: SimpleNamespace(activate=Mock()))
    monkeypatch.setattr(window, 'get_key', lambda _: 'test-key')
    monkeypatch.setattr(window, 'selected_model', lambda _: 'test-model')
    monkeypatch.setattr(window.gateway, 'run', lambda action, confirm, start: start())
    worker = SimpleNamespace(progress=Mock(), result=Mock(), finished=Mock(), start=Mock(),
                             isRunning=Mock(return_value=False), deleteLater=Mock(), key='test-key')
    if startup_failure:
        worker.start.side_effect = RuntimeError('start failed')
    monkeypatch.setattr(desktop, 'CapCutVisualWorker', lambda *args: worker)
    try:
        if startup_failure:
            with pytest.raises(RuntimeError, match='start failed'):
                window.start_capcut_visual('Trim the test clip')
            assert window.worker is None
            assert worker.key == ''
            assert window.ai_visual_state == 'idle'
            return
        window.start_capcut_visual('Trim the test clip')
        worker.start.assert_called_once_with()
        assert window.worker_kind == 'capcut_visual'
        assert window.ai_visual_state == 'thinking'
    finally:
        window.worker = None
        window.close()
        window.deleteLater()
        app.processEvents()
