from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QToolButton

from desktop.app import Window
from desktop.omega import DESTINATIONS
from security.policy import Action


def launch(path):
    app = QApplication.instance() or QApplication([])
    window = Window(path)
    window.enable_omega(smoke=True)
    window.showNormal()
    window.resize(1320, 820)
    app.processEvents()
    return app, window, window.omega


def test_hidden_floating_assistant_is_destroyed_with_main_window(tmp_path):
    import shiboken6
    from PySide6.QtCore import QCoreApplication, QEvent

    app, window, ui = launch(tmp_path)
    floating = ui.floating
    assert floating.parentWidget() is window
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    assert not shiboken6.isValid(floating)


def test_modes_return_to_same_window_and_keep_saved_preferences(tmp_path):
    app, window, ui = launch(tmp_path)
    try:
        ui.set_theme('Apple Silver')
        ui.set_background('Horizon')
        ui.set_reduced(True)
        for mode in ('Island',):
            ui.switch(mode)
            app.processEvents()
            assert window.isHidden() and ui.floating.isVisible()
            assert not ui.floating.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
            ui.floating.flip()
            assert ui.floating.command.isVisible()
        ui.set_pin(True)
        assert ui.floating.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        ui.floating.close()
        assert not window.isHidden() and ui.floating.isHidden()
        ui.switch('Island')
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
    restored = Window(tmp_path)
    try:
        restored.enable_omega()
        view = restored.omega
        assert view.mode == 'Island' and view.floating.isVisible()
        assert view.theme == 'Apple Silver' and view.home.background == 'Horizon'
        assert view.reduced and view.pin
        assert not view.floating.orb.timer.isActive()
    finally:
        restored.close()


def test_dock_links_keyboard_and_order(tmp_path, monkeypatch):
    app, window, ui = launch(tmp_path)
    diagnostics = Mock()
    monkeypatch.setattr(window, 'open_network_diagnostics', diagnostics)
    try:
        for section in ('JARVIS Chat', 'PC Control'):
            window.prime_shell.menu_items[section].click()
            app.processEvents()
            assert window.pages.currentIndex() == window.page_indices[section]
        window.automation_workspace_button.click()
        window.open_section('Settings & Safety')
        window.show_settings_panel('Network & Bluetooth')
        network_button = next(button for button in window.settings_scroller.findChildren(QPushButton)
                              if button.text() == 'Network diagnostics')
        network_button.click()
        diagnostics.assert_called_once_with()
        window.automation_tools['Projects'].click()
        assert window.settings_scroller.isVisibleTo(window.prime_shell.settings_dialog)
        assert not ui.dock.isVisible()
        ui.order_items.setCurrentText('AI Chat')
        ui.move_dock(-1)
        assert ui.dock.buttons[0].name == 'AI Chat'
        assert window.store.get('omega:order')[0] == 'AI Chat'
        ui.set_auto_hide(True)
        assert ui.dock.isHidden()
        window.resize(720, 770)
        # Legacy pages are permanently redirected to PRIME, even in smoke.
        ui.open_page('Omega Home')
        app.processEvents()
        assert window.pages.currentIndex() == window.page_indices['JARVIS Chat']
        assert window.prime_chat.composer.isVisibleTo(window)
        ui.open_page('Omega Settings')
        app.processEvents()
        assert window.settings_scroller.isVisibleTo(window.prime_shell.settings_dialog)
    finally:
        window.close()
        window.deleteLater()


def test_live_activity_approval_and_emergency_stop(tmp_path, monkeypatch):
    _app, window, ui = launch(tmp_path)
    try:
        ui.set_voice('listening')
        ui.audio_level(50)
        assert ui.reactor.activity == 'listening' and ui.signal_meter.level == 50
        ui.set_voice('thinking')
        assert ui.signal_meter.level == 0
        assert ui.activity_label.text() == 'Thinking'
        old_worker, old_kind = window.worker, window.worker_kind
        window.worker, window.worker_kind = object(), 'codex_review'
        ui.refresh_state()
        assert ui.activity_label.text() == 'Coding'
        window.worker, window.worker_kind = old_worker, old_kind

        def inspect(*_args):
            assert ui.activity_label.text() == 'Approval required'
            return QMessageBox.StandardButton.No

        monkeypatch.setattr(QMessageBox, 'question', inspect)
        assert not window.confirm(Action('launch_app', 'Notepad'))
        assert ui.activity_label.text() == 'Thinking'
        window.stop()
        assert ui.activity_label.text() == 'Stopped'
        assert not ui.send.isEnabled()
        assert not ui.refresh_feed.isEnabled()
        window.resume()
        assert ui.send.isEnabled()
    finally:
        window.close()
        window.deleteLater()


def test_quick_command_goes_through_existing_chat_handler(tmp_path, monkeypatch):
    _app, window, ui = launch(tmp_path)
    dispatch = Mock()
    monkeypatch.setattr(window, 'send', dispatch)
    try:
        ui.switch('Island')
        ui.floating.flip()
        ui.floating.command.setText('/time')
        ui.floating.command.returnPressed.emit()
        dispatch.assert_called_once_with()
        assert window.prompt.toPlainText() == '/time'
        assert window.pages.currentIndex() == window.page_indices['JARVIS Chat']
        window.stop()
        ui.command.setText('queued')
        ui.command.returnPressed.emit()
        dispatch.assert_called_once_with()
    finally:
        window.close()
        window.deleteLater()


def test_feeds_report_partial_and_missing_data_explicitly(tmp_path, monkeypatch):
    _app, window, ui = launch(tmp_path)
    try:
        def fixture(url, _limit, callback):
            if 'open-meteo' in url:
                callback('{"current":{"temperature_2m":12,"time":"2026-11-16T12:00"},'
                         '"current_units":{"temperature_2m":"°C"}}'.encode())
            elif 'franceinfo' in url:
                callback(b'<rss><channel><item><title>Fixture headline</title></item></channel></rss>')
            else:
                callback(b'')
        monkeypatch.setattr(ui.feeds, 'request', fixture)
        ui.feeds.refresh()
        assert ui.weather_value.text() == '12 °C'
        assert ui.news_value.text() == 'franceinfo  ·  Fixture headline'
        assert ui.news_detail.text() == 'Some feeds unavailable'
        monkeypatch.setattr(ui.feeds, 'request', lambda _url, _limit, complete: complete(b''))
        ui.feeds.refresh()
        assert ui.weather_value.text() == 'Unavailable'
        assert ui.news_value.text() == 'Headlines unavailable'
        assert '0 paired' in ui.devices.text()
        assert 'stopped' in ui.devices.text()
    finally:
        window.close()
        window.deleteLater()


def test_live_weather_refresh_updates_animation_without_fetching_news(tmp_path, monkeypatch):
    import json
    _app, window, ui = launch(tmp_path)
    urls = []
    try:
        def weather(url, limit, callback):
            urls.append(url)
            callback(json.dumps({
                'current': {'temperature_2m': 9, 'time': '2026-11-27T08:15',
                            'weather_code': 95, 'is_day': 1},
                'current_units': {'temperature_2m': '°C'},
            }).encode())
        monkeypatch.setattr(ui.feeds, 'request', weather)
        window.prime_chat.refresh_weather()
        window.prime_chat.refresh_reference_panels()
        assert len(urls) == 1 and 'open-meteo' in urls[0]
        assert 'weather_code' in urls[0]
        visual = window.prime_chat.weather_visual
        assert visual.accessibleDescription() == 'Thunderstorm'
        assert '9 °C' in window.prime_chat.weather_detail.text()
        visual.grab()
        window.reduce_motion.setChecked(True)
        assert not visual.timer.isActive()
        monkeypatch.setattr(ui.feeds, 'request', lambda url, limit, callback: callback(b''))
        window.prime_chat.refresh_weather()
        window.prime_chat.refresh_reference_panels()
        assert visual.accessibleDescription() == 'Unavailable'
        assert not visual.timer.isActive()
        window.stop()
        window.prime_chat.refresh_weather()
        assert len(urls) == 1
    finally:
        window.close()
        window.deleteLater()


def test_floating_mic_shows_permissions_and_returns_voice_draft_to_chat(tmp_path):
    _app, window, ui = launch(tmp_path)
    try:
        ui.switch('Island')
        ui.toggle_mic()
        assert ui.mode == 'Omega'
        assert window.settings_categories.currentText() == 'Voice'
        window.voice_panel.allow.setChecked(True)
        ui.switch('Island')
        window.on_voice_transcript('Check the design')
        assert ui.mode == 'Omega'
        assert window.pages.currentIndex() == window.page_indices['JARVIS Chat']
        assert window.prompt.toPlainText() == 'Check the design'
        assert window.worker is None
    finally:
        window.close()
        window.deleteLater()


def test_chat_theme_paints_pages_and_keeps_navigation_reachable(tmp_path):
    """Regression: the chat page must not render white-on-white or lose its tools."""
    from desktop.omega_visuals import THEMES

    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    try:
        window.enable_omega()
        app.processEvents()
        assert window.pages.currentIndex() == window.page_indices['JARVIS Chat']
        assert not window.omega.dock.isVisible()
        assert not window.omega.reveal.isVisible()
        # The chat is the PRIME chat now: the assistant, the conversation
        # and the composer, in one composition.
        from desktop.prime_ui import PrimeChat

        chat = window.pages.widget(window.page_indices['JARVIS Chat'])
        assert isinstance(chat, PrimeChat)
        assert chat.conversation is not None
        assert chat.composer is not None
        for theme, (background, _panel, _edge, ink, *_rest) in THEMES.items():
            window.omega.set_theme(theme)
            sheet = window.styleSheet()
            # The palette the owner chose decides the ground and the ink of the
            # whole application. The widgets themselves stay transparent, so
            # the ground shows through the glass surfaces.
            assert background in sheet
            assert f'color: {ink}' in sheet
            assert 'QMainWindow, QDialog {' in sheet
        window.omega.show_dock(False)
        assert not window.omega.reveal.isVisible()
        window.omega.show_dock(True)
        assert not window.omega.dock.isVisible()
        assert not hasattr(window.omega, 'dock_shortcut')
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()

def test_old_dock_preferences_cannot_revive_the_retired_design(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    try:
        window.store.set('omega:auto_hide', True)
        # A historic opt-out must no longer resurrect the old menu.
        window.store.set('omega:command_first', False)
        window.store.set('omega:show_dock_on_start', True)
        window.enable_omega()
        app.processEvents()
        assert not window.omega.dock.isVisible()
        assert not window.omega.reveal.isVisible()
        window.omega.show_dock(True)
        assert not window.omega.dock.isVisible()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_island_return_keeps_windows_taskbar_accessible(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    try:
        window.enable_omega()
        window.omega.switch('Island')
        window.omega.switch('Omega')
        app.processEvents()
        assert window.isVisible()
        assert not window.isFullScreen()
        assert not window.omega.dock.isVisible()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_failed_chat_remains_visible_after_reopen_without_storing_error_details(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    try:
        window.chat_ticket = window.policy.ticket()
        window.chat_task = window.store.task('chat', 'Offline provider failure')
        window.worker_kind = 'chat'
        window.on_result('failed', 'Sensitive diagnostic details', {'duration_ms': 10})
        messages = window.store.messages(window.session)
        assert messages[-1]['role'] == 'system'
        assert 'AI request failed' in messages[-1]['content']
        assert 'Sensitive diagnostic details' not in messages[-1]['content']
        window.render_chat()
        assert 'AI request failed' in window.transcript.toPlainText()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
