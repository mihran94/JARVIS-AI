"""Settings disclosure must never change the owner's permissions.

PR #101 simplified the Settings and revealed the advanced controls on
demand; PR #103 wrote the checks for it. The Sci-Fi HUD v2 replaced that
page, and these checks are written again against the page the owner has
now: the category chooser, the advanced voice toggle and the approval
mode. This file changes no production code.
"""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QMessageBox

from desktop.app import Window


def make_window(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    window.showNormal()
    window.enable_omega(smoke=False)
    for _ in range(4):
        app.processEvents()
    window.open_section('Settings & Safety')
    app.processEvents()
    return app, window


def close_window(app, window):
    """Close the settings and the window, and let Qt clean up after them."""
    shell = getattr(window, 'prime_shell', None)
    dialog = getattr(shell, 'settings_dialog', None)
    if dialog is not None:
        dialog.close()
    window.close()
    window.deleteLater()
    app.processEvents()


def test_the_settings_show_one_category_at_a_time(tmp_path):
    app, window = make_window(tmp_path)
    try:
        dialog = window.prime_shell.settings_dialog
        sections = window.settings_category_sections
        index = window.settings_categories.findText('Approvals')
        assert index >= 0
        window.settings_categories.setCurrentIndex(index)
        app.processEvents()
        shown = 0
        for position, group in enumerate(sections):
            for section in group:
                if section is window.advanced_voice_panel:
                    # The advanced voice panel has a rule of its own.
                    continue
                if section.isVisibleTo(dialog):
                    shown += 1
                    assert position == index, section
        assert shown == len(sections[index])
    finally:
        close_window(app, window)


def test_the_advanced_voice_controls_come_only_when_the_owner_asks(tmp_path):
    app, window = make_window(tmp_path)
    try:
        dialog = window.prime_shell.settings_dialog
        voice = window.settings_categories.findText('Voice')
        assert voice >= 0
        window.settings_categories.setCurrentIndex(voice)
        app.processEvents()
        assert not window.advanced_voice_panel.isVisibleTo(dialog)
        window.advanced_voice_toggle.setChecked(True)
        app.processEvents()
        assert window.advanced_voice_panel.isVisibleTo(dialog)
    finally:
        close_window(app, window)


def test_full_access_has_to_be_confirmed_and_a_decline_changes_nothing(tmp_path, monkeypatch):
    app, window = make_window(tmp_path)
    try:
        choice = window.approval_mode_choice
        mode_before = window.policy.mode
        setting_before = window.store.get('security:approval_mode')
        monkeypatch.setattr(QMessageBox, 'question',
                            lambda *_: QMessageBox.StandardButton.No)
        choice.activated.emit(choice.findData('full'))
        assert window.policy.mode is mode_before
        assert window.store.get('security:approval_mode') == setting_before
        assert choice.currentData() == mode_before.value
    finally:
        close_window(app, window)


def test_opening_the_settings_grants_nothing(tmp_path):
    app, window = make_window(tmp_path)
    try:
        startup_before = window.start_at_signin.isChecked()
        mode_before = window.policy.mode
        window.open_section('Settings & Safety')
        app.processEvents()
        assert not window.voice_panel.consent.listening
        assert not window.bridge.listener.running
        assert window.policy.mode is mode_before
        assert window.start_at_signin.isChecked() == startup_before
    finally:
        close_window(app, window)
