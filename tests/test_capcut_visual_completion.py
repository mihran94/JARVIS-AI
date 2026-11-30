"""A visual task needs a current observation even when it is ready to finish."""
import json
import time
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from automation.capcut_visual import Frame
from automation.input import InputRefused
from desktop import capcut_visual as desktop
from security.policy import Stopped


def run_worker(monkeypatch, answers, *, check=lambda: None, after_reply=None,
               validate_frame=None):
    native = SimpleNamespace(activate=Mock(), apply=Mock(),
                             validate_frame=validate_frame or Mock())
    capture = SimpleNamespace(frame=Mock(side_effect=lambda _: Frame(
        (0, 0, 100, 100), time.monotonic(), 'AA==')))
    monkeypatch.setattr(desktop, '_capcut_ui', lambda _: nullcontext(object()))
    monkeypatch.setattr(desktop, 'CapCutSession', lambda *args: native)
    monkeypatch.setattr(desktop.time, 'sleep', lambda _: None)
    replies = iter(answers)

    def model(provider, model, key, messages, checkpoint, emit):
        emit(json.dumps(next(replies)))
        if after_reply is not None:
            after_reply()

    provider = Mock(side_effect=model)
    monkeypatch.setattr(desktop, 'stream_chat', provider)
    worker = desktop.CapCutVisualWorker('Trim the test clip', 'test-key', 'test-model',
        capture, check, lambda _: True, (42, 24))
    results = []
    worker.result.connect(lambda status, detail: results.append((status, detail)))
    worker.run()
    assert worker.key == ''
    return results, native, capture, provider


def done():
    return {'action': 'done', 'verified': True, 'reason': 'The requested edit is visible.'}


def test_stop_after_provider_reply_cannot_complete_task(monkeypatch):
    stopped = False

    def stop():
        nonlocal stopped
        stopped = True

    def check():
        if stopped:
            raise Stopped('Stopped while waiting for the visual review.')

    results, native, _, _ = run_worker(monkeypatch, [done()], check=check, after_reply=stop)
    assert results[0][0] == 'cancelled'
    native.apply.assert_not_called()


@pytest.mark.parametrize('problem', ['CapCut focus changed.', 'The CapCut frame is stale.'])
def test_changed_or_stale_final_frame_cannot_complete_task(monkeypatch, problem):
    changed = False

    def invalidate():
        nonlocal changed
        changed = True

    def validate(frame):
        if changed:
            raise InputRefused(problem)

    results, native, _, _ = run_worker(monkeypatch, [done()], after_reply=invalidate,
                                      validate_frame=validate)
    assert results == [('failed', problem)]
    native.apply.assert_not_called()


def test_invalid_frame_is_not_sent_to_provider(monkeypatch):
    invalid = Mock(side_effect=InputRefused('The captured window is no longer approved.'))
    results, native, _, provider = run_worker(monkeypatch, [done()], validate_frame=invalid)
    assert results[0][0] == 'failed'
    provider.assert_not_called()
    native.apply.assert_not_called()


def test_twelfth_action_gets_a_final_observation(monkeypatch):
    actions = [{'action': 'key', 'key': 'right', 'reason': 'Move to the requested frame.'}] * 12
    results, native, capture, provider = run_worker(monkeypatch, [*actions, done()])
    assert results[0][0] == 'completed'
    assert native.apply.call_count == 12
    assert capture.frame.call_count == provider.call_count == 13


def test_final_observation_cannot_send_a_thirteenth_action(monkeypatch):
    actions = [{'action': 'key', 'key': 'right', 'reason': 'Move to the requested frame.'}] * 13
    results, native, capture, provider = run_worker(monkeypatch, actions)
    assert results[0][0] == 'failed'
    assert '12-action limit' in results[0][1]
    assert native.apply.call_count == 12
    assert capture.frame.call_count == provider.call_count == 13


def test_frame_keeps_capture_time_when_gui_delivery_is_delayed():
    captured = time.monotonic() - 31

    def deliver(request):
        request.update(image='AA==', captured=captured)
        request['event'].set()

    capture = SimpleNamespace(requested=SimpleNamespace(emit=deliver))
    session = SimpleNamespace(hwnd=24, check=Mock(),
                              geometry=Mock(return_value=(0, 0, 100, 100)))
    frame = desktop.CapCutCapture.frame(capture, session)
    assert frame.captured == captured
    assert time.monotonic() - frame.captured > 30
