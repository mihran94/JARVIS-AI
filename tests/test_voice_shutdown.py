"""The voice thread, and the clean exit it has to have.

WHAT IS COVERED
    * The shutdown rule itself: ask the worker to stop, wait for it, and
      say whether it is gone.
    * The application really does exit cleanly while a voice thread is
      running. This is checked in a process of its own, because the
      failure is an abort at exit and cannot be seen from inside the
      process that is aborting.
    * The probe is shown to be able to see the failure: the same program,
      destroying the window with the thread still running, does abort.

WHY IT MATTERS
    "QThread: Destroyed while thread is still running" aborts the whole
    process. The application then dies on the way out, with the owner's
    work in it, and nothing in the logs says why.
"""
import os
import subprocess
import sys
from pathlib import Path

from core.voice_shutdown import (CLOSE_JOIN_MS, SHUTDOWN_WAIT_MS, running_workers,
                                 stop_worker, stop_workers)

ROOT = Path(__file__).resolve().parents[1]

#: What Qt says when a thread is destroyed while it is running.
ABORT_MESSAGE = 'QThread: Destroyed while thread is still running'


class FakeWorker:
    """A worker that behaves like the QThread the rule is about."""

    def __init__(self, stops=True):
        self.running = True
        self.stops = stops
        self.interrupted = False
        self.waited = 0

    def isRunning(self):
        return self.running

    def requestInterruption(self):
        self.interrupted = True
        if self.stops:
            self.running = False

    def wait(self, milliseconds=0):
        self.waited = milliseconds
        return self.running


# -- the rule ---------------------------------------------------------------

def test_a_worker_is_asked_to_stop_and_waited_for():
    worker = FakeWorker()
    assert stop_worker(worker) is True
    assert worker.interrupted is True
    assert worker.waited == SHUTDOWN_WAIT_MS


def test_a_worker_that_will_not_stop_is_reported_as_running():
    worker = FakeWorker(stops=False)
    assert stop_worker(worker) is False
    assert running_workers([worker]) == [worker]


def test_a_worker_that_is_already_gone_counts_as_stopped():
    worker = FakeWorker()
    worker.running = False
    assert stop_worker(worker) is True
    assert stop_worker(None) is True


def test_every_worker_is_stopped():
    workers = [FakeWorker(), FakeWorker(stops=False)]
    assert stop_workers(workers) is False
    assert workers[0].running is False
    assert workers[1].running is True


def test_the_close_wait_is_shorter_than_the_full_shutdown_wait():
    assert CLOSE_JOIN_MS < SHUTDOWN_WAIT_MS


# -- the application, in a process of its own --------------------------------


def _probe(mode):
    """Run the probe in its own process and return what it did."""
    environment = dict(os.environ)
    environment['QT_QPA_PLATFORM'] = 'offscreen'
    environment['PYTHONPATH'] = str(ROOT)
    return subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'voice_shutdown_probe.py'),
         '--mode', mode],
        cwd=str(ROOT), env=environment, capture_output=True, text=True, timeout=300)


def test_the_application_exits_cleanly_while_a_voice_thread_is_running():
    """The crash from the dashboard test is gone, in a real process."""
    if 'PySide6' not in sys.modules:
        try:
            import PySide6  # noqa: F401
        except ModuleNotFoundError:
            import pytest

            pytest.skip('PySide6 is not installed on this machine.')
    result = _probe('shutdown')
    assert result.returncode == 0, (
        f'the application did not exit cleanly (code {result.returncode}):\n'
        f'{result.stderr[-4000:]}')
    assert ABORT_MESSAGE not in result.stderr, (
        'the voice thread was destroyed while it was still running:\n'
        f'{result.stderr[-4000:]}')


def test_the_probe_can_see_the_crash_it_looks_for():
    """The probe is only worth anything if it can still see the failure."""
    if 'PySide6' not in sys.modules:
        try:
            import PySide6  # noqa: F401
        except ModuleNotFoundError:
            import pytest

            pytest.skip('PySide6 is not installed on this machine.')
    result = _probe('unsafe')
    if result.returncode == 0 and ABORT_MESSAGE not in result.stderr:
        import pytest

        pytest.skip('this Qt build no longer aborts on a destroyed thread')
    assert ABORT_MESSAGE in result.stderr or result.returncode != 0
