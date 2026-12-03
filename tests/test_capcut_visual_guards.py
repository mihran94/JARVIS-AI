"""Regressions for reviewed CapCut task ownership and input revocation."""
import json
import time
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from automation import capcut_visual as visual
from security.policy import Stopped


def test_capcut_review_preserves_a_worker_started_while_approval_is_open(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from automation import capcut_export
    from desktop import capcut_visual as desktop
    from desktop.app import Window

    app = QApplication.instance()
    window = Window(tmp_path)
    native = SimpleNamespace(bind_existing=Mock(), pid=42, editor=24)
    activate = Mock()
    capture_factory = Mock(return_value=SimpleNamespace(deleteLater=Mock()))
    capcut_worker = SimpleNamespace(
        progress=Mock(), result=Mock(), finished=Mock(), start=Mock(),
        isRunning=Mock(return_value=False), deleteLater=Mock(), key='test-key')
    worker_factory = Mock(return_value=capcut_worker)
    scheduled_worker = object()

    monkeypatch.setattr(capcut_export, '_capcut_ui', lambda check: nullcontext(native))
    monkeypatch.setattr(visual, 'CapCutSession', lambda *args: SimpleNamespace(activate=activate))
    monkeypatch.setattr(desktop, 'CapCutCapture', capture_factory)
    monkeypatch.setattr(desktop, 'CapCutVisualWorker', worker_factory)
    monkeypatch.setattr(window, 'get_key', lambda _: 'test-key')
    monkeypatch.setattr(window, 'selected_model', lambda _: 'test-model')

    def approve_after_scheduled_task_starts(action):
        # A modal approval processes timers, including scheduled news work.
        window.worker = scheduled_worker
        window.worker_kind = 'news_briefing'
        window.chat_task = 'scheduled-news-task'
        return True

    monkeypatch.setattr(window, 'confirm', approve_after_scheduled_task_starts)
    try:
        # Exercise the real approval gateway and its reviewed start callback.
        with pytest.raises(ValueError, match='(?i)(task|wait|busy|worker)'):
            window.start_capcut_visual('Trim the test clip to five seconds')
        assert window.worker is scheduled_worker
        assert window.worker_kind == 'news_briefing'
        assert window.chat_task == 'scheduled-news-task'
        activate.assert_not_called()
        capture_factory.assert_not_called()
        worker_factory.assert_not_called()
        capcut_worker.start.assert_not_called()
    finally:
        window.worker = None
        window.close()
        window.deleteLater()
        app.processEvents()


@pytest.mark.parametrize('revoke_at', ['before_review', 'during_review', 'during_task'])
def test_disabled_capcut_plugin_never_authorizes_visual_control(tmp_path, monkeypatch, revoke_at):
    from PySide6.QtWidgets import QApplication
    from automation import capcut_export
    from desktop import capcut_visual as desktop
    from desktop.app import Window

    app = QApplication.instance()
    window = Window(tmp_path)
    native = SimpleNamespace(bind_existing=Mock(), pid=42, editor=24)
    key = Mock(return_value='test-key')
    activate = Mock()
    worker = SimpleNamespace(progress=Mock(), result=Mock(), finished=Mock(), start=Mock(),
                             isRunning=Mock(return_value=False), deleteLater=Mock())
    factory = Mock(return_value=worker)
    monkeypatch.setattr(capcut_export, '_capcut_ui', lambda _: nullcontext(native))
    monkeypatch.setattr(visual, 'CapCutSession', lambda *args: SimpleNamespace(activate=activate))
    monkeypatch.setattr(desktop, 'CapCutVisualWorker', factory)
    monkeypatch.setattr(window, 'get_key', key)
    monkeypatch.setattr(window, 'selected_model', lambda _: 'test-model')

    def approve(action):
        if revoke_at == 'during_review':
            window.store.set('plugin:CapCut', False)
        return True

    monkeypatch.setattr(window, 'confirm', approve)
    try:
        if revoke_at == 'before_review':
            window.store.set('plugin:CapCut', False)
            with pytest.raises(ValueError, match='CapCut'):
                window.start_capcut_visual('Trim the test clip')
            key.assert_not_called()
            native.bind_existing.assert_not_called()
        elif revoke_at == 'during_review':
            with pytest.raises(Stopped, match='CapCut'):
                window.start_capcut_visual('Trim the test clip')
        else:
            window.start_capcut_visual('Trim the test clip')
            worker.start.assert_called_once()
            check = factory.call_args.args[4]
            window.store.set('plugin:CapCut', False)
            with pytest.raises(Stopped, match='CapCut'):
                check()
        if revoke_at != 'during_task':
            activate.assert_not_called()
            factory.assert_not_called()
    finally:
        window.worker = None
        window.close()
        window.deleteLater()
        app.processEvents()


def _native_session():
    """Keep the real apply method; substitute only native window observations."""
    session = object.__new__(visual.CapCutSession)
    session.pid, session.hwnd = 42, 24
    session.target = visual.InputTarget(session.pid, 'CapCut')
    session.check = Mock(return_value=session.pid)
    session.geometry = Mock(return_value=(10, 10, 1000, 800))
    session.activate = Mock()
    cursor = [0, 0]

    def position(x, y):
        cursor[:] = [x, y]
        return True

    def read_cursor(pointer):
        pointer._obj.x, pointer._obj.y = cursor
        return True

    session.ui = SimpleNamespace(user=SimpleNamespace(
        WindowFromPoint=Mock(return_value=session.hwnd),
        GetAncestor=Mock(return_value=session.hwnd),
        SetCursorPos=Mock(side_effect=position),
        GetCursorPos=Mock(side_effect=read_cursor)))
    return session


@pytest.mark.parametrize('action,native_name,input_kind', [
    pytest.param(dict(action='key', key='space', reason='Preview'),
                 'press_key', 'keyboard', id='key'),
    pytest.param(dict(action='type', text='A caption', reason='Caption'),
                 'type_text', 'keyboard', id='text'),
    pytest.param(dict(action='click', x=500, y=500, reason='Select the clip'),
                 'click_at', 'mouse', id='click'),
    pytest.param(dict(action='drag', x=800, y=700, to_x=500, to_y=700, reason='Trim'),
                 'drag_between', 'mouse', id='drag'),
    pytest.param(dict(action='scroll', x=800, y=400, amount=-2, reason='Reveal text styles'),
                 'scroll', 'mouse', id='scroll'),
])
@pytest.mark.parametrize('revoke_at', ['before_apply', 'native_dispatch'])
def test_revoked_input_never_dispatches_after_visual_planning(
        monkeypatch, action, native_name, input_kind, revoke_at):
    from desktop import capcut_visual as desktop

    session = _native_session()
    permission = {'mouse': True, 'keyboard': True}
    dispatched = []
    apply = session.apply

    def apply_after_planning(action, frame, **kwargs):
        if revoke_at == 'before_apply':
            permission[input_kind] = False
        return apply(action, frame, **kwargs)

    session.apply = apply_after_planning

    def native_input(*args, foreground, **kwargs):
        # This is the final foreground callback used by the real native
        # input helper, immediately before its SendInput operation.
        if revoke_at == 'native_dispatch':
            permission[input_kind] = False
        foreground()
        dispatched.append(input_kind)

    native_boundary = Mock(side_effect=native_input)
    monkeypatch.setattr(visual, native_name, native_boundary)
    monkeypatch.setattr(desktop, '_capcut_ui', lambda check: nullcontext(object()))
    monkeypatch.setattr(desktop, 'CapCutSession', lambda *args: session)
    monkeypatch.setattr(desktop.time, 'sleep', lambda _: None)
    capture = SimpleNamespace(frame=Mock(side_effect=lambda _: visual.Frame(
        session.geometry(), time.monotonic(), 'AA==')))
    answers = iter([action, dict(action='done', verified=True, reason='Observed result')])

    def model(provider, model, key, messages, check, emit, **kwargs):
        check()
        emit(json.dumps(next(answers)))

    monkeypatch.setattr(desktop, 'stream_chat', model)
    worker = desktop.CapCutVisualWorker(
        'Edit the test clip', 'test-key', 'test-model', capture,
        lambda: None, lambda kind: permission[kind], (session.pid, session.hwnd))
    outcomes = []
    worker.result.connect(lambda status, text: outcomes.append(status))

    worker.run()

    assert dispatched == []
    assert outcomes == ['cancelled']
    if revoke_at == 'before_apply':
        native_boundary.assert_not_called()
        session.ui.user.SetCursorPos.assert_not_called()
    else:
        native_boundary.assert_called_once()
