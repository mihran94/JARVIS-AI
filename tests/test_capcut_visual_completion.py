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

    def model(provider, model, key, messages, checkpoint, emit, **kwargs):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        emit(json.dumps(reply))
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


@pytest.mark.parametrize('bad_replies', [1, 2])
def test_invalid_model_action_can_repair_once_without_any_input(monkeypatch, bad_replies):
    invalid = {'action': 'click', 'x': -1, 'y': 5, 'reason': 'Invalid location'}
    results, native, capture, provider = run_worker(monkeypatch, [*([invalid] * bad_replies), done()])
    assert results[0][0] == ('completed' if bad_replies == 1 else 'failed')
    native.apply.assert_not_called()
    assert provider.call_count == capture.frame.call_count == 2


@pytest.mark.parametrize('bad_replies', [1, 2])
def test_incomplete_answer_repair_is_read_only_and_bounded(monkeypatch, bad_replies):
    error = desktop.IncompleteProviderResponse('Incomplete answer')
    results, native, capture, provider = run_worker(monkeypatch, [*([error] * bad_replies), done()])
    assert results[0][0] == ('completed' if bad_replies == 1 else 'failed')
    native.apply.assert_not_called()
    assert capture.frame.call_count == provider.call_count == 2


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


def test_frame_rechecks_geometry_after_capture(monkeypatch):
    monkeypatch.setattr(desktop, 'visible_pixels', lambda _: bytes(100 * 100 * 4))
    session = SimpleNamespace(check=Mock(), geometry=Mock(side_effect=[
        (0, 0, 100, 100), (1, 0, 100, 100)]))
    capture = desktop.CapCutCapture()
    with pytest.raises(RuntimeError, match='window moved'):
        capture.frame(session)
    capture.deleteLater()
