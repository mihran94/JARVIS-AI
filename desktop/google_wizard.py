"""The wizard that connects the owner's own Google account, one service at a time.

WHAT THIS IS
    A short, guided path inside the existing Personal Assistant panel:

    1. **Your Google Cloud client** — the client id the owner copied out
       of the Google Cloud console, and the client secret, which goes
       into the operating system's credential store and nowhere else.
    2. **Which service** — one service at a time, with the least
       permission it needs, and the exact scopes shown before the
       owner is asked to say yes.
    3. **Sign in at Google** — the owner's own browser opens Google's
       sign-in page. Nothing is typed into JARVIS, and no password is
       ever seen by this program.
    4. **Done** — what is connected, and how to undo it.

WHAT IT IS NOT
    * It is not a new page. It opens from the Personal Assistant panel
      and goes back to it.
    * It does not ask for a password, and it does not store one.
    * It does not connect anything until the owner has said yes, in
      Google's own window.
    * The English interface and the M-CORE HUD v2 are not changed.
"""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from core.google.accounts import GoogleAccountError, GoogleService
from core.google.callback import LoopbackCallback

#: Where the owner's own guide to the Google Cloud console is.
GUIDE = 'docs/GOOGLE_CLOUD_OAUTH_SETUP_2026_12_02.md'

#: How often the wizard looks at the callback, in milliseconds.
POLL_MS = 250


def service_scopes(service: GoogleService, write: bool) -> list:
    """The scopes that would be asked for, in the owner's own words."""
    from core.google.accounts import requested_scopes

    return list(requested_scopes(service, write=write))


class GoogleConnectionWizard(QDialog):
    """The owner's own path to a connected Google service."""

    def __init__(self, accounts, *, parent=None, on_changed=None):
        super().__init__(parent)
        self.accounts = accounts
        self.on_changed = on_changed
        self.setWindowTitle('Connect Google')
        self.setModal(True)
        self.resize(580, 480)

        self._callback = None
        self._request = None
        self._thread = None
        self._outcome = None
        self._attempt = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)

        self.steps = QStackedWidget()
        outer.addWidget(self.steps)
        self.steps.addWidget(self._client_step())
        self.steps.addWidget(self._service_step())
        self.steps.addWidget(self._signin_step())
        self.steps.addWidget(self._done_step())

        buttons = QHBoxLayout()
        self.back_button = QPushButton('Back')
        self.back_button.clicked.connect(self.go_back)
        buttons.addWidget(self.back_button)
        self.next_button = QPushButton('Continue')
        self.next_button.clicked.connect(self.go_next)
        buttons.addWidget(self.next_button)
        buttons.addStretch(1)
        self.close_button = QPushButton('Close')
        self.close_button.clicked.connect(self.close)
        buttons.addWidget(self.close_button)
        outer.addLayout(buttons)

        self.status_label = QLabel('')
        self.status_label.setWordWrap(True)
        outer.addWidget(self.status_label)

        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(POLL_MS)
        self.poll_timer.timeout.connect(self.check_callback)

        self.show_step(0)

    # -- the steps -----------------------------------------------------------

    def _client_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            'Step 1 of 3 — your Google Cloud client.\n\n'
            'JARVIS uses the OAuth client you create yourself in the Google '
            'Cloud console. The client id is not a secret. The client secret '
            'goes into the Windows Credential Manager and is never written '
            'anywhere else, never logged and never shown again.')
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        self.client_id_field = QLineEdit()
        self.client_id_field.setPlaceholderText('…apps.googleusercontent.com')
        self.client_id_field.setObjectName('client_id')
        form.addRow('Client id', self.client_id_field)
        self.client_secret_field = QLineEdit()
        self.client_secret_field.setEchoMode(QLineEdit.EchoMode.Password)
        self.client_secret_field.setPlaceholderText('GOCSPX-…')
        self.client_secret_field.setObjectName('client_secret')
        form.addRow('Client secret', self.client_secret_field)
        layout.addLayout(form)

        guide = QLabel(f'The step-by-step guide is in the tree: {GUIDE}')
        guide.setWordWrap(True)
        layout.addWidget(guide)

        self.client_note = QLabel('')
        self.client_note.setWordWrap(True)
        layout.addWidget(self.client_note)

        self.load_client()
        return page

    def _service_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            'Step 2 of 3 — which service, and what it may do.\n\n'
            'One service at a time. Reading is the default; allowing changes '
            'is a separate, deliberate choice. The exact permissions are '
            'shown below before anything is asked of Google.')
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        self.service_box = QComboBox()
        for service in GoogleService:
            if service is GoogleService.MAPS:
                # Maps is paid for with the owner's own key, which is
                # restricted at Google. There is no grant to connect.
                continue
            self.service_box.addItem(service.label(), service)
        self.service_box.currentIndexChanged.connect(self.update_scopes)
        form.addRow('Service', self.service_box)
        self.write_box = QCheckBox('Allow JARVIS to make changes')
        self.write_box.toggled.connect(self.update_scopes)
        form.addRow('Permission', self.write_box)
        layout.addLayout(form)

        self.scopes_label = QLabel('')
        self.scopes_label.setWordWrap(True)
        self.scopes_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction)
        layout.addWidget(self.scopes_label)

        self.connected_label = QLabel('')
        self.connected_label.setObjectName('connected_services')
        self.connected_label.setWordWrap(True)
        layout.addWidget(self.connected_label)

        self.update_scopes()
        return page

    def _signin_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            'Step 3 of 3 — sign in at Google.\n\n'
            'Your browser opens Google\'s own page. Sign in there, and allow '
            'the permission that is shown. JARVIS never sees your password, '
            'and Google sends only an authorization code back to this '
            'machine.')
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.url_label = QLabel('')
        self.url_label.setWordWrap(True)
        self.url_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction)
        self.url_label.setObjectName('authorization_url')
        layout.addWidget(self.url_label)

        self.open_button = QPushButton('Open the Google sign-in page')
        self.open_button.clicked.connect(self.open_browser)
        layout.addWidget(self.open_button)

        self.waiting_label = QLabel('Waiting for Google…')
        self.waiting_label.setWordWrap(True)
        self.waiting_label.setObjectName('waiting_label')
        layout.addWidget(self.waiting_label)

        self.cancel_button = QPushButton('Cancel this connection')
        self.cancel_button.clicked.connect(self.cancel_connection)
        layout.addWidget(self.cancel_button)
        return page

    def _done_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.done_label = QLabel('')
        self.done_label.setWordWrap(True)
        self.done_label.setObjectName('done_label')
        layout.addWidget(self.done_label)

        note = QLabel(
            'The token is in the Windows Credential Manager. Nothing else '
            'was written, and nothing was logged. You can disconnect the '
            'service again at any time from the Personal Assistant panel.')
        note.setWordWrap(True)
        layout.addWidget(note)
        return page

    # -- the client ----------------------------------------------------------

    def load_client(self):
        """Show the client that is already configured, without the secret."""
        from core.google.client_setup import client_id

        self.client_id_field.setText(client_id(self.accounts.store))
        described = self.accounts.describe()
        if described.get('configured'):
            self.client_note.setText(
                'A client id is already set up. You can change it here.')
        else:
            self.client_note.setText('No client id yet. See the guide above.')

    def save_client(self) -> bool:
        """Keep the client id, and the secret in the credential store."""
        identifier = self.client_id_field.text().strip()
        secret = self.client_secret_field.text().strip()
        if not identifier:
            self.status_label.setText(
                'The client id is needed before a service can be connected.')
            return False
        try:
            self.accounts.set_client(identifier, secret)
        except Exception as error:
            self.status_label.setText(f'The client could not be saved: {error}')
            return False
        self.client_secret_field.clear()
        self.status_label.setText('The client is saved.')
        self.load_client()
        return True

    # -- the service ---------------------------------------------------------

    def chosen_service(self):
        return GoogleService(self.service_box.currentData())

    def update_scopes(self):
        """Show the exact permissions that would be asked for."""
        service = self.chosen_service()
        if service is None:
            return
        scopes = service_scopes(service, self.write_box.isChecked())
        lines = ['These permissions would be asked for:']
        lines += [f'· {scope}' for scope in scopes]
        if service is GoogleService.GMAIL and self.write_box.isChecked():
            lines.append('Google bundles draft creation and sending in this permission. '
                         'JARVIS enforces draft creation only and blocks sending.')
        self.scopes_label.setText('\n'.join(lines))
        connected = self.accounts.connected_services()
        names = [item.label() for item in connected]
        self.connected_label.setText(
            'Already connected: ' + (', '.join(names) if names else 'nothing'))

    # -- the sign in ---------------------------------------------------------

    def begin_connection(self):
        """Start the authorization and open Google's own page."""
        if not self.accounts.configured():
            self.status_label.setText(
                'The client id is needed before a service can be connected.')
            return False
        if self._thread is not None and self._thread.is_alive():
            self.status_label.setText('The previous connection is still finishing. Try again shortly.')
            return False
        self._attempt += 1
        self._outcome = None
        service = self.chosen_service()
        try:
            self._callback = LoopbackCallback(
                title='Google returned to JARVIS. Check the connection result in the setup wizard.')
            port = self._callback.start()
            self._request = self.accounts.begin(
                service, write=self.write_box.isChecked(), port=port)
        except (GoogleAccountError, OSError) as error:
            self.status_label.setText(str(error))
            self._stop_callback()
            return False
        url = self.accounts.authorization_url(self._request)
        self.url_label.setText(url)
        self.waiting_label.setText(
            f'Waiting for Google to send {service.label()} back…')
        self.open_browser()
        self.poll_timer.start()
        return True

    def open_browser(self):
        """Open the authorization page in the owner's own browser."""
        url = self.url_label.text().strip()
        if not url:
            return
        QDesktopServices.openUrl(QUrl(url))

    def cancel_connection(self):
        """Stop waiting for the callback.

        The authorization is given up as well, so that the owner can
        start another one straight away.
        """
        self._attempt += 1
        self._outcome = None
        self.poll_timer.stop()
        if self._request is not None:
            self.accounts.cancel(self._request.state)
            self._request = None
        self._stop_callback()
        self.waiting_label.setText('The connection was cancelled.')
        self.status_label.setText('Nothing was connected.')

    def _stop_callback(self):
        callback, self._callback = self._callback, None
        if callback is not None:
            callback.stop()

    def check_callback(self):
        """Look at the callback, and finish the connection when it is there."""
        # The token exchange runs in a thread of its own, so the outcome
        # is looked for first: by then the callback is already gone.
        if self._outcome is not None:
            self.check_outcome()
            return
        if self._thread is not None and self._thread.is_alive():
            return
        callback = self._callback
        if callback is None:
            self.poll_timer.stop()
            return
        if not callback.done:
            from core.google.accounts import STATE_SECONDS
            if self._request and self.accounts._now() - self._request.created_at > STATE_SECONDS:
                self.cancel_connection()
                self.status_label.setText('Google sign-in expired. Start the connection again.')
            return
        self.poll_timer.stop()
        result = callback.result()
        self._stop_callback()
        if result.get('error'):
            if self._request is not None:
                self.accounts.cancel(self._request.state)
            self.waiting_label.setText('Google did not grant the permission.')
            self.status_label.setText(result.get('error'))
            return
        code = result.get('code', '')
        state = result.get('state', '')
        if not code:
            self.waiting_label.setText('Google sent no authorization code.')
            return
        self.waiting_label.setText(
            'Google sent the code back. Finishing the connection…')
        self._thread = threading.Thread(
            target=self._finish, args=(state, code, self._attempt),
            name='google-token-exchange', daemon=True)
        self._thread.start()
        self.poll_timer.start()

    def _finish(self, state, code, attempt):
        """Trade the code away from Qt; ignore outcomes from cancelled attempts."""
        try:
            self.accounts.finish(state, code)
            outcome = (True, '')
        except GoogleAccountError as error:
            outcome = (False, str(error))
        except Exception:
            outcome = (False, 'The connection could not be completed. Retry the sign-in.')
        if attempt == self._attempt:
            self._outcome = outcome

    def check_outcome(self):
        """Show the result of the token exchange."""
        if self._outcome is None:
            return
        ok, message = self._outcome
        self._outcome = None
        self.poll_timer.stop()
        if not ok:
            self.waiting_label.setText('The connection did not finish.')
            self.status_label.setText(message)
            return
        service = self._request.service.label() if self._request else 'The service'
        self.done_label.setText(
            f'{service} is connected. You can say "brief me", "show my tasks" '
            f'or "what is my next appointment" now.')
        self.status_label.setText('Connected.')
        if callable(self.on_changed):
            self.on_changed()
        self.show_step(3)

    # -- the walk through ----------------------------------------------------

    def show_step(self, index: int):
        """Show one step, and make the buttons mean what they say."""
        self.steps.setCurrentIndex(index)
        self.back_button.setEnabled(index in (1, 2))
        if index == 0:
            self.next_button.setText('Save and continue')
            self.next_button.setEnabled(True)
        elif index == 1:
            self.next_button.setText('Continue to Google')
            self.next_button.setEnabled(True)
        elif index == 2:
            self.next_button.setText('Waiting for Google…')
            self.next_button.setEnabled(False)
        else:
            self.next_button.setText('Done')
            self.next_button.setEnabled(True)
            self.back_button.setEnabled(False)

    def go_next(self):
        """Move on, doing what the step needs first."""
        index = self.steps.currentIndex()
        if index == 0:
            if not self.save_client():
                return
            self.show_step(1)
            return
        if index == 3:
            self.close()
            return
        if index == 1:
            if not self.accounts.configured():
                # Without a client id there is nothing to ask Google, so
                # the owner is taken back to the step that sets it up.
                self.status_label.setText(
                    'Your Google Cloud client is needed first.')
                self.show_step(0)
                return
            if self.begin_connection():
                self.show_step(2)
            return

    def go_back(self):
        """Go back a step, without leaving anything half done."""
        index = self.steps.currentIndex()
        if index == 2:
            self.cancel_connection()
        self.show_step(max(0, index - 1))

    def closeEvent(self, event):
        """Never leave the callback server running."""
        self.cancel_connection()
        super().closeEvent(event)

    def reject(self):
        self.cancel_connection()
        super().reject()


__all__ = ['GUIDE', 'GoogleConnectionWizard', 'service_scopes']
