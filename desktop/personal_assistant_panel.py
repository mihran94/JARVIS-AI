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

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from core.google.accounts import GoogleAccountError, GoogleService
from core.location import LocationService, LocationSource


class PersonalAssistantPanel(QWidget):
    """The owner's day, their tasks, their place and their connections."""

    def __init__(self, window_ref, *, parent=None):
        super().__init__(parent)
        self.window_ref = window_ref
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
        moment = datetime.now()
        appointment = assistant.next_appointment(now=moment)
        self.appointment_label.setText(
            f'{appointment.title} · {appointment.when()}' if appointment is not None
            else 'No appointment is on the calendar.')
        late = assistant.overdue_tasks(now=moment)
        self.tasks_label.setText(
            (f'{len(late)} task(s) are past their date: '
             + ', '.join(task.title for task in late[:3])) if late
            else 'No task is past their date.')

        location = self._location()
        if location is None:
            self.location_label.setText('No location has been asked for yet.')
            self.location_link.setText('')
        else:
            self.location_label.setText(self._location_text(location))
            self.location_link.setText(f'Open in Maps · {location.source.label()}')
            self.location_link.setLink(location.maps_url(location))

        self.briefing_label.setText('Said on request, or on the daily briefing.')
        self.departure_label.setText('When the route time is known.')

        accounts = self.accounts()
        if accounts is None:
            for label in self.service_labels.values():
                label.setText(f'{label.text().split(" — ")[0]} — not available')
            return
        connected = accounts.connected_services()
        for service, label in self.service_labels.items():
            label.setText(f'{service.label()} — '
                          + ('connected' if service in connected else 'not connected'))
        self.service_note.setText(
            'Each service is connected on its own, in the owner\'s own browser, '
            'with the least permission it needs.' if connected
            else 'No Google service is connected.')

    def _location(self):
        service = getattr(self.window_ref, 'location_service', None)
        if service is None:
            return None
        try:
            return service.last()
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
        """Open Google's own sign-in page for one service."""
        accounts = self.accounts()
        if accounts is None:
            return
        from desktop.personal_assistant_commands import SERVICE_WORDS

        chosen = self._ask_service()
        if chosen is None:
            return
        try:
            request = accounts.begin(chosen)
        except GoogleAccountError as error:
            self.service_note.setText(str(error))
            return
        self.service_note.setText(
            f'Sign in to {chosen.label()} in the browser that opens, then come back.')
        self._open(accounts.authorization_url(request))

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
