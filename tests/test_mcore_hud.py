"""The HUD v2 is a view of the real desktop, not a second runtime.

PR #100, #101 and #103 wrote these checks for the M-CORE cockpit, a
window that the Sci-Fi HUD v2 replaced. They are written again here
against the window the owner has now. The cockpit is not restored, and
this file changes no production code.

What the HUD says is read from the same state the rest of the application
uses, so a check here is a check on the truth of the window.
"""
import os
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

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


def test_the_hud_starts_ready_and_claims_nothing(tmp_path):
    app, window = make_window(tmp_path)
    try:
        shell = window.prime_shell
        assert window.prime_state() == 'idle'
        assert shell.state_chip.text() == 'READY'
        assert window.hud.strip.approval_text == ''
        assert shell.provider_label.text() == (
            'Chat · ' + window.brain_label.text().removeprefix('Active brain: '))
    finally:
        window.close()


def test_a_waiting_approval_is_shown_and_the_stop_cancels_it(tmp_path):
    app, window = make_window(tmp_path)
    try:
        shell = window.prime_shell
        window.prompt.setPlainText('open notepad and type: Hello from JARVIS')
        window.send()
        assert window.chat_launch is not None
        assert window.prime_state() == 'approval'
        window.refresh_prime_state()
        assert shell.state_chip.text() == 'APPROVAL REQUIRED'
        shell.stop_button.click()
        assert window.policy.stopped
        assert window.chat_launch is None
        assert shell.state_chip.text() == 'STOPPED'
    finally:
        window.close()


def test_the_hud_does_not_claim_a_connected_live_voice(tmp_path):
    app, window = make_window(tmp_path)
    window.live_voice = SimpleNamespace(active=True, state='connecting')
    try:
        window.refresh_prime_state()
        assert window.prime_state() == 'thinking'
        assert window.prime_shell.state_chip.text() == 'THINKING'
    finally:
        window.live_voice = None
        window.close()


def test_a_typed_message_never_opens_the_microphone(tmp_path, monkeypatch):
    """Typing is not consent to open the microphone."""
    app, window = make_window(tmp_path)
    sent = []
    monkeypatch.setattr(window, 'send_chat_reply',
                        lambda text, **options: sent.append(text))
    try:
        # A plain question, and not one of the local intents: the local
        # ones are answered on this computer, without the provider.
        window.prompt.setPlainText('Tell me about the Moon')
        window.send()
        assert sent == ['Tell me about the Moon']
        assert not window.prompt.toPlainText()
        assert not window.voice_panel.consent.listening
        assert window.voice_panel.worker is None
    finally:
        window.close()
