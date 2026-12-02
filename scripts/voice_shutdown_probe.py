"""Prove that the application exits cleanly while a voice thread is running.

WHAT THIS IS
    A small program of its own that starts the voice worker with a
    recogniser that blocks, closes the window the way the tests do, and
    exits. It is the "QThread: Destroyed while thread is still running"
    crash, deliberately, in a process that can be watched.

WHAT IT PROVES
    * mode "shutdown": the process exits with code 0 and says nothing
      about a thread being destroyed while it was running.
    * mode "unsafe": the window is destroyed with the voice thread
      still running. The process is expected to abort, which is how the
      probe is shown to be able to see the failure at all.

Nothing is recorded and no microphone is opened: the recogniser is a
stub that only waits.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from threading import Event

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def run(mode: str) -> int:
    from PySide6.QtWidgets import QApplication

    from desktop.app import Window

    app = QApplication.instance() or QApplication([])
    window = Window(tempfile.mkdtemp(prefix='jarvis-voice-probe-'))
    voice = window.voice_panel
    release = Event()

    class Recognizer:
        def wait_for_wake_phrase(self, timeout):
            release.wait(30)
            return '', ''

        def recognize_once(self, timeout):
            return ''

        def stop(self):
            pass

    voice._recognizer_factory = lambda *_: Recognizer()
    voice.allow.setChecked(True)
    voice.listen('continuous')
    # Let the worker really start, so the crash is the real one.
    for _ in range(200):
        app.processEvents()
        if voice.worker is not None and voice.worker.isRunning():
            break
    release.set()
    if mode == 'unsafe':
        # The window is destroyed with the voice thread still running.
        window.deleteLater()
        app.processEvents()
        return 0
    # The ordinary way out: stop, close, shut the voice down, and
    # only then let the window go. The close itself is deferred while a
    # voice thread is running, so the shutdown is what makes it safe.
    window.stop()
    window.close()
    window.shutdown_voice_workers()
    window.deleteLater()
    app.processEvents()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('shutdown', 'unsafe'), default='shutdown')
    arguments = parser.parse_args(argv)
    return run(arguments.mode)


if __name__ == '__main__':
    sys.exit(main())
