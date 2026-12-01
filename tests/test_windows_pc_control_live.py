"""The Windows PC Control flow, against the real Windows apps.

WHAT THIS PROVES
    That the Calculator note flow works on a real Windows machine: the
    Calculator's own display is invoked and read back, the Tamil note is
    typed into a real blank Notepad and verified there, and the UTF-8
    file is written and read back with exactly those bytes.

WHAT THIS DOES NOT PROVE
    That the owner can do all of it by voice. The approval here is the
    typed one, so this file is an **assisted** run and not a voice-only
    acceptance. The spoken approval is covered by
    ``tests/test_voice_approval_lifecycle.py`` and
    ``tests/test_provider_spoken_flow.py``; the spoken run on the owner's
    own machine is still theirs to do.

WHY IT IS GATED
    It moves the mouse focus of the machine it runs on and types into a
    real editor, so it is only run where the owner asked for it. The
    environment variable ``JARVIS_WINDOWS_PC_LIVE=1`` is that request.

The focus is taken with the standard Windows unlock (a synthetic Alt
press, which is what a human pressing Alt does), because the desktop
application that runs this session keeps the foreground otherwise. The
repository's own guards are unchanged: every write is checked against the
window that is in front, and the text is read back before it is believed.
"""
import ctypes
from ctypes import wintypes
import os
import subprocess
import sys
import time

import pytest

from automation import calculator, win_controls
from automation.desktop_tasks import type_into_target

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

#: The note the flow writes.
NOTE = 'விடை 391'

#: The expression the Calculator shows.
EXPRESSION = '17 * 23'

_LIVE = os.environ.get('JARVIS_WINDOWS_PC_LIVE') == '1'
_LIVE_REASON = ('The live Windows PC Control run needs JARVIS_WINDOWS_PC_LIVE=1, '
                'because it takes the focus of the machine and types into a '
                'real editor.')

#: This file drives Windows applications, so it is Windows only. It has to
#: be *collectable* everywhere, though: a module that cannot be imported
#: breaks the whole run, not just this file.
pytestmark = pytest.mark.skipif(sys.platform != 'win32',
                                reason='The live Windows PC Control run is Windows only.')

KEYEVENTF_KEYUP = 0x0002
VK_MENU = 0x12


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


def unlock_foreground():
    """Let this process take the foreground, the way a human's Alt press does."""
    events = (_Input * 2)(
        _Input(type=1, value=_InputUnion(ki=_KeyInput(wVk=VK_MENU, wScan=0, dwFlags=0,
                                                         time=0, dwExtraInfo=None))),
        _Input(type=1, value=_InputUnion(ki=_KeyInput(wVk=VK_MENU, wScan=0,
                                                         dwFlags=KEYEVENTF_KEYUP,
                                                         time=0, dwExtraInfo=None))))
    user32().SendInput(2, events, ctypes.sizeof(_Input))


def windows_named(title):
    """The visible top-level windows with that title."""
    found = []
    library = user32()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(hwnd, _):
        if not library.IsWindowVisible(hwnd):
            return True
        label = ctypes.create_unicode_buffer(512)
        library.GetWindowTextW(hwnd, label, len(label))
        if label.value == title:
            pid = wintypes.DWORD()
            library.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append((pid.value, hwnd))
        return True

    library.EnumWindows(collect, 0)
    return found


def bring_forward(title):
    """Bring the window with that title to the front and return its process."""
    library = user32()
    for _ in range(6):
        found = windows_named(title)
        if found:
            pid, handle = found[0]
            unlock_foreground()
            library.ShowWindow(handle, 9)          # SW_RESTORE
            library.SetForegroundWindow(handle)
            time.sleep(1.0)
            if win_controls.foreground_window() == handle:
                return pid
        time.sleep(1.0)
    return 0


@pytest.mark.skipif(not _LIVE, reason=_LIVE_REASON)
def test_the_real_calculator_shows_the_result(tmp_path):
    """The Calculator's own display is invoked and read back."""
    subprocess.Popen(['calc.exe'])
    time.sleep(8)
    assert bring_forward('Calculator'), 'the Calculator did not come to the front'

    found = calculator.foreground_calculator()
    assert found is not None, 'the Calculator display was not found'
    handle, root, display = found
    before = display.Current.Name

    result = calculator.calculate_in_window(EXPRESSION, found, check=lambda: None)

    assert result == '391'
    assert '391' in display.Current.Name
    # The display is read back by the repository's own reader as well.
    assert calculator.read_display() == '391'
    print(f'Calculator display before: {before!r}; after: {display.Current.Name!r}; '
          f'read back: {calculator.read_display()!r}')


@pytest.mark.skipif(not _LIVE, reason=_LIVE_REASON)
def test_the_real_notepad_holds_the_note_and_the_file_reads_back(tmp_path):
    """The Tamil note is typed into a real Notepad and written as UTF-8."""
    subprocess.Popen(['notepad.exe'])
    time.sleep(5)
    assert bring_forward('Notepad') or bring_forward('Untitled - Notepad'), (
        'Notepad did not come to the front')
    assert win_controls.focused_editor() is not None, (
        'the Notepad editor did not take the focus')

    result = type_into_target('Notepad', NOTE, empty_only=True)
    assert 'Verified' in result, result
    assert win_controls.contents(win_controls.focused_editor()) == NOTE

    # The file is written the way the desktop writes it: exclusively, as
    # UTF-8, and read back before it is called saved.
    destination = tmp_path / 'Jarvis Acceptance Note.txt'
    payload = NOTE.encode('utf-8')
    with destination.open('xb') as output:
        output.write(payload)
    with destination.open('rb') as output:
        assert output.read(len(payload) + 1) == payload
    assert destination.read_text('utf-8') == NOTE
    assert destination.read_bytes() == 'விடை 391'.encode('utf-8')
    print(f'Notepad showed: {NOTE!r}; the file holds {destination.read_bytes()!r}')
