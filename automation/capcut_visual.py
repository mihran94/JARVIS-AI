"""Bounded visual editing of one foreground CapCut window, with fresh frames."""
from dataclasses import dataclass
import json
import math
import time

from automation import win_controls
from automation.input import InputRefused, InputTarget, click_at, drag_between, press_key, type_text, scroll
from security.policy import Stopped

KEYS = {'space', 'left', 'right', 'home', 'end', 'ctrl+a', 'enter', 'ctrl+b', 'ctrl+z', 'ctrl+y', 'escape'}
KINDS = {'click', 'drag', 'scroll', 'key', 'type', 'done'}


def decision(text):
    text = text.strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0]
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        raise InputRefused('The visual editor returned an invalid action.') from None
    if not isinstance(value, dict) or value.get('action') not in KINDS:
        raise InputRefused('The visual editor requested an unsupported action.')
    fields = {'click': {'x', 'y'}, 'drag': {'x', 'y', 'to_x', 'to_y'},
              'scroll': {'x', 'y', 'amount'}, 'key': {'key'}, 'type': {'text'}, 'done': {'verified'}}[value['action']]
    if set(value) != fields | {'action', 'reason'}:
        raise InputRefused('The visual action has missing or unexpected fields.')
    if not isinstance(value['reason'], str) or not 1 <= len(value['reason']) <= 400:
        raise InputRefused('The visual action needs a short explanation.')
    if value['action'] == 'done' and type(value['verified']) is not bool:
        raise InputRefused('The visual review must state whether the goal was verified.')
    for name in fields & {'x', 'y', 'to_x', 'to_y'}:
        if type(value[name]) not in (int, float) or not math.isfinite(value[name]) or not 0 <= value[name] <= 1000:
            raise InputRefused('The visual target is outside the captured CapCut window.')
    if value['action'] == 'key' and value['key'] not in KEYS:
        raise InputRefused('That shortcut is unavailable for visual editing.')
    if value['action'] == 'scroll' and (type(value['amount']) is not int or not 1 <= abs(value['amount']) <= 5):
        raise InputRefused('Visual scrolling requires one to five steps up or down.')
    if value['action'] == 'type' and (not isinstance(value['text'], str)
            or not 1 <= len(value['text']) <= 240 or any(ord(c) < 32 for c in value['text'])):
        raise InputRefused('Enter a short, single-line caption without control characters.')
    return value


@dataclass(frozen=True)
class Frame:
    geometry: tuple
    captured: float
    image: str


class CapCutSession:
    """Native input stays inside the same process, window and client rectangle."""
    def __init__(self, ui, checkpoint, approved_target=None):
        self.ui = ui
        self.checkpoint = checkpoint
        ui.bind_existing()
        self.pid, self.hwnd = ui.pid, ui.editor
        if approved_target is not None and (self.pid, self.hwnd) != approved_target:
            raise InputRefused('The approved CapCut window changed before the task started.')
        import psutil
        process = psutil.Process(self.pid)
        self.started = process.create_time()
        self.executable = process.exe()
        self.target = InputTarget(self.pid, 'CapCut')

    def activate(self, *, authorized=False):
        import os
        self.checkpoint()
        if win_controls.foreground_window() == self.hwnd:
            return
        if not authorized and win_controls.foreground_process() not in (None, os.getpid()):
            raise InputRefused('Another application took focus before CapCut editing started.')
        self.ui.user.ShowWindow(self.hwnd, 9)
        self.ui.user.SetForegroundWindow(self.hwnd)
        deadline = time.monotonic() + 0.75
        while win_controls.foreground_window() != self.hwnd:
            self.checkpoint()
            if time.monotonic() >= deadline:
                raise InputRefused('Windows did not activate the approved CapCut editor.')
            if not authorized and win_controls.foreground_process() not in (None, os.getpid()):
                raise InputRefused('Another application took focus before CapCut editing started.')
            self.ui.user.SetForegroundWindow(self.hwnd)
            time.sleep(0.01)

    def geometry(self):
        import ctypes
        from ctypes import wintypes
        user = self.ui.user
        user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user.GetClientRect.restype = wintypes.BOOL
        user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        user.ClientToScreen.restype = wintypes.BOOL
        rect, origin = wintypes.RECT(), wintypes.POINT()
        if not user.GetClientRect(self.hwnd, ctypes.byref(rect)) or not user.ClientToScreen(self.hwnd, ctypes.byref(origin)):
            raise InputRefused('CapCut client geometry is unavailable.')
        return origin.x, origin.y, rect.right, rect.bottom

    def check(self):
        import psutil
        self.checkpoint()
        process = psutil.Process(self.pid)
        if (process.create_time() != self.started or process.exe() != self.executable
                or win_controls.foreground_window() != self.hwnd
                or win_controls.window_process(self.hwnd) != self.pid
                or not self.ui.user.IsWindowEnabled(self.hwnd)):
            raise InputRefused('CapCut focus or process changed. No further input was sent.')
        return self.pid

    def validate_frame(self, frame):
        pid = self.check()
        age = time.monotonic() - frame.captured
        if not 0 <= age <= 30 or self.geometry() != frame.geometry:
            raise InputRefused('The CapCut frame is stale or the window moved. Observe it again.')
        return pid

    def apply(self, action, frame, *, allowed=None):
        import ctypes
        from ctypes import wintypes
        kind = action['action']
        input_kind = 'keyboard' if kind in {'key', 'type'} else 'mouse'

        def guard():
            pid = self.validate_frame(frame)
            if allowed is not None and not allowed(input_kind):
                raise Stopped('CapCut input is disabled in Mouse & Keyboard settings.')
            return pid

        guard()
        left, top, width, height = frame.geometry

        def point(x, y):
            return left + round(x * (width - 1) / 1000), top + round(y * (height - 1) / 1000)

        def guard_at(x, y):
            guard()
            hit = self.ui.user.WindowFromPoint(wintypes.POINT(x, y))
            root = self.ui.user.GetAncestor(hit, 2)
            if root != self.hwnd:
                owner = self.ui.user.GetAncestor(hit, 3)
                raise InputRefused(f'The visual target at {x},{y} is covered by another window '
                                   f'(root {root}, owner {owner}, process {win_controls.window_process(hit)}; '
                                   f'approved {self.hwnd}, process {self.pid}).')
            return self.pid

        if kind in {'click', 'drag', 'scroll'}:
            start = point(action['x'], action['y'])
            guard_at(*start)
            if kind == 'drag':
                end = point(action['to_x'], action['to_y'])
                guard_at(*end)
                drag_between(start, end, self.target, foreground=guard)
            else:
                if not self.ui.user.SetCursorPos(*start):
                    raise InputRefused('Windows could not move the mouse.')

                def on_target():
                    guard_at(*start)
                    cursor = wintypes.POINT()
                    if not self.ui.user.GetCursorPos(ctypes.byref(cursor)) or (cursor.x, cursor.y) != start:
                        raise InputRefused('The cursor moved before the click.')
                    return self.pid

                if kind == 'scroll':
                    scroll(action['amount'], self.target, foreground=on_target)
                else:
                    click_at(*start, self.target, foreground=on_target)
        elif kind == 'key':
            press_key(action['key'], self.target, foreground=guard)
        elif kind == 'type':
            type_text(action['text'], self.target, foreground=guard)
