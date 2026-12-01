"""The keyboard controls of the HUD v2 window: F4, Escape and F11.

PR #108 wrote these tests for the M-CORE cockpit, a window that the Sci-Fi
HUD v2 replaced. What the owner has now is what is pinned here, and this
file changes no production code.

`tests/test_prime_interface.py` already presses F4 and Escape. This file
covers the parts that were still open:

* F11 had no coverage at all.
* Escape did not cover the side drawer.
* F4 did not show that it never takes the microphone consent, never starts
  Gemini Live, and never leaves a spoken approval standing.
* The Interrupt control had no coverage.

The keys are pressed for real, the way the owner presses them.
"""
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop.app import Window


def make_window(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    window.showNormal()
    window.enable_omega(smoke=False)
    for _ in range(4):
        app.processEvents()
    return app, window


def press(window, app, key):
    """Press a key on the window, the way the owner presses it."""
    window.activateWindow()
    window.setFocus()
    app.processEvents()
    QTest.keyClick(window, key)
    app.processEvents()


def test_the_three_keys_are_bound_to_the_keys_the_owner_expects(tmp_path):
    app, window = make_window(tmp_path)
    try:
        assert window.prime_shell.mute_shortcut.key().toString() == 'F4'
        assert window.prime_shell.interrupt_shortcut.key().toString() == 'Esc'
        assert window.fullscreen_shortcut.key().toString() == 'F11'
    finally:
        window.close()


def test_f4_mutes_the_microphone_and_never_asks_for_consent(tmp_path, monkeypatch):
    app, window = make_window(tmp_path)
    monkeypatch.setattr(
        window, 'start_automatic_voice',
        lambda: pytest.fail('Unmuting must not start Gemini Live on its own'))
    try:
        assert not window.voice_panel.microphone_muted
        press(window, app, Qt.Key.Key_F4)
        assert window.voice_panel.microphone_muted
        window.prime_shell.refresh_clock()
        assert 'MIC · MUTED' in window.prime_shell.footer_status.text()
        press(window, app, Qt.Key.Key_F4)
        assert not window.voice_panel.microphone_muted
        assert not window.voice_panel.consent.granted
        assert window.voice_panel.worker is None
        assert window.live_voice is None
    finally:
        window.close()


def test_f4_drops_a_pending_spoken_approval(tmp_path, monkeypatch):
    """Muting the microphone withdraws the one-use spoken approval."""
    app, window = make_window(tmp_path)
    reasons = []
    cancel = window.cancel_voice_desktop_approval

    def record(reason):
        reasons.append(reason)
        cancel(reason)

    monkeypatch.setattr(window, 'cancel_voice_desktop_approval', record)
    try:
        press(window, app, Qt.Key.Key_F4)
        assert window.voice_panel.microphone_muted
        assert reasons and 'microphone' in reasons[0].lower()
        assert window.voice_desktop_approval is None
    finally:
        window.close()


def test_escape_closes_the_side_drawer(tmp_path):
    app, window = make_window(tmp_path)
    try:
        window.prime_shell.show_drawer('menu')
        assert window.prime_shell.drawer.isVisible()
        press(window, app, Qt.Key.Key_Escape)
        assert not window.prime_shell.drawer.isVisible()
        assert not window.policy.stopped
    finally:
        window.close()


def test_escape_stops_the_run_when_nothing_is_open(tmp_path):
    """With no dialog and no drawer, Escape is the Emergency Stop."""
    app, window = make_window(tmp_path)
    try:
        assert not window.policy.stopped
        press(window, app, Qt.Key.Key_Escape)
        assert window.policy.stopped
        assert not window.send_button.isEnabled()
        assert window.voice_desktop_approval is None
    finally:
        window.close()


def test_f11_toggles_the_full_screen(tmp_path):
    app, window = make_window(tmp_path)
    try:
        assert not window.windowState() & Qt.WindowState.WindowFullScreen
        press(window, app, Qt.Key.Key_F11)
        assert window.windowState() & Qt.WindowState.WindowFullScreen
        press(window, app, Qt.Key.Key_F11)
        assert not window.windowState() & Qt.WindowState.WindowFullScreen
    finally:
        window.close()


def test_the_interrupt_control_stops_the_speech_only(tmp_path):
    """Interrupting the playback is not cancelling the task."""
    app, window = make_window(tmp_path)
    calls = []
    window.live_voice = SimpleNamespace(state='speaking',
                                       interrupt=lambda: calls.append('interrupt'))
    try:
        window.prime_shell.refresh_controls()
        assert window.prime_shell.speech_is_playing()
        assert window.prime_shell.interrupt_button.isEnabled()
        window.prime_shell.interrupt_button.click()
        assert calls == ['interrupt']
        assert not window.policy.stopped
    finally:
        window.live_voice = None
        window.close()


def test_the_interrupt_control_is_disabled_when_nothing_is_playing(tmp_path):
    app, window = make_window(tmp_path)
    try:
        window.prime_shell.refresh_controls()
        assert not window.prime_shell.speech_is_playing()
        assert not window.prime_shell.interrupt_button.isEnabled()
    finally:
        window.close()
