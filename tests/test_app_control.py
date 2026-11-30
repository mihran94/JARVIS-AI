from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from automation import app_control
from automation.input import InputRefused
from security.policy import Stopped


def test_focus_waits_for_approval_owner(monkeypatch):
    states = iter([None, None, app_control.os.getpid()])
    monkeypatch.setattr(app_control, '_application', lambda _: 'CalculatorApp.exe')
    monkeypatch.setattr(app_control.win_controls, 'foreground_process', lambda: next(states))
    monkeypatch.setattr(app_control.time, 'sleep', lambda _: None)
    activate = Mock()
    monkeypatch.setattr(app_control, 'activate_window', activate)
    app_control.focus_selected(42, 'Calculator')
    activate.assert_called_once_with(42, title='Calculator')


def test_focus_never_steals_from_another_app(monkeypatch):
    monkeypatch.setattr(app_control, '_application', lambda _: 'CalculatorApp.exe')
    monkeypatch.setattr(app_control.win_controls, 'foreground_process', lambda: 999999)
    activate = Mock()
    monkeypatch.setattr(app_control, 'activate_window', activate)
    app_control.focus_selected(42, 'Calculator')
    activate.assert_not_called()


def test_calculator_frame_requires_system_host_and_exact_title(monkeypatch, tmp_path):
    from automation import windows
    monkeypatch.setattr(app_control, '_application', Mock(side_effect=InputRefused('blocked')))
    monkeypatch.setattr(windows, 'system_app_directory', lambda: tmp_path)
    process = SimpleNamespace(name=lambda: 'ApplicationFrameHost.exe',
                              exe=lambda: str(tmp_path / 'ApplicationFrameHost.exe'))
    monkeypatch.setattr(app_control.psutil, 'Process', lambda _: process)
    assert app_control._window_application(42, 'Calculator') == 'ApplicationFrameHost.exe'
    with pytest.raises(InputRefused):
        app_control._window_application(42, 'Settings')
    process.exe = lambda: str(tmp_path / 'fake' / 'ApplicationFrameHost.exe')
    with pytest.raises(InputRefused):
        app_control._window_application(42, 'Calculator')


def item(name, kind, *, automation_id='', password=False, pid=42):
    return SimpleNamespace(Current=SimpleNamespace(
        Name=name, AutomationId=automation_id, ProcessId=pid, IsEnabled=True,
        IsOffscreen=False, IsPassword=password,
        ControlType=SimpleNamespace(ProgrammaticName=f'ControlType.{kind}'),
    ))


def test_calculator_frame_only_accepts_its_verified_child_pid():
    seven = item('Seven', 'Button', pid=84)
    other = item('Seven', 'Button', pid=85)
    assert app_control._usable(seven, 42) is None
    token = app_control._calculator_frame_pids.set((42, 84))
    try:
        assert app_control._usable(seven, 42) == ('Seven', '', 'Button')
        assert app_control._usable(other, 42) is None
        assert app_control._usable(seven, 43) is None
    finally:
        app_control._calculator_frame_pids.reset(token)
    assert app_control._usable(seven, 42) is None


@pytest.fixture
def published(monkeypatch):
    controls = []
    check = Mock()
    pattern = Mock()

    @contextmanager
    def app(pid, title):
        assert (pid, title) == (42, 'Test window')
        yield controls, check

    monkeypatch.setattr(app_control, '_foreground_app', app)
    monkeypatch.setattr(app_control.win_controls, 'foreground_process', lambda: 42)
    monkeypatch.setattr(app_control, '_control_pattern', lambda *_args, **_options: pattern)
    return controls, check, pattern


def test_inspection_excludes_passwords_and_other_processes(published):
    controls, _, _ = published
    controls.extend([item('Draft', 'Edit'), item('Password', 'Edit', password=True),
                     item('Wrong window', 'Button', pid=84)])
    result = app_control.see_controls(42, 'Test window')
    assert 'Draft' in result
    assert 'Password' not in result
    assert 'Wrong window' not in result


def test_click_refuses_ambiguity_and_honours_cancellation(published):
    controls, check, pattern = published
    controls.extend([item('Review', 'Button', automation_id='one'),
                     item('Review', 'Button', automation_id='two')])
    with pytest.raises(InputRefused, match='ambiguous'):
        app_control.use_control(42, 'Test window', 'Review')
    with pytest.raises(Stopped):
        app_control.use_control(42, 'Test window', 'Review', 'one',
                                checkpoint=Mock(side_effect=Stopped('Stopped')))
    pattern.Invoke.assert_not_called()
    assert 'invoked' in app_control.use_control(42, 'Test window', 'Review', 'one')
    check.assert_called()
    pattern.Invoke.assert_called_once_with()


def test_field_edit_checks_the_actual_value(published):
    controls, _, pattern = published
    controls.append(item('Draft', 'Edit'))
    pattern.Current.IsReadOnly = False
    value = 'வணக்கம், ready'
    pattern.Current.Value = value
    assert 'verified' in app_control.use_control(42, 'Test window', 'Draft', text=value)
    pattern.SetValue.assert_called_once_with(value)
    pattern.Current.Value = 'unchanged'
    with pytest.raises(InputRefused, match='did not verify'):
        app_control.use_control(42, 'Test window', 'Draft', text=value)


def test_keyboard_refuses_to_type_into_an_unfocused_field(published, monkeypatch):
    controls, _, _ = published
    field = item('Draft', 'Edit')
    field.Current.HasKeyboardFocus = False
    controls.append(field)
    send = Mock()
    monkeypatch.setattr(app_control.desktop_input, 'type_text', send)
    with pytest.raises(InputRefused, match='Focus the selected field'):
        app_control.keyboard_input(42, 'Test window', 'Draft', text='draft')
    send.assert_not_called()


def test_mouse_refuses_a_covered_control_before_moving(published, monkeypatch):
    controls, _, _ = published
    button = item('Review', 'Button')
    button.GetClickablePoint = lambda: SimpleNamespace(X=30, Y=40)
    controls.append(button)
    monkeypatch.setattr(app_control, '_point_hits', lambda *_: False)
    send = Mock()
    mouse = SimpleNamespace(SetCursorPos=Mock())
    monkeypatch.setattr(app_control.ctypes, 'windll', SimpleNamespace(user32=mouse), raising=False)
    monkeypatch.setattr(app_control.desktop_input, 'click_at', send)
    with pytest.raises(InputRefused, match='covered or has moved'):
        app_control.mouse_click(42, 'Test window', 'Review')
    mouse.SetCursorPos.assert_not_called()
    send.assert_not_called()


@pytest.fixture
def notepad(published, monkeypatch):
    import sys

    controls, guard, pattern = published
    editor = item('Text editor', 'Document', automation_id='TextEditor')
    editor.Current.ClassName = 'RichEditD2DPT'
    editor.Current.HasKeyboardFocus = True
    editor.Current.NativeWindowHandle = 55
    editor.GetRuntimeId = Mock(return_value=[42, 9])
    editor.GetCurrentPattern = Mock(return_value=pattern)
    pattern.Current.VerticallyScrollable = True
    pattern.Current.VerticalScrollPercent = 25
    controls.append(editor)
    monkeypatch.setattr(app_control, '_application', lambda _: 'notepad.exe')
    monkeypatch.setattr(app_control, '_windows_notepad', lambda pid: pid == 42)
    monkeypatch.setattr(app_control.win_controls, 'foreground_window', lambda: 44)
    monkeypatch.setattr(app_control.win_controls, 'focused_editor', lambda: 55)
    monkeypatch.setitem(sys.modules, 'System.Windows.Automation', SimpleNamespace(
        ScrollPattern=SimpleNamespace(Pattern=1),
        ScrollAmount=SimpleNamespace(NoAmount=0, SmallIncrement=1, SmallDecrement=-1)))
    return editor, guard, pattern


def scroll_editor(**kwargs):
    return app_control.scroll_control(42, 'Test window', 'Text editor', 'TextEditor',
                                      scroll_target='44/55/42/9', **kwargs)


@pytest.mark.parametrize('direction,before,after,increment', [
    ('up', 50, 40, -1), ('down', 25, 30, 1)])
def test_notepad_scroll_observes_exact_editor(notepad, direction, before, after, increment):
    editor, guard, pattern = notepad
    targets = set()
    assert 'scroll_target=44/55/42/9' in app_control.see_controls(
        42, 'Test window', scroll_targets=targets)
    assert targets == {(42, 'Test window', 'Text editor', 'TextEditor', '44/55/42/9')}
    pattern.Current.VerticalScrollPercent = before
    pattern.Scroll.side_effect = lambda *_: setattr(pattern.Current, 'VerticalScrollPercent', after)
    assert f'from {before}% to {after}%' in scroll_editor(direction=direction)
    pattern.Scroll.assert_called_once_with(0, increment)


@pytest.mark.parametrize('direction,edge', [('up', 0), ('down', 100)])
def test_notepad_boundary_has_no_dispatch(notepad, direction, edge):
    _, _, pattern = notepad
    pattern.Current.VerticalScrollPercent = edge
    assert 'Already at the requested boundary' in scroll_editor(direction=direction)
    pattern.Scroll.assert_not_called()


@pytest.mark.parametrize('change', ['process', 'window', 'control', 'focus', 'native', 'kind'])
def test_notepad_rejects_wrong_target_before_dispatch(notepad, monkeypatch, change):
    editor, guard, pattern = notepad
    if change == 'process':
        monkeypatch.setattr(app_control, '_windows_notepad', lambda _: False)
    elif change == 'window':
        monkeypatch.setattr(app_control.win_controls, 'foreground_window', lambda: 66)
    elif change == 'control':
        editor.GetRuntimeId.return_value = [42, 10]
    elif change == 'focus':
        editor.Current.HasKeyboardFocus = False
    elif change == 'native':
        monkeypatch.setattr(app_control.win_controls, 'focused_editor', lambda: 66)
    else:
        editor.Current.ControlType.ProgrammaticName = 'ControlType.Edit'
        editor.Current.AutomationId = 'Find'
    with pytest.raises(InputRefused):
        scroll_editor(direction='down')
    pattern.Scroll.assert_not_called()


@pytest.mark.parametrize('change', ['window', 'runtime', 'focus', 'position', 'range'])
def test_dispatched_scroll_rejects_changed_readback(notepad, change):
    editor, guard, pattern = notepad

    def dispatch(*_):
        pattern.Current.VerticalScrollPercent = 35
        if change == 'window':
            guard.side_effect = InputRefused('Window changed')
        elif change == 'runtime':
            editor.GetRuntimeId.return_value = [42, 10]
        elif change == 'focus':
            editor.Current.HasKeyboardFocus = False
        elif change == 'position':
            pattern.Current.VerticalScrollPercent = float('nan')
        else:
            pattern.Current.VerticallyScrollable = False

    pattern.Scroll.side_effect = dispatch
    with pytest.raises(app_control.ScrollUnverified, match='dispatched.*verification unavailable'):
        scroll_editor(direction='down')
    pattern.Scroll.assert_called_once_with(0, 1)


@pytest.mark.parametrize('during_readback', [False, True])
def test_notepad_checkpoint_stops_before_input_or_readback(notepad, during_readback):
    _, _, pattern = notepad

    def check():
        if not during_readback or pattern.Scroll.called:
            raise Stopped('Stop')

    with pytest.raises(Stopped):
        scroll_editor(direction='down', checkpoint=check)
    assert pattern.Scroll.call_count == int(during_readback)


def test_scroll_dispatch_exception_has_unknown_receipt(notepad):
    _, _, pattern = notepad
    pattern.Scroll.side_effect = OSError('provider disconnected')
    with pytest.raises(app_control.ScrollUnverified, match='did not confirm dispatch'):
        scroll_editor(direction='down')
    pattern.Scroll.assert_called_once_with(0, 1)


def test_notepad_executable_must_be_in_trusted_install_location(monkeypatch, tmp_path):
    from automation import windows

    system = tmp_path / 'Windows' / 'System32'
    programs = tmp_path / 'Program Files'
    package = programs / 'WindowsApps' / 'Microsoft.WindowsNotepad_1_x64__8wekyb3d8bbwe'
    monkeypatch.setattr(app_control, '_application', lambda _: 'Notepad.exe')
    monkeypatch.setattr(windows, 'system_app_directory', lambda: system)
    monkeypatch.setenv('ProgramW6432', str(programs))
    for directory, allowed in [(tmp_path, False), (system, True), (package / 'Notepad', True)]:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / 'notepad.exe'
        path.touch()
        monkeypatch.setattr(app_control.psutil, 'Process',
                            lambda _: SimpleNamespace(exe=lambda: str(path)))
        assert app_control._windows_notepad(42) is allowed


def test_pre_dispatch_missing_scroll_provider_is_unavailable(notepad):
    editor, _, pattern = notepad
    editor.GetCurrentPattern.side_effect = RuntimeError('Unsupported pattern')
    with pytest.raises(InputRefused, match='verification is unavailable'):
        scroll_editor(direction='down')
    pattern.Scroll.assert_not_called()


def test_mission_consumes_the_inspection_and_checks_mouse_consent(notepad):
    from core.mission_tools import ToolOutcomeError, build_registry

    _, _, pattern = notepad
    mouse_enabled = True
    registry = build_registry(input_allowed=lambda kind: kind == 'mouse' and mouse_enabled)
    inspect = registry.get('inspect_app_controls').run
    scroll = registry.get('scroll_app_control').run
    window = {'process_id': 42, 'title': 'Test window'}
    args = {**window, 'name': 'Text editor', 'automation_id': 'TextEditor',
            'scroll_target': '44/55/42/9', 'direction': 'down'}
    pattern.Scroll.side_effect = lambda *_: setattr(pattern.Current, 'VerticalScrollPercent', 40)
    inspect(window)
    assert 'from 25% to 40%' in scroll(args, lambda: None)
    with pytest.raises(ToolOutcomeError, match='Inspect the focused'):
        scroll(args, lambda: None)
    inspect(window)
    mouse_enabled = False
    with pytest.raises(ToolOutcomeError, match='No scroll was sent.*disabled'):
        scroll(args, lambda: None)
    pattern.Scroll.assert_called_once_with(0, 1)
