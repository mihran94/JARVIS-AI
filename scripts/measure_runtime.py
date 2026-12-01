"""Measure the CPU and the RAM of the running JARVIS, in one named state.

The acceptance sheet asks for the CPU and the working set of the app in
each state: idle, continuous voice, background listening, an active task,
and the Emergency Stop. The owner reads those numbers off their own
machine; this script measures the states that can be measured without a
person, so the table is filled from a command and not from a memory.

WHAT IT DOES
    * launches the app from this checkout with a disposable profile,
    * waits for it to settle,
    * samples the CPU and the working set for the requested time,
    * prints the mean, the peak and the working set, and
    * closes the app it started.

WHAT IT IS NOT
    It does not measure voice. Continuous voice and background listening
    need a microphone and a speaker, so they are the owner's to measure.
    The Emergency Stop is measured by the source-level guard in
    `tests/test_emergency_stop_latency.py`, and by the owner from the
    press to the stop.

Usage:
    python scripts/measure_runtime.py --state idle --seconds 30
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def find_process(pattern):
    """The first running process whose command line carries the pattern."""
    try:
        import psutil
    except ImportError:
        return None
    for process in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            cmdline = ' '.join(process.info.get('cmdline') or [])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if pattern in cmdline and 'measure_runtime' not in cmdline:
            return process
    return None


def sample(process, seconds):
    """The mean and the peak CPU, and the working set, over the window."""
    try:
        import psutil
    except ImportError:
        raise SystemExit('psutil is needed to measure the runtime. It is in requirements.txt.')
    process.cpu_percent(interval=None)
    handle = psutil.Process(process.pid)
    readings = []
    working_set = 0
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(1.0)
        try:
            readings.append(handle.cpu_percent(interval=None))
            working_set = max(working_set, handle.memory_info().rss / (1024 * 1024))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            break
    if not readings:
        return {'mean_cpu_percent': 0.0, 'peak_cpu_percent': 0.0,
                'working_set_mb': round(working_set, 1)}
    return {'mean_cpu_percent': round(sum(readings) / len(readings), 1),
            'peak_cpu_percent': round(max(readings), 1),
            'working_set_mb': round(working_set, 1)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', default='idle',
                        help='the name of the state being measured')
    parser.add_argument('--seconds', type=int, default=30,
                        help='how long to sample for')
    parser.add_argument('--attach', default='',
                        help='measure a running app instead of starting one; '
                             'the text to look for in the command line')
    parser.add_argument('--json', default='', help='write the numbers here')
    parser.add_argument('--offscreen', action='store_true',
                        help='measure the app with no window on the screen; the '
                             'sheet asks for the window that the owner sees')
    args = parser.parse_args(argv)

    child = None
    if args.attach:
        process = find_process(args.attach)
        if process is None:
            print(f'BLOCKED: no running app matches {args.attach!r}.')
            return 2
    else:
        env = dict(os.environ)
        env.pop('JARVIS_AZURE_LIVE_AUDIO', None)
        if args.offscreen:
            env['QT_QPA_PLATFORM'] = 'offscreen'
        print(f'Starting the app from {ROOT} ...', flush=True)
        child = subprocess.Popen([sys.executable, str(ROOT / 'main.py'), '--dev-data'],
                                 cwd=str(ROOT), env=env)
        # The window needs a moment to appear before it can be measured.
        time.sleep(12)
        process = find_process(str(ROOT / 'main.py'))
        if process is None:
            child.terminate()
            print('BLOCKED: the app did not stay running.')
            return 2

    try:
        numbers = sample(process, args.seconds)
    finally:
        if child is not None:
            child.terminate()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()

    numbers['state'] = args.state
    numbers['seconds'] = args.seconds
    print(json.dumps(numbers, indent=1))
    if args.json:
        destination = Path(args.json)
        if not destination.is_absolute():
            destination = ROOT / destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(numbers, handle, indent=1)
        print(f'Written to {destination}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
