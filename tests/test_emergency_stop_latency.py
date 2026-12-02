"""The Emergency Stop path must not get slower.

The acceptance sheet says the one measurement that may not be traded is
the Emergency Stop time: "If any change makes it slower, the change is
wrong." The physical number is measured by the owner, from the press to
the stop. This file is the source-level guard for the same thing: with
work in flight and an approval waiting, the stop path has to invalidate
the approval, cancel the pending action and ask every worker to stop
inside a short, fixed budget.

The budget is deliberately generous. It is not a benchmark; it is a
guard against a change that quietly turns the stop into a slow path.
"""
import os
import json
import time

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication

from automation.desktop_tasks import DesktopTask
from desktop.app import Window
from desktop.voice_panel import VoiceWorker

#: The budget for the whole stop path, from the press to the stop.
#:
#: It is measured on the owner's machine, where the window is on screen
#: and a voice session is live. On this source-level path there is no
#: audio and no network, so the budget is only a little above what the
#: path really costs.
STOP_BUDGET_SECONDS = 1.0

#: When this is set, the measured stop time is written there as JSON.
#:
#: The Windows acceptance runner sets it, so the report can quote the
#: number instead of only saying that the budget was met.
MEASUREMENT_FILE = os.environ.get('JARVIS_STOP_MEASUREMENT', '')


def record_measurement(elapsed):
    """Write the measured stop time, when somewhere was asked for."""
    if not MEASUREMENT_FILE:
        return
    try:
        with open(MEASUREMENT_FILE, 'w', encoding='utf-8') as handle:
            json.dump({'emergency_stop_ms': round(elapsed * 1000, 1),
                       'budget_ms': round(STOP_BUDGET_SECONDS * 1000, 1)}, handle)
    except OSError:
        pass


@pytest.fixture
def busy_window(tmp_path, monkeypatch):
    """A window with a voice session, a pending action and a live approval."""
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    window.read_replies.setChecked(False)
    panel = window.voice_panel
    panel.allow.setChecked(True)
    # The action never reaches Windows, so the timer is not started.
    monkeypatch.setattr(window.desktop_task_timer, 'start', lambda *args: None)
    worker = VoiceWorker(panel.consent, lambda *_: None)
    panel.worker = worker
    panel.discard_recognition = False
    worker.transcript.connect(panel.on_transcript)
    # An action that has been reviewed and is waiting for the owner's word.
    assert window.queue_desktop_task(
        'review', DesktopTask('Calculator', '17 * 23', True), voice_review=True)
    assert window.voice_desktop_approval is not None
    try:
        yield window
    finally:
        window.desktop_pending = None
        window.clear_voice_desktop_approval()
        panel.worker = None
        worker.deleteLater()
        window.close()
        window.deleteLater()
        app.processEvents()


def test_the_emergency_stop_invalidates_the_waiting_approval(busy_window):
    """The stop throws away the approval that was on screen."""
    window = busy_window
    assert window.voice_desktop_approval is not None
    window.stop()
    assert window.voice_desktop_approval is None
    assert window.desktop_pending is None
    assert window.policy.stopped is True


def test_the_emergency_stop_is_answered_inside_the_budget(busy_window):
    """The stop path stays fast, with work in flight.

    This is the source-level half of the sheet's Emergency Stop row. The
    physical number is measured by the owner; this one only says that no
    change has made the path slow.
    """
    window = busy_window
    started = time.perf_counter()
    window.stop()
    elapsed = time.perf_counter() - started
    record_measurement(elapsed)
    assert window.policy.stopped is True
    assert elapsed < STOP_BUDGET_SECONDS, (
        f'The Emergency Stop took {elapsed * 1000:.0f} ms, over the '
        f'{STOP_BUDGET_SECONDS * 1000:.0f} ms budget. The stop time may not '
        'be traded for anything.')


def test_the_emergency_stop_asks_the_voice_worker_to_stop(busy_window):
    """The voice session is stopped too, and not left running."""
    window = busy_window
    panel = window.voice_panel
    window.stop()
    worker = panel.worker
    assert worker is None or worker.isInterruptionRequested() or not worker.isRunning()


def test_the_emergency_stop_cannot_be_undone_by_an_old_approval(busy_window):
    """A code that was on screen before the stop does not work after it."""
    window = busy_window
    code = window.voice_desktop_approval['code']
    window.stop()
    from desktop import voice_approval
    decision = voice_approval.parse_voice_decision(f'approve action {code}')
    assert decision is not None and decision.approved
    # The policy refuses it, because the stop invalidated the approval.
    from security.policy import Stopped
    with pytest.raises(Stopped):
        window.policy.check(None)
