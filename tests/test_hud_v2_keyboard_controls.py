"""The M-CORE HUD v2 keyboard contract: F4, F11 and Escape.

This is the keyboard coverage of pull request #108, written again against the
Sci-Fi HUD v2 that is in the tree now. The old checks were written against the
cockpit view that the HUD v2 replaced, so they could not be run as they were.

What is pinned here:

  * F4 mutes and unmutes the microphone, and it never opens the microphone and
    never starts a live session by itself.
  * F11 gives the full screen and gives it back.
  * Escape closes an open panel — the settings sheet or the JARVIS menu — and
    leaves the application running.
  * Escape with nothing open is the Emergency stop, and it throws away the
    approval that was waiting.

The HUD is not changed by this file. These checks only say that the keys the
footer advertises do what the footer says they do.

There is no real microphone, no provider and no network in these checks.
"""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from automation.desktop_tasks import DesktopTask
from desktop.app import Window


def make_window(tmp_path):
    """The window the owner sees, with nothing running behind it."""
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    window.showNormal()
    window.enable_omega(smoke=False)
    for _ in range(4):
        app.processEvents()
    return app, window


def test_the_footer_shortcuts_are_the_ones_that_are_bound(tmp_path):
    """The footer says F4, F11 and Escape. Those are the keys that are bound."""
    app, window = make_window(tmp_path)
    try:
        assert window.prime_shell.mute_shortcut.key() == QKeySequence('F4')
        assert window.fullscreen_shortcut.key() == QKeySequence('F11')
        assert window.prime_shell.interrupt_shortcut.key() == QKeySequence('Escape')
    finally:
        window.close()


def test_f4_mutes_the_microphone_and_never_opens_it(tmp_path, monkeypatch):
    """F4 is a mute. It is not a way to start a live session.

    Unmuting the microphone must never be the same thing as asking for the
    microphone: the owner's permission is still asked for, in the voice
    settings, and the key does not grant it.
    """
    app, window = make_window(tmp_path)
    started = []
    monkeypatch.setattr(window, 'start_automatic_voice',
                        lambda *args, **kwargs: started.append('voice'))
    try:
        assert not window.voice_panel.consent.granted
        QTest.keyClick(window, Qt.Key.Key_F4)
        app.processEvents()
        assert window.voice_panel.microphone_muted
        assert window.prime_shell.mic_mute_button.isChecked()
        assert not window.voice_panel.consent.granted
        assert started == []

        QTest.keyClick(window, Qt.Key.Key_F4)
        app.processEvents()
        assert not window.voice_panel.microphone_muted
        assert not window.prime_shell.mic_mute_button.isChecked()
        assert not window.voice_panel.consent.granted
        assert started == []
    finally:
        window.close()


def test_f11_gives_the_full_screen_and_gives_it_back(tmp_path):
    """F11 is the full screen, and it is a toggle."""
    app, window = make_window(tmp_path)
    try:
        window.activateWindow()
        window.setFocus()
        app.processEvents()
        assert not window.isFullScreen()
        QTest.keyClick(window, Qt.Key.Key_F11)
        app.processEvents()
        assert window.isFullScreen()
        window.activateWindow()
        window.setFocus()
        app.processEvents()
        QTest.keyClick(window, Qt.Key.Key_F11)
        app.processEvents()
        assert not window.isFullScreen()
    finally:
        window.close()


def test_escape_closes_the_jarvis_menu_and_keeps_the_application_running(tmp_path):
    """Escape closes an open panel. It does not stop the application."""
    app, window = make_window(tmp_path)
    try:
        window.activateWindow()
        window.setFocus()
        app.processEvents()
        window.prime_shell.show_drawer('menu')
        app.processEvents()
        assert window.prime_shell.drawer.isVisible()
        QTest.keyClick(window, Qt.Key.Key_Escape)
        app.processEvents()
        assert not window.prime_shell.drawer.isVisible()
        assert not window.policy.stopped
    finally:
        window.close()


def test_escape_closes_the_settings_sheet_and_keeps_the_application_running(tmp_path):
    """The same is true of the settings sheet."""
    app, window = make_window(tmp_path)
    try:
        window.open_section('Settings & Safety')
        app.processEvents()
        assert window.prime_shell.settings_dialog.isVisible()
        QTest.keyClick(window.prime_shell.settings_dialog, Qt.Key.Key_Escape)
        app.processEvents()
        assert not window.prime_shell.settings_dialog.isVisible()
        assert not window.policy.stopped
    finally:
        window.close()


def test_escape_with_nothing_open_is_the_emergency_stop(tmp_path, monkeypatch):
    """With no panel open, Escape stops everything — and throws the approval away.

    This is the key the owner presses when they want the machine to stop. The
    approval that was on the screen has to die with it, or a code that was read
    before the stop could still be used after it.
    """
    app, window = make_window(tmp_path)
    window.read_replies.setChecked(False)
    window.voice_panel.allow.setChecked(True)
    monkeypatch.setattr(window.desktop_task_timer, 'start', lambda *args: None)
    try:
        assert window.queue_desktop_task(
            'review', DesktopTask('Calculator', '17 * 23', True), voice_review=True)
        assert window.voice_desktop_approval is not None
        window.activateWindow()
        window.setFocus()
        app.processEvents()
        QTest.keyClick(window, Qt.Key.Key_Escape)
        app.processEvents()
        assert window.policy.stopped is True
        assert window.voice_desktop_approval is None
        assert window.desktop_pending is None
    finally:
        window.desktop_pending = None
        window.clear_voice_desktop_approval()
        window.close()

def test_f4_invalidates_an_existing_spoken_review(tmp_path, monkeypatch):
    app, window = make_window(tmp_path)
    window.read_replies.setChecked(False)
    window.voice_panel.allow.setChecked(True)
    monkeypatch.setattr(window.desktop_task_timer, 'start', lambda *args: None)
    try:
        assert window.queue_desktop_task(
            'review', DesktopTask('Calculator', '17 * 23', True), voice_review=True)
        assert window.voice_desktop_approval is not None
        window.activateWindow()
        window.setFocus()
        app.processEvents()
        QTest.keyClick(window, Qt.Key.Key_F4)
        app.processEvents()
        assert window.voice_panel.microphone_muted
        assert window.voice_desktop_approval is None
        assert not window.policy.stopped
    finally:
        window.desktop_pending = None
        window.clear_voice_desktop_approval()
        window.close()


def test_interrupt_clears_queued_local_speech_not_the_approval(tmp_path, monkeypatch):
    app, window = make_window(tmp_path)
    window.read_replies.setChecked(False)
    window.voice_panel.allow.setChecked(True)
    monkeypatch.setattr(window.desktop_task_timer, 'start', lambda *args: None)
    try:
        assert window.queue_desktop_task(
            'review', DesktopTask('Calculator', '17 * 23', True), voice_review=True)
        pending = window.voice_desktop_approval
        assert pending is not None
        voice = window.voice_panel
        voice.pending_speech = 'A queued reply'
        voice.pending_local_only = True
        voice.pending_language = 'ta'
        window.prime_shell.refresh_controls()
        assert window.prime_shell.interrupt_button.isEnabled()
        window.prime_shell.interrupt_button.click()
        assert not voice.pending_speech
        assert voice.pending_language is None
        assert not voice.pending_local_only
        assert voice.consent.granted
        assert window.voice_desktop_approval is pending
        assert not window.policy.stopped
        assert not window.prime_shell.interrupt_button.isEnabled()
    finally:
        window.desktop_pending = None
        window.clear_voice_desktop_approval()
        window.close()


def test_interrupt_live_playback_only(tmp_path):
    from types import SimpleNamespace
    app, window = make_window(tmp_path)
    calls = []
    try:
        live = SimpleNamespace(state='speaking', pending=b'', active=True)
        def interrupt():
            calls.append('interrupt')
            live.state = 'listening'
        live.interrupt = interrupt
        window.live_voice = live
        window.prime_shell.refresh_controls()
        assert window.prime_shell.interrupt_button.isEnabled()
        window.prime_shell.interrupt_button.click()
        assert calls == ['interrupt']
        assert not window.policy.stopped
        assert not window.prime_shell.interrupt_button.isEnabled()
    finally:
        window.live_voice = None
        window.close()
