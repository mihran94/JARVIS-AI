"""A delayed export review stays bound to its original CapCut editor.

These are native-boundary component tests, not physical Windows acceptance.
"""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from automation import capcut_export
from security.policy import Stopped


REVIEWED = (42, 99)


@pytest.fixture
def native(monkeypatch):
    ui = SimpleNamespace(pid=42, editor=99, bound=False)

    def bind():
        ui.bound = True

    ui.bind_existing = Mock(side_effect=bind)
    ui.create_project = Mock()
    ui.export = Mock(side_effect=lambda output: output.write_bytes(b'export fixture'))
    factory = Mock(side_effect=lambda _check: nullcontext(ui))
    media = Mock(return_value=('ffmpeg', 'ffprobe'))
    clock = SimpleNamespace(now=0.0)

    def sleep(seconds):
        clock.now += seconds

    monkeypatch.setattr(capcut_export, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(capcut_export, '_capcut_ui', factory)
    monkeypatch.setattr(capcut_export, 'media_tools', media)
    monkeypatch.setattr(capcut_export, 'time', SimpleNamespace(
        monotonic=lambda: clock.now, sleep=sleep))
    monkeypatch.setattr(capcut_export, '_verify_export',
                        lambda *_args: SimpleNamespace(ok=True))
    return ui, factory, media


def test_matching_reviewed_editor_can_export(tmp_path, native):
    ui, _, _ = native
    output = tmp_path / 'Reviewed.mp4'
    assert capcut_export.save_open_capcut_export(
        output, lambda: None, expected_target=REVIEWED) == output
    ui.bind_existing.assert_called_once_with()
    ui.export.assert_called_once_with(output)
    assert ui.expected_target == REVIEWED


@pytest.mark.parametrize('changed', [(43, 99), (42, 100)])
def test_replaced_editor_is_refused_before_export(tmp_path, native, changed):
    ui, _, _ = native
    ui.pid, ui.editor = changed
    output = tmp_path / 'WrongWindow.mp4'
    with pytest.raises(RuntimeError, match='reviewed CapCut window'):
        capcut_export.save_open_capcut_export(
            output, lambda: None, expected_target=REVIEWED)
    ui.export.assert_not_called()
    assert not output.exists()


def test_cancellation_after_binding_prevents_dispatch(tmp_path, native):
    ui, _, _ = native

    def check():
        if ui.bound:
            raise Stopped('Stopped after binding')

    with pytest.raises(Stopped, match='after binding'):
        capcut_export.save_open_capcut_export(
            tmp_path / 'Stopped.mp4', check, expected_target=REVIEWED)
    ui.bind_existing.assert_called_once_with()
    ui.export.assert_not_called()


def test_import_cannot_reuse_an_existing_window_review(tmp_path, native):
    ui, factory, media = native
    with pytest.raises(ValueError, match='import'):
        capcut_export.save_open_capcut_export(
            tmp_path / 'Imported.mp4', lambda: None,
            source=tmp_path / 'source.mp4', executable='CapCut.exe',
            expected_target=REVIEWED)
    factory.assert_not_called()
    media.assert_not_called()
    ui.create_project.assert_not_called()
    ui.export.assert_not_called()


@pytest.mark.parametrize('invalid', [(42,), (True, 99), (42, '99')])
def test_malformed_reviewed_target_is_refused_before_ui(tmp_path, native, invalid):
    _, factory, _ = native
    with pytest.raises(ValueError, match='reviewed CapCut window'):
        capcut_export.save_open_capcut_export(
            tmp_path / 'Invalid.mp4', lambda: None, expected_target=invalid)
    factory.assert_not_called()


def test_existing_unbound_call_retains_its_behavior(tmp_path, native):
    ui, _, _ = native
    output = tmp_path / 'Legacy.mp4'
    assert capcut_export.save_open_capcut_export(output, lambda: None) == output
    assert not hasattr(ui, 'expected_target')
    ui.export.assert_called_once_with(output)


def test_reviewed_export_refuses_native_path_redirection(tmp_path, native):
    ui, factory, _ = native
    (tmp_path / 'before').mkdir()
    (tmp_path / 'actual').mkdir()
    supplied = tmp_path / 'before' / '..' / 'actual' / 'Redirected.mp4'
    with pytest.raises(ValueError, match='reviewed export folder changed'):
        capcut_export.save_open_capcut_export(
            supplied, lambda: None, expected_target=REVIEWED)
    factory.assert_not_called()
    ui.export.assert_not_called()
    assert not (tmp_path / 'actual' / supplied.name).exists()


def test_unbound_export_keeps_native_path_normalization(tmp_path, native):
    (tmp_path / 'before').mkdir()
    (tmp_path / 'actual').mkdir()
    supplied = tmp_path / 'before' / '..' / 'actual' / 'Legacy.mp4'
    assert capcut_export.save_open_capcut_export(supplied, lambda: None) == supplied.resolve()


def bound_ui(monkeypatch, *, owner=42):
    ui = capcut_export._CapCutExportUI.__new__(capcut_export._CapCutExportUI)
    ui.pid, ui.editor = REVIEWED
    ui.expected_target = REVIEWED
    ui.target = object()
    ui.check = Mock()
    ui.user = Mock()
    ui._open_export = Mock(side_effect=AssertionError('Native export started'))
    monkeypatch.setattr(capcut_export.win_controls, 'window_process', lambda _hwnd: owner)
    return ui


def test_bound_export_does_not_activate_a_reassigned_handle(tmp_path, monkeypatch):
    ui = bound_ui(monkeypatch, owner=77)
    with pytest.raises(RuntimeError, match='reviewed CapCut window'):
        ui.export(tmp_path / 'Reassigned.mp4')
    ui.user.ShowWindow.assert_not_called()
    ui.user.SetForegroundWindow.assert_not_called()
    ui._open_export.assert_not_called()


def test_bound_native_guard_rechecks_editor_ownership(monkeypatch):
    ui = bound_ui(monkeypatch, owner=77)
    ready = Mock(return_value=True)
    with pytest.raises(RuntimeError, match='reviewed CapCut window'):
        ui._guard(ready, 'press the export key')
    ready.assert_not_called()


def test_bound_native_guard_refuses_another_editor_in_the_same_process(monkeypatch):
    ui = bound_ui(monkeypatch)
    ui.user.GetAncestor.return_value = 123
    monkeypatch.setattr(capcut_export.win_controls, 'foreground_window', lambda: 200)
    ready = Mock(return_value=True)
    with pytest.raises(RuntimeError, match='reviewed CapCut window'):
        ui._guard(ready, 'press the export key')
    ready.assert_not_called()


def test_bound_click_does_not_move_cursor_to_a_reassigned_editor(monkeypatch):
    ui = bound_ui(monkeypatch, owner=77)
    locate = Mock(return_value=(10, 20))
    click = Mock()
    monkeypatch.setattr(capcut_export, 'click_at', click)
    with pytest.raises(RuntimeError, match='reviewed CapCut window'):
        ui._click_point(locate, 'click Export')
    locate.assert_not_called()
    ui.user.SetCursorPos.assert_not_called()
    click.assert_not_called()


@pytest.mark.parametrize('form_owner,accepted', [(99, True), (123, False)])
def test_bound_export_form_must_belong_to_the_reviewed_editor(
        monkeypatch, form_owner, accepted):
    ui = bound_ui(monkeypatch)
    ui._popup = lambda: None
    ui.user.GetAncestor.return_value = form_owner
    monkeypatch.setattr(capcut_export.win_controls, 'foreground_window', lambda: 200)
    assert ui._form_ready(200) is accepted


@pytest.mark.parametrize('popup_owner,accepted', [(99, 200), (123, None)])
def test_bound_export_does_not_select_another_editors_popup(
        monkeypatch, popup_owner, accepted):
    ui = bound_ui(monkeypatch)
    ui.user.GetWindow.return_value = 200
    ui.user.IsWindowVisible.return_value = True
    ui.user.GetAncestor.return_value = popup_owner
    ui._title = lambda _hwnd: 'Export-reviewed-clip'
    assert ui._popup() == accepted


def test_legacy_export_form_keeps_existing_matching_rules(monkeypatch):
    ui = bound_ui(monkeypatch)
    ui.expected_target = None
    ui._popup = lambda: None
    ui.user.GetAncestor.return_value = 123
    monkeypatch.setattr(capcut_export.win_controls, 'foreground_window', lambda: 200)
    assert ui._form_ready(200)


def prepared_export_ui(monkeypatch):
    ui = bound_ui(monkeypatch)
    ui.user.IsIconic.return_value = False
    ui._popup = lambda: None
    ui._open_export = lambda: 200
    ui._choose_folder = Mock()
    ui._click = Mock()
    ui._key = Mock()
    ui._guard = Mock()
    ui._type = Mock()
    ui._form_point = lambda _form, coordinate, **_kw: coordinate == capcut_export._EXPORT_BUTTON
    monkeypatch.setattr(capcut_export, 'send_input', lambda events: len(events))
    return ui


def test_reviewed_destination_is_canonical_before_final_export_click(tmp_path, monkeypatch):
    ui = prepared_export_ui(monkeypatch)
    output = tmp_path / 'Reviewed.mp4'
    monkeypatch.setattr(capcut_export, 'new_mp4', lambda _path: tmp_path / 'redirected' / output.name)
    with pytest.raises(ValueError, match='reviewed export folder changed'):
        ui.export(output)
    assert [call.args[1] for call in ui._click.call_args_list] == [capcut_export._NAME_FIELD]


def test_reviewed_destination_must_remain_fresh_before_final_click(tmp_path, monkeypatch):
    ui = prepared_export_ui(monkeypatch)
    output = tmp_path / 'Reviewed.mp4'
    ui._type.side_effect = lambda *_args: output.write_bytes(b'created elsewhere')
    with pytest.raises(ValueError, match='Existing files will not be overwritten'):
        ui.export(output)
    assert [call.args[1] for call in ui._click.call_args_list] == [capcut_export._NAME_FIELD]
    assert output.read_bytes() == b'created elsewhere'


def test_reviewed_export_button_carries_the_final_destination_check(tmp_path, monkeypatch):
    ui = prepared_export_ui(monkeypatch)
    output = tmp_path / 'Reviewed.mp4'
    ui.export(output)
    final = ui._click.call_args
    assert final.args[1] == capcut_export._EXPORT_BUTTON
    check_output = final.kwargs['before_input']
    assert check_output() == output
    output.write_bytes(b'created after the form check')
    with pytest.raises(ValueError, match='Existing files will not be overwritten'):
        check_output()


def test_output_created_after_cursor_movement_prevents_native_export_click(tmp_path, monkeypatch):
    ui = bound_ui(monkeypatch)
    output = tmp_path / 'Reviewed.mp4'
    ui.user.GetAncestor.return_value = ui.editor
    monkeypatch.setattr(capcut_export.win_controls, 'foreground_window', lambda: ui.editor)
    ui._form_ready = lambda _form: True
    ui._form_point = lambda *_args, **_kwargs: (10, 20)

    def move(*_args):
        output.write_bytes(b'created while moving the cursor')
        return True

    def cursor(pointer):
        pointer._obj.x, pointer._obj.y = 10, 20
        return True

    ui.user.SetCursorPos.side_effect = move
    ui.user.GetCursorPos.side_effect = cursor
    dispatched = []

    def native_click(*_args, foreground):
        foreground()
        dispatched.append(True)

    monkeypatch.setattr(capcut_export, 'click_at', native_click)
    with pytest.raises(ValueError, match='Existing files will not be overwritten'):
        ui._click(200, capcut_export._EXPORT_BUTTON, sync=capcut_export._unchecked,
                  before_input=lambda: capcut_export._reviewed_mp4(output))
    assert dispatched == []
    assert output.read_bytes() == b'created while moving the cursor'
