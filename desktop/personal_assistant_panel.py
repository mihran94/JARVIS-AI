"""The Personal Assistant view, inside the existing M-CORE panels.

WHAT THIS IS
    A compact view for the owner: the next appointment, the tasks that are
    late, where the phone last said they were, the reminder settings, and
    which Google services are connected.

WHAT THIS IS NOT
    * It is not a new page and not a redesign. It is a small panel that
      lives with the other reviewed controls in the existing Task, Status
      and Communication panels, in the Sci-Fi HUD v2 and in English.
    * It does not connect anything by itself. Connecting a service opens
      Google's own sign-in page in the owner's browser and waits for the
      owner there.
"""
from __future__ import annotations

from datetime import datetime
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
    QWidget,
)

from core.google.accounts import GoogleAccountError, GoogleService
from core.location import LocationService, LocationSource


class PersonalAssistantPanel(QWidget):
    """The owner's day, their tasks, their place and their connections."""

    def __init__(self, window_ref, *, parent=None):
        super().__init__(parent)
        self.window_ref = window_ref
        self._refresh_worker = None
        self._wizard = None
        self.setAccessibleName('Personal Assistant')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        today = QGroupBox('Today')
        today_form = QFormLayout(today)
        self.appointment_label = QLabel('—')
        self.appointment_label.setWordWrap(True)
        self.tasks_label = QLabel('—')
        self.tasks_label.setWordWrap(True)
        self.location_label = QLabel('—')
        self.location_label.setWordWrap(True)
        self.location_link = QLabel('')
        self.location_link.setOpenExternalLinks(True)
        self.location_link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        today_form.addRow('Next appointment', self.appointment_label)
        today_form.addRow('Tasks', self.tasks_label)
        today_form.addRow('Location', self.location_label)
        today_form.addRow('', self.location_link)
        layout.addWidget(today)

        settings = QGroupBox('Reminders')
        settings_form = QFormLayout(settings)
        self.briefing_label = QLabel('—')
        self.departure_label = QLabel('—')
        settings_form.addRow('Daily briefing', self.briefing_label)
        settings_form.addRow('Leaving time', self.departure_label)
        layout.addWidget(settings)

        services = QGroupBox('Google services')
        services_layout = QVBoxLayout(services)
        self.service_labels = {}
        service_row = QHBoxLayout()
        for service in GoogleService:
            label = QLabel(service.label())
            label.setAccessibleName(f'{service.label()} connection')
            self.service_labels[service] = label
            service_row.addWidget(label)
        service_row.addStretch(1)
        services_layout.addLayout(service_row)
        self.service_note = QLabel('')
        self.service_note.setWordWrap(True)
        services_layout.addWidget(self.service_note)
        layout.addWidget(services)

        account = QGroupBox('Google account')
        account_layout = QVBoxLayout(account)
        self.account_note = QLabel('')
        self.account_note.setWordWrap(True)
        account_layout.addWidget(self.account_note)
        account_buttons = QHBoxLayout()
        self.setup_button = QPushButton('Set up Google account…')
        self.setup_button.clicked.connect(lambda: self.open_setup())
        account_buttons.addWidget(self.setup_button)
        self.maps_note = QLabel('')
        self.maps_note.setWordWrap(True)
        account_buttons.addWidget(self.maps_note)
        account_buttons.addStretch(1)
        account_layout.addLayout(account_buttons)
        layout.addWidget(account)

        maps = QGroupBox('Google Maps')
        maps_form = QFormLayout(maps)
        self.maps_key_field = QLineEdit()
        self.maps_key_field.setEchoMode(QLineEdit.EchoMode.Password)
        self.maps_key_field.setPlaceholderText('AIza…')
        self.maps_key_field.setObjectName('maps_key')
        maps_form.addRow('API key', self.maps_key_field)
        self.maps_limit_field = QLineEdit()
        self.maps_limit_field.setPlaceholderText('100')
        self.maps_limit_field.setObjectName('maps_limit')
        maps_form.addRow('Daily call limit', self.maps_limit_field)
        maps_buttons = QHBoxLayout()
        self.maps_save_button = QPushButton('Save Maps settings')
        self.maps_save_button.clicked.connect(self.save_maps_settings)
        maps_buttons.addWidget(self.maps_save_button)
        self.maps_usage_label = QLabel('')
        self.maps_usage_label.setObjectName('maps_usage')
        maps_buttons.addWidget(self.maps_usage_label)
        maps_buttons.addStretch(1)
        maps_form.addRow('', maps_buttons)
        layout.addWidget(maps)

        buttons = QHBoxLayout()
        self.refresh_button = QPushButton('Refresh')
        self.refresh_button.clicked.connect(self.refresh)
        buttons.addWidget(self.refresh_button)
        self.connect_button = QPushButton('Connect a service…')
        self.connect_button.clicked.connect(self.connect_service)
        buttons.addWidget(self.connect_button)
        self.disconnect_button = QPushButton('Disconnect…')
        self.disconnect_button.clicked.connect(self.disconnect_service)
        buttons.addWidget(self.disconnect_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.refresh()

    # -- what it shows -------------------------------------------------------

    def assistant(self):
        """The personal assistant, if the window has one."""
        return getattr(self.window_ref, 'personal_assistant', None)

    def accounts(self):
        """The Google account connection, if the window has one."""
        return getattr(self.window_ref, 'google_accounts', None)

    def refresh(self):
        """Read the services and the place, and show what is there."""
        assistant = self.assistant()
        if assistant is None:
            self.appointment_label.setText('The personal assistant is not available.')
            return
        accounts = self.accounts()
        if accounts is not None and not any(accounts.connected(service) for service in
                                            (GoogleService.CALENDAR, GoogleService.TASKS)):
            self.appointment_label.setText('Connect Google Calendar to check appointments.')
            self.tasks_label.setText('Connect Google Tasks to check deadlines.')
        elif self._refresh_worker is None:
            self.appointment_label.setText('Checking calendar…')
            self.tasks_label.setText('Checking tasks…')
            self._refresh_worker = self.window_ref.start_personal_assistant_work(
                self._read_day, self._show_day)
            self._refresh_worker.finished.connect(self._finish_refresh)

        location = self._location()
        if location is None:
            self.location_label.setText('No location has been asked for yet.')
            self.location_link.setText('')
        else:
            self.location_label.setText(self._location_text(location))
            service = self.window_ref.location_service
            url = escape(service.maps_url(location), quote=True)
            label = escape(f'Open in Maps · {location.source.label()}')
            self.location_link.setText(f'<a href="{url}">{label}</a>')

        self.briefing_label.setText('Said on request, or on the daily briefing.')
        self.departure_label.setText('When the route time is known.')

        accounts = self.accounts()
        if accounts is None:
            for label in self.service_labels.values():
                label.setText(f'{label.text().split(" — ")[0]} — not available')
            return
        connected = accounts.connected_services()
        for service, label in self.service_labels.items():
            if service is GoogleService.MAPS:
                # Maps is paid for with the owner's own key, which is
                # restricted at Google. The key is the permission.
                label.setText('Google Maps — the API key is the permission')
                continue
            label.setText(f'{service.label()} — '
                          + ('connected' if service in connected else 'not connected'))
        self.service_note.setText(
            'Each service is connected on its own, in the owner\'s own browser, '
            'with the least permission it needs.' if connected
            else 'No Google service is connected.')
        self.refresh_account_note()

    def _finish_refresh(self):
        self._refresh_worker = None

    def _read_day(self):
        assistant = self.assistant()
        moment = datetime.now()
        result = []
        for read in (assistant.next_appointment, assistant.overdue_tasks):
            try:
                result.append((read(now=moment), ''))
            except Exception as error:
                result.append((None, str(error)))
        return result

    def _show_day(self, result, error):
        self._refresh_worker = None
        if error:
            self.appointment_label.setText(error)
            self.tasks_label.setText(error)
            return
        (appointment, calendar_error), (late, tasks_error) = result
        self.appointment_label.setText(calendar_error or (
            f'{appointment.title} · {appointment.when()}' if appointment is not None
            else 'No appointment is on the calendar.'))
        self.tasks_label.setText(tasks_error or (
            (f'{len(late)} task(s) are past their date: '
             + ', '.join(task.title for task in late[:3])) if late
            else 'No task is past their date.'))

    def refresh_account_note(self):
        """The client's own state, without ever showing the secret."""
        accounts = self.accounts()
        if accounts is None:
            self.account_note.setText('The Google account connection is not available.')
            self.maps_note.setText('')
            return
        described = accounts.describe()
        if described.get('configured'):
            self.account_note.setText(
                'Your Google Cloud client is set up. Connect one service at a time.')
        else:
            self.account_note.setText(
                'Your Google Cloud client is not set up yet. Use \"Set up Google account\" '
                'and follow the guide; it takes one page in the Google Cloud console.')
        if described.get('has_maps_key'):
            self.maps_note.setText('Google Maps key: set')
        else:
            self.maps_note.setText('Google Maps key: not set (travel time is not known)')
        self.refresh_maps_usage()

    def maps_controller(self):
        """The Maps controller, if the window has one."""
        return getattr(self.window_ref, 'maps_controller', None)

    def refresh_maps_usage(self):
        """How much of the owner's own daily limit has been used."""
        controller = self.maps_controller()
        if controller is None:
            self.maps_usage_label.setText('')
            return
        try:
            used = controller.used_today()
            cap = controller.daily_cap()
        except Exception:
            self.maps_usage_label.setText('')
            return
        self.maps_usage_label.setText(f'{used} of {cap} calls used today')
        if not self.maps_limit_field.text().strip():
            self.maps_limit_field.setText(str(cap))

    def save_maps_settings(self):
        """Keep the Maps key in the credential store, and the limit in the store.

        The key is never written to the ordinary store, never logged and
        never shown again after it is saved.
        """
        controller = self.maps_controller()
        if controller is None:
            self.maps_note.setText('The Google Maps services are not available.')
            return
        key = self.maps_key_field.text().strip()
        limit = self.maps_limit_field.text().strip()
        try:
            if key:
                controller.set_key(key)
            if limit:
                controller.set_daily_cap(int(limit))
        except Exception as error:
            self.maps_note.setText(f'The Maps settings were not saved: {error}')
            return
        self.maps_key_field.clear()
        self.maps_note.setText(
            'The Maps settings are saved. The key is in the Windows Credential Manager.')
        self.refresh()

    def _location(self):
        service = getattr(self.window_ref, 'location_service', None)
        if service is None:
            return None
        try:
            return service.current()
        except Exception:
            return None

    @staticmethod
    def _location_text(location) -> str:
        """Where the owner is, and how sure of it we are."""
        if location.source is LocationSource.APPROXIMATE:
            return (f'{location.label or "the area of this network"} — approximate, '
                    'from the network address, not your exact place.')
        if location.source is LocationSource.STALE:
            return (f'{location.label or "the last known place"} — an older reading, '
                    'not a current one.')
        if location.source is LocationSource.PC:
            return (f'{location.label or "where this computer is"} — this computer\'s '
                    'place, not necessarily yours.')
        accuracy = f', accurate to about {int(location.accuracy)} m' if location.accuracy else ''
        return f'{location.label or "your last known place"} — from your phone{accuracy}.'

    # -- the connections -----------------------------------------------------

    def connect_service(self):
        """Open the wizard, on the step that chooses the service."""
        self.open_setup(start=1)

    def open_setup(self, start: int = 0, *, service=None):
        """The guided connection to the owner's own Google account.

        The wizard is opened from this panel and goes back to it. It is
        not a new page: it is a dialog on top of the Personal Assistant
        panel that is already inside the M-CORE HUD v2.
        """
        accounts = self.accounts()
        if accounts is None:
            self.service_note.setText('The Google account connection is not available.')
            return None
        from desktop.google_wizard import GoogleConnectionWizard

        if self._wizard is not None and self._wizard.isVisible():
            self._wizard.raise_()
            self._wizard.activateWindow()
            return self._wizard
        wizard = GoogleConnectionWizard(accounts, parent=self.window_ref,
                                        on_changed=self.refresh)
        self._wizard = wizard
        if service is not None:
            index = wizard.service_box.findData(service)
            if index >= 0:
                wizard.service_box.setCurrentIndex(index)
            start = 1 if accounts.configured() else 0
        wizard.show_step(start if accounts.configured() else 0)
        wizard.show()
        return wizard

    def disconnect_service(self):
        """Disconnect one service and throw its token away."""
        accounts = self.accounts()
        if accounts is None:
            return
        chosen = self._ask_service()
        if chosen is None:
            return
        accounts.revoke(chosen)
        self.refresh()
        self.service_note.setText(f'{chosen.label()} is disconnected.')

    def _ask_service(self):
        """The service the owner picked, or nothing."""
        from PySide6.QtWidgets import QInputDialog

        from desktop.personal_assistant_commands import SERVICE_WORDS

        names = {service.label(): service for service in GoogleService}
        chosen, accepted = QInputDialog.getItem(
            self, 'Google services', 'Which service?', list(names), 0, False)
        if not accepted:
            return None
        return names.get(chosen)

    @staticmethod
    def _open(url: str) -> None:
        """Open a URL in the owner's own browser."""
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl

        QDesktopServices.openUrl(QUrl(url))


__all__ = ['PersonalAssistantPanel']
