"""Measure the real JARVIS process tree: its CPU, its RAM and its stop time.

The acceptance sheet asks for the CPU and the working set of JARVIS in
each state, and for the time the Emergency Stop takes from the press to
the stop. This script starts the app the way the owner starts it, finds
the **whole process tree** it runs in, and measures that tree.

WHAT IT GETS RIGHT
    * **Interval-based CPU.** `psutil` is asked for the CPU *between two
      readings*. The number of seconds a process has been alive is
      cumulative CPU time, and it is not a percentage; this script never
      reports one as the other.
    * **The whole tree.** The launcher spawns the application as a child,
      so the app is more than one process. Every descendant is counted,
      and the tree's CPU is the sum of its members.
    * **The real press.** The stop is measured by sending the real
      Ctrl+Alt+J to the app and waiting for the app itself to say that it
      has stopped.

STATES
    idle        the window is on the screen and nothing is happening
    background  the window is hidden, which is the background listening
                state
    stop        the Emergency Stop, from the key press to the app
                reporting that it has stopped

The states that need a microphone, a provider account or an hour of
runtime are **not** measured here, and the report says so.

Usage:
    VERIFY_JARVIS.cmd --runtime
    VERIFY_JARVIS.cmd --runtime --state stop
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

#: How long the Emergency Stop is given before it is called unanswered.
STOP_BUDGET_SECONDS = 5.0

#: The text the app shows when it has stopped.
STOPPED_TEXT = 'STOPPED'

KEYEVENTF_KEYUP = 0x0002
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_J = 0x4A


class _KeyInput(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD),
                ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong))]


class _InputUnion(ctypes.Union):
    _fields_ = [('ki', _KeyInput), ('padding', ctypes.c_byte * 24)]


class _Input(ctypes.Structure):
    _anonymous_ = ('value',)
    _fields_ = [('type', wintypes.DWORD), ('value', _InputUnion)]


def user32():
    """The Windows user interface library."""
    return ctypes.WinDLL('user32', use_last_error=True)


def send_keys(keys):
    """Send the keys, as a human's keyboard does."""
    events = []
    for key in keys:
        events.append(_Input(type=1, value=_InputUnion(
            ki=_KeyInput(wVk=key, wScan=0, dwFlags=0, time=0, dwExtraInfo=None))))
    for key in reversed(keys):
        events.append(_Input(type=1, value=_InputUnion(
            ki=_KeyInput(wVk=key, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=None))))
    library = user32()
    library.SendInput(len(events), (  _Input * len(events))(*events), ctypes.sizeof(_Input))


def unlock_foreground():
    """Let this process take the foreground, the way a human's Alt press does."""
    send_keys([VK_MENU])


# ── the process tree ─────────────────────────────────────────────────────────

def psutil_module():
    try:
        import psutil
    except ImportError:
        raise SystemExit('psutil is needed to measure the runtime. It is in requirements.txt.')
    return psutil


def app_processes():
    """The JARVIS processes: the launcher and every descendant of it."""
    psutil = psutil_module()
    found = []
    for process in psutil.process_iter(['pid', 'name', 'cmdline', 'create_time']):
        try:
            cmdline = ' '.join(process.info.get('cmdline') or [])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if 'main.py' in cmdline and 'measure_runtime' not in cmdline:
            found.append(process)
    return found


def newest_app():
    """The app that was started last.

    An older instance may still be running — the launcher can be stopped
    while its child carries on — and the newest one is the one this run
    started.
    """
    psutil = psutil_module()
    processes = app_processes()
    if not processes:
        return None
    try:
        return max(processes, key=lambda process: process.create_time())
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return processes[-1]


def stop_tree(processes):
    """Stop the app and everything under it.

    Stopping the launcher alone leaves its child running, and the next
    run would then measure the wrong instance.
    """
    for process in processes:
        try:
            process.terminate()
        except Exception:
            pass
    time.sleep(3)
    for process in processes:
        try:
            if process.is_running():
                process.kill()
        except Exception:
            pass


def tree_of(process):
    """The JARVIS process tree: the launcher, the app and every descendant.

    The launcher is the app's *parent*, and the app is a child of it, so
    the tree is built upwards as well as downwards. A process tree that
    leaves the launcher out is not the tree that JARVIS runs in.
    """
    psutil = psutil_module()
    tree = [process]
    frontier = [process]
    while frontier:
        parent = frontier.pop()
        try:
            children = parent.children(recursive=False)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            children = []
        for child in children:
            tree.append(child)
            frontier.append(child)
    try:
        parent = process.parent()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        parent = None
    if parent is not None and parent.pid != os.getpid():
        try:
            command = ' '.join(parent.cmdline())
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            command = ''
        if 'launch.py' in command or 'main.py' in command:
            tree.insert(0, parent)
    return tree


def sample_tree(processes, seconds, label=''):
    """The tree's mean and peak CPU, and its working set, over the window.

    The CPU of every member is asked for between two readings, so the
    numbers are percentages of one core and not seconds of CPU time.
    Each member is reported on its own as well, so the process that is
    costing the machine can be named.
    """
    psutil = psutil_module()
    handles = []
    for process in processes:
        try:
            handles.append([process, process.cpu_percent(interval=None), []])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not handles:
        return {}
    readings = []
    working_set = 0
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(0.5)
        total = 0.0
        for entry in handles:
            process = entry[0]
            try:
                value = process.cpu_percent(interval=None)
                entry[2].append(value)
                total += value
                working_set = max(working_set, process.memory_info().rss / (1024 * 1024))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        readings.append(total)
    if not readings:
        return {}
    members = []
    for process, _, values in handles:
        if not values:
            continue
        try:
            command = process.cmdline()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            command = []
        members.append({
            'pid': process.pid,
            'name': ' '.join(command[-1:]) or str(process.pid),
            'mean_cpu_percent': round(sum(values) / len(values), 1),
            'peak_cpu_percent': round(max(values), 1),
        })
    return {
        'state': label,
        'processes': len(handles),
        'mean_cpu_percent': round(sum(readings) / len(readings), 1),
        'peak_cpu_percent': round(max(readings), 1),
        'working_set_mb': round(working_set, 1),
        'seconds': seconds,
        'members': members,
    }


def stability_run(minutes, interval=60):
    """Keep the app running and sample it every interval.

    The reading of each interval is the CPU **between two readings**, so
    the numbers are percentages of one core. The seconds of CPU the
    process has used in total are a different number, and they are never
    reported as a percentage.
    """
    psutil = psutil_module()
    launcher = launch_app()
    intervals = []
    try:
        app = wait_for_app()
        if app is None:
            return {'state': 'stability', 'error': 'the app did not start'}, []
        time.sleep(8)
        tree = tree_of(app)
        handles = []
        for process in tree:
            try:
                handles.append((process, process.cpu_percent(interval=None)))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        end = time.monotonic() + minutes * 60
        while time.monotonic() < end:
            time.sleep(min(interval, max(1.0, end - time.monotonic())))
            total = 0.0
            working_set = 0
            alive = 0
            for process, _ in handles:
                try:
                    total += process.cpu_percent(interval=None)
                    working_set = max(working_set, process.memory_info().rss / (1024 * 1024))
                    alive += 1
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            intervals.append({
                'at': round((minutes * 60) - (end - time.monotonic()), 1),
                'cpu_percent': round(total, 1),
                'working_set_mb': round(working_set, 1),
                'processes_alive': alive,
            })
            print(f"  +{intervals[-1]['at']:>5.0f}s  CPU {intervals[-1]['cpu_percent']:>5} %  "
                  f"RAM {intervals[-1]['working_set_mb']:>6} MB  "
                  f"processes alive {alive}", flush=True)
        still_running = all(process.is_running() for process, _ in handles)
        summary = {'state': 'stability', 'minutes': minutes,
                   'intervals': len(intervals), 'still_running': still_running,
                   'mean_cpu_percent': round(
                       sum(row['cpu_percent'] for row in intervals) / len(intervals), 1)
                   if intervals else 0,
                   'peak_working_set_mb': max(
                       (row['working_set_mb'] for row in intervals), default=0)}
        return summary, intervals
    finally:
        launcher.terminate()
        try:
            launcher.wait(timeout=15)
        except subprocess.TimeoutExpired:
            launcher.kill()


# ── the window ───────────────────────────────────────────────────────────────

def app_window(process):
    """The visible top-level window of a process."""
    library = user32()
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(hwnd, _):
        if not library.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        library.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == process.pid:
            found.append(hwnd)
        return True

    library.EnumWindows(collect, 0)
    return found[0] if found else 0


def bring_forward(handle):
    """Bring a window to the front and wait for it to be there."""
    library = user32()
    unlock_foreground()
    library.ShowWindow(handle, 9)          # SW_RESTORE
    library.SetForegroundWindow(handle)
    time.sleep(0.8)
    return library.GetForegroundWindow() == handle


def hide_window(handle):
    """Hide a window, which is the background state."""
    user32().ShowWindow(handle, 0)         # SW_HIDE
    time.sleep(0.5)


def window_says_stopped(handle):
    """Whether the app's own window reports that it has stopped."""
    try:
        from automation import uia
        automation = uia.load_client()
        from System import IntPtr
        from System.Windows.Automation import TreeScope, Condition
        root = automation.FromHandle(IntPtr(handle))
        controls = root.FindAll(TreeScope.Descendants, Condition.TrueCondition)
        for index in range(min(controls.Count, 400)):
            try:
                child = controls[index]
                name = str(child.Current.Name or '')
            except Exception:
                continue
            if name.startswith(STOPPED_TEXT):
                return name
    except Exception:
        return ''
    return ''


def stop_count():
    """How many times the app has recorded an Emergency Stop."""
    try:
        import sqlite3
        from core.runtime_profile import data_directory
        store = Path(data_directory()) / 'history.sqlite3'
        if not store.is_file():
            return 0
        with sqlite3.connect(f'file:{store}?mode=ro', uri=True, timeout=5) as db:
            row = db.execute("""SELECT COUNT(*) FROM tasks
                                WHERE kind='emergency_stop'""").fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0


# ── the run ──────────────────────────────────────────────────────────────────

def app_python():
    """The interpreter the app itself runs with.

    The checkout's own `.venv` carries the runtime dependencies, so the
    app is started with that one when it is there. The system Python may
    have the test packages and not the ones the app needs.
    """
    venv = ROOT / '.venv' / 'Scripts' / 'python.exe'
    if venv.is_file():
        return str(venv)
    return sys.executable


def launch_app():
    """Start the app the way the owner starts it."""
    env = dict(os.environ)
    env.pop('JARVIS_AZURE_LIVE_AUDIO', None)
    return subprocess.Popen([app_python(), str(ROOT / 'scripts' / 'launch.py'),
                             '--dev-data'], cwd=str(ROOT), env=env)


def wait_for_app(seconds=45):
    """The app's process, once it is up."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        process = newest_app()
        if process is not None:
            return process
        time.sleep(1.0)
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', default='idle',
                        help='idle, background, stop, stability or restart')
    parser.add_argument('--seconds', type=int, default=25,
                        help='how long to sample for')
    parser.add_argument('--minutes', type=int, default=60,
                        help='how long the stability run lasts')
    parser.add_argument('--json', default='', help='write the numbers here')
    args = parser.parse_args(argv)

    if os.name != 'nt':
        print('The runtime measurement is Windows only.')
        return 2

    launcher = launch_app()
    results = []
    intervals = []
    tree = []
    try:
        app = wait_for_app()
        if app is None:
            print('FAIL: the app did not start.')
            return 1
        time.sleep(6)
        tree = tree_of(app)
        print(f'the app is running in {len(tree)} process(es)', flush=True)

        if args.state == 'stability':
            summary, intervals = stability_run(args.minutes)
            results.append(summary)
            print()
            print('the app was still running at the end: '
                  f'{summary.get("still_running")}', flush=True)
        elif args.state == 'restart':
            handle = app_window(app)
            if handle:
                bring_forward(handle)
            print('stopping the app the way the owner would ...', flush=True)
            for process in tree:
                try:
                    process.terminate()
                except Exception:
                    pass
            time.sleep(4)
            gone = not any(process.is_running() for process in tree)
            print('the app stopped:', gone, flush=True)
            second = launch_app()
            try:
                back = wait_for_app()
                results.append({'state': 'restart', 'stopped_cleanly': gone,
                                'came_back': back is not None})
                print('the app came back:', back is not None, flush=True)
            finally:
                second.terminate()
                try:
                    second.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    second.kill()
        elif args.state == 'stop':
            handle = app_window(app)
            if not handle or not bring_forward(handle):
                print('FAIL: the app did not come to the front.')
                return 1
            before = stop_count()
            started = time.perf_counter()
            send_keys([VK_CONTROL, VK_MENU, VK_J])
            observed = ''
            deadline = time.monotonic() + STOP_BUDGET_SECONDS
            while time.monotonic() < deadline:
                observed = window_says_stopped(handle)
                if observed or stop_count() > before:
                    break
                time.sleep(0.01)
            elapsed = (time.perf_counter() - started) * 1000
            recorded = stop_count() > before
            results.append({
                'state': 'emergency stop, key press to the app recording it',
                'milliseconds': round(elapsed, 1),
                'observed': observed or ('the app wrote the emergency stop to its history'
                                         if recorded else
                                         'the app did not record a stop'),
                'answered': bool(observed or recorded),
            })
        else:
            handle = app_window(app)
            if handle:
                if args.state == 'background':
                    hide_window(handle)
                else:
                    bring_forward(handle)
            print(f'sampling {args.state} for {args.seconds} seconds ...', flush=True)
            results.append(sample_tree(tree, args.seconds, args.state))
    finally:
        # The launcher alone is not enough: its child carries on without it.
        stop_tree(tree)
        launcher.terminate()
        try:
            launcher.wait(timeout=15)
        except subprocess.TimeoutExpired:
            launcher.kill()

    print()
    print('| State | Processes | CPU (percent of one core, mean) | CPU (peak) | RAM (working set) |')
    print('| --- | --- | --- | --- | --- |')
    for row in results:
        if 'milliseconds' in row:
            print(f"| {row['state']} | — | — | — | {row['milliseconds']} ms |")
        else:
            print(f"| {row.get('state', '?')} | {row.get('processes', '?')} | "
                  f"{row.get('mean_cpu_percent', '—')} % | "
                  f"{row.get('peak_cpu_percent', '—')} % | "
                  f"{row.get('working_set_mb', '—')} MB |")
    for row in results:
        for member in row.get('members', []):
            print(f"  member: pid {member['pid']} {member['name']}: "
                  f"{member['mean_cpu_percent']} % mean, "
                  f"{member['peak_cpu_percent']} % peak")
    for row in results:
        if 'milliseconds' in row:
            print()
            print(f"the stop: {row['milliseconds']} ms; the app said: {row['observed']!r}")
    print()
    print('The voice, the browser, the coding and the CapCut states need a '
          'microphone, a provider account, an API key or a test project. They '
          'are not measured here.')

    if args.json:
        destination = Path(args.json)
        if not destination.is_absolute():
            destination = ROOT / destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump({'results': results, 'intervals': intervals}, handle, indent=1)
        print(f'Written to {destination}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
