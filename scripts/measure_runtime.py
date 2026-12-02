"""Measure the CPU, the RAM and the Emergency Stop time of the real app.

The acceptance sheet asks for the CPU and the working set of JARVIS in
each state, and for the time the Emergency Stop takes from the press to
the stop. This script opens the real window on the owner's machine and
measures the states it can reach without a human:

    idle          the window is on the screen and nothing is happening
    background    the window is hidden, which is the background listening
                  state
    stop          the Emergency Stop, from the call to the stop being done

The states that need a microphone, a provider account or an hour of
runtime are **not** measured here, and the report says so.

Usage:
    VERIFY_JARVIS.cmd --runtime
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _process_handle(pid):
    """The psutil handle for a process, or None."""
    try:
        import psutil
    except ImportError:
        return None
    try:
        return psutil.Process(pid)
    except Exception:
        return None


def sample(process, seconds, label='', app=None):
    """The mean and the peak CPU, and the working set, over the window.

    The window is kept alive while it is measured: without the event
    loop running, the application is asleep and the CPU reading is
    meaningless.
    """
    if process is None:
        return {}
    process.cpu_percent(interval=None)
    readings = []
    working_set = 0
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(0.5)
        if app is not None:
            app.processEvents()
        try:
            readings.append(process.cpu_percent(interval=None))
            working_set = max(working_set, process.memory_info().rss / (1024 * 1024))
        except Exception:
            break
    if not readings:
        return {}
    return {'state': label, 'mean_cpu_percent': round(sum(readings) / len(readings), 1),
            'peak_cpu_percent': round(max(readings), 1),
            'working_set_mb': round(working_set, 1), 'seconds': seconds}


def measure_stop(window, app):
    """The Emergency Stop, from the call to the stop being done.

    This is the same call the Emergency Stop button and the Ctrl+Alt+J
    shortcut make, on the real window, with a real pending approval and a
    real voice session.
    """
    from desktop.voice_panel import VoiceWorker

    panel = window.voice_panel
    panel.allow.setChecked(True)
    worker = VoiceWorker(panel.consent, lambda *_: None)
    panel.worker = worker
    panel.discard_recognition = False
    worker.transcript.connect(panel.on_transcript)
    try:
        # A spoken request, so that there is something to stop.
        worker.transcript.emit('Gemini, what is the capital of France')
        app.processEvents()
        review = window.voice_desktop_approval
        started = time.perf_counter()
        window.stop()
        app.processEvents()
        elapsed = time.perf_counter() - started
        return {'state': 'emergency stop', 'milliseconds': round(elapsed * 1000, 1),
                'review_was_open': review is not None,
                'stopped': bool(window.policy.stopped),
                'approval_cleared': window.voice_desktop_approval is None}
    finally:
        panel.worker = None
        worker.deleteLater()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=25,
                        help='how long to sample each state for')
    parser.add_argument('--json', default='', help='write the numbers here')
    args = parser.parse_args(argv)

    os.environ.setdefault('QT_QPA_PLATFORM', '')
    for name in ('QT_QPA_PLATFORM',):
        os.environ.pop(name, None)

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from desktop.app import Window

    window = Window(Path(os.environ.get('TEMP', '.')) / 'jarvis-measurement')
    window.show()
    app.processEvents()
    time.sleep(2)
    app.processEvents()

    process = _process_handle(os.getpid())
    results = []

    print(f'sampling idle for {args.seconds} seconds ...', flush=True)
    idle = sample(process, args.seconds, 'idle, window on screen', app=app)
    results.append(idle)

    print('hiding the window and sampling the background state ...', flush=True)
    window.hide()
    app.processEvents()
    time.sleep(1)
    background = sample(process, args.seconds, 'background, window hidden', app=app)
    results.append(background)

    window.show()
    app.processEvents()
    time.sleep(1)

    print('measuring the Emergency Stop ...', flush=True)
    results.append(measure_stop(window, app))

    print()
    print('| State | CPU (percent of one core, mean) | CPU (peak) | RAM (working set) |')
    print('| --- | --- | --- | --- |')
    for row in results:
        if 'milliseconds' in row:
            print(f"| {row['state']} | — | — | {row['milliseconds']} ms |")
        else:
            print(f"| {row['state']} | {row.get('mean_cpu_percent', '—')} % | "
                  f"{row.get('peak_cpu_percent', '—')} % | "
                  f"{row.get('working_set_mb', '—')} MB |")
    print()
    print('The voice and the active-task states need a microphone, a provider '
          'account or an hour of runtime. They are not measured here.')

    payload = {'results': results}
    if args.json:
        destination = Path(args.json)
        if not destination.is_absolute():
            destination = ROOT / destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(payload, handle, indent=1)
        print(f'Written to {destination}')

    try:
        window.close()
        window.deleteLater()
        app.processEvents()
    except Exception:
        pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
