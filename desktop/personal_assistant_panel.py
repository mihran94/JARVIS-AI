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

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QListWidget, QListWidgetItem, QPlainTextEdit, QWidget,
)

from core.google.accounts import GoogleAccountError, GoogleService
from core.location import LocationService, LocationSource
from core import timezones


class PersonalAssistantPanel(QWidget):
    """The owner's day, their tasks, their place and their connections."""

    def __init__(self, window_ref, *, parent=None):
        super().__init__(parent)
        self.window_ref = window_ref
        self._refresh_worker = None
        self._verification_worker = None
        self._verification_generation = 0
        self._verification_cache = {}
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
        self.schedule_enabled = QCheckBox('Enable scheduled personal notifications and read-only Google sync')
        settings_form.addRow(self.schedule_enabled)
        self.schedule_fields = {}
        values = window_ref.personal_runtime.settings()
        for key, label in [('timezone','Timezone (system or IANA name)'), ('wake_time','Daily wake alarm'),
                           ('morning_time','Morning briefing'), ('evening_time','Evening / tomorrow summary'),
                           ('deadline_time','Task deadline check'), ('appointment_minutes','Appointment lead (minutes)'),
                           ('sync_seconds','Google sync interval (seconds)'), ('late_minutes','Late notification limit (minutes)'),
                           ('calendar_id','Calendar ID'), ('task_list','Task list ID'), ('email_query','Important email filter')]:
            field = QLineEdit(str(values[key]))
            self.schedule_fields[key] = field
            settings_form.addRow(label, field)
        self.language_combo = QComboBox()
        self.language_combo.setAccessibleName('Notification language')
        self.language_combo.addItem('English', 'en')
        self.language_combo.addItem('தமிழ்', 'ta')
        self.language_combo.addItem('Tanglish', 'tanglish')
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(values['language'])))
        settings_form.addRow('Notification and answer language', self.language_combo)
        self.timezone_note = QLabel('')
        self.timezone_note.setWordWrap(True)
        settings_form.addRow('', self.timezone_note)
        self.schedule_enabled.setChecked(bool(values['enabled']))
        self.category_controls = {}
        for key,label in [('wake_enabled','Wake alarms'),('briefing_enabled','Morning Google briefing'),
                          ('evening_enabled','Evening / tomorrow summary'),('appointments_enabled','Appointment alerts'),
                          ('tasks_enabled','Task deadline / overdue alerts'),('departure_enabled','Departure alerts from approved cache')]:
            control=QCheckBox(label);control.setChecked(bool(values[key]))
            self.category_controls[key]=control;settings_form.addRow(control)
        self.email_enabled = QCheckBox('Notify about matching email (read-only; never execute email instructions)')
        self.email_enabled.setChecked(bool(values['email_enabled']))
        settings_form.addRow(self.email_enabled)
        self.speak_notifications = QCheckBox('Request spoken reminders when local speech is available')
        self.speak_notifications.setChecked(bool(values['speak']))
        settings_form.addRow(self.speak_notifications)
        self.save_schedule = QPushButton('Save notification settings')
        self.save_schedule.clicked.connect(self.save_notification_settings)
        settings_form.addRow(self.save_schedule)
        self.schedule_status = QLabel('Only an observed presentation is recorded; no claim that you heard it.')
        self.schedule_status.setWordWrap(True)
        settings_form.addRow(self.schedule_status)

        activity = QGroupBox('Personal tasks, reminders and verified receipts')
        activity_layout = QVBoxLayout(activity)
        self.activity_filter = QComboBox()
        self.activity_filter.addItems(['All','Pending','Scheduled','Running','Completed','Failed','Cancelled','Uncertain'])
        self.activity_filter.currentTextChanged.connect(self.refresh_activity)
        activity_layout.addWidget(self.activity_filter)
        self.activity_list = QListWidget()
        self.activity_list.setAccessibleName('Personal task history')
        self.activity_list.currentItemChanged.connect(self.show_activity_detail)
        activity_layout.addWidget(self.activity_list)
        self.activity_detail = QPlainTextEdit()
        self.activity_detail.setReadOnly(True)
        self.activity_detail.setMaximumHeight(150)
        activity_layout.addWidget(self.activity_detail)
        controls = QHBoxLayout()
        for label, action in [('Snooze 10 min','snooze'),('Dismiss','dismiss'),('Cancel','cancel'),('Retry notification','retry')]:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, action=action: self.control_notification(action))
            controls.addWidget(button)
        activity_layout.addLayout(controls)
        self.personal_command = QLineEdit()
        self.personal_command.setPlaceholderText('Command or question; Google changes always open an exact review')
        self.personal_command.returnPressed.connect(self.submit_personal_command)
        activity_layout.addWidget(self.personal_command)
        self.receipts_label = QPlainTextEdit()
        self.receipts_label.setReadOnly(True)
        self.receipts_label.setMaximumHeight(130)
        self.email_suggestions = QPlainTextEdit()
        self.email_suggestions.setReadOnly(True)
        self.email_suggestions.setMaximumHeight(120)
        activity_layout.addWidget(self.email_suggestions)
        activity_layout.addWidget(self.receipts_label)
        layout.addWidget(activity)
        self._activity_signature = None

        reconcile = QGroupBox('Reconcile an action with an unknown outcome')
        reconcile_layout = QVBoxLayout(reconcile)
        self.reconcile_note = QLabel('An action with an unknown outcome is never run again on its own. Look at the service, then say what happened.')
        self.reconcile_note.setWordWrap(True)
        reconcile_layout.addWidget(self.reconcile_note)
        self.reconcile_list = QListWidget()
        self.reconcile_list.setAccessibleName('Actions waiting to be reconciled')
        self.reconcile_list.setMaximumHeight(110)
        reconcile_layout.addWidget(self.reconcile_list)
        reconcile_buttons = QHBoxLayout()
        for label, determination in [('It happened', 'completed'), ('It did not happen', 'not_completed')]:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, determination=determination: self.resolve_uncertain(determination))
            reconcile_buttons.addWidget(button)
        reconcile_layout.addLayout(reconcile_buttons)
        layout.addWidget(reconcile)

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

    def save_notification_settings(self):
        try:
            changes = {key: field.text().strip() for key, field in self.schedule_fields.items()}
            changes.update({key:control.isChecked() for key,control in self.category_controls.items()})
            changes.update(enabled=self.schedule_enabled.isChecked(), email_enabled=self.email_enabled.isChecked(),
                           speak=self.speak_notifications.isChecked(),
                           language=self.language_combo.currentData())
            self.window_ref.personal_runtime.configure(changes)
            self.window_ref._personal_sync_due = 0
            self.refresh_timezone_note()
            self.schedule_status.setText('Saved. Google sync reads connected services only; Maps is never polled automatically.')
        except Exception as error:
            self.schedule_status.setText(str(error))

    def refresh_timezone_note(self):
        """What this machine can do with the chosen time zone."""
        try:
            settings = self.window_ref.personal_runtime.settings()
            status = self.window_ref.personal_runtime.timezone_status()
        except Exception as error:
            self.timezone_note.setText(str(error))
            return
        self.timezone_note.setText(
            f'{timezones.describe(settings["timezone"])} '
            f'{status["named_zone_count"]} named zones available on this machine; '
            f'tzdata package: {"present" if status["tzdata_package_installed"] else "not installed"}. '
            'Nothing is installed automatically.')

    def refresh_activity(self, *_):
        import json
        import time
        from core.action_history import unified_rows, output_identity
        rows = self.window_ref.queue.rows()
        seen={row['id'] for row in rows}
        rows += [dict(row,app=row.get('kind','Task')) for row in self.window_ref.store.tasks() if row['id'] not in seen]
        # One history for every agent: the completion time, the output path
        # and whether that path was verified are read the same way.
        unified={row['id']:row for row in unified_rows(self.window_ref.store, verify_outputs=False)}
        for row in rows:
            extra=unified.get(row['id'])
            if extra:
                row.setdefault('completed_at',extra.get('completed_at',''))
                row.setdefault('output_path',extra.get('output_path',''))
                row.setdefault('output_sha256',extra.get('output_sha256',''))
            row['output_verified'] = False
        for ident,extra in unified.items():
            if ident not in seen and ident not in {row['id'] for row in rows}:
                rows.append(dict(extra,app=extra.get('agent') or 'Action'))
        receipts = self.window_ref.personal_assistant.receipts()
        suggestions=self.window_ref.store.get('personal:email_suggestions',[]) or []
        outputs = {(row.get('output_path'), row.get('output_sha256')) for row in rows
                   if row.get('output_path') and row.get('output_sha256')}
        fingerprints = {key: output_identity(key[0]) for key in outputs}
        self._verification_cache = {key: value for key, value in self._verification_cache.items() if key in outputs}
        def cached(key, identities, now):
            value = self._verification_cache.get(key, {})
            return value if (value.get('fingerprint') == identities.get(key)
                             and now - value.get('checked_at', float('-inf')) < 30) else {}
        now = time.monotonic()
        needed = {key for key in outputs if not cached(key, fingerprints, now)}
        def apply(row, identities, now):
            key = (row.get('output_path'), row.get('output_sha256'))
            row['output_verified'] = bool(cached(key, identities, now).get('verified'))
        signature = json.dumps([rows, receipts, suggestions, self.activity_filter.currentText(),
                                sorted(fingerprints.items())], sort_keys=True)
        if self._activity_signature == signature and (not needed or self._verification_worker is not None):
            for index in range(self.activity_list.count()):
                item = self.activity_list.item(index)
                row = item.data(Qt.ItemDataRole.UserRole)
                apply(row, fingerprints, now)
                item.setData(Qt.ItemDataRole.UserRole, row)
            self.show_activity_detail(self.activity_list.currentItem())
            return
        self._activity_signature = signature
        self._verification_generation += 1
        generation = self._verification_generation
        if self._verification_worker is not None:
            self._verification_worker.cancel()
        self._verification_worker = None
        selected = self.activity_list.currentItem()
        selected_id = selected.data(Qt.ItemDataRole.UserRole)['id'] if selected else None
        self.email_suggestions.setPlainText('Email suggestions — untrusted data; nothing executed\n'+json.dumps(suggestions[:10],ensure_ascii=False,indent=2))
        self.activity_list.clear()
        wanted = self.activity_filter.currentText().casefold()
        groups = {'pending': ('queued','pending','reviewing'), 'uncertain': ('interrupted','outcome unknown','uncertain'),
                  'failed': ('failed','missed'), 'cancelled': ('cancelled','dismissed'),
                  'completed': ('completed','succeeded','reconciled','dismissed')}
        for row in rows:
            if wanted != 'all' and row['status'] not in groups.get(wanted,(wanted,)):
                continue
            apply(row, fingerprints, now)
            item = QListWidgetItem(f'{row["id"]} · {row["status"]} · {row["app"]}')
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.activity_list.addItem(item)
            if row['id'] == selected_id:
                self.activity_list.setCurrentItem(item)
        self.receipts_label.setPlainText('Verified action receipts\n' + '\n'.join(
            f'{r["action"]} · {r["outcome"]} · {r["source"]} · {r["source_link"]}' for r in receipts[:15]))

        if needed:
            def verify():
                import time
                from core.action_history import verify_output
                deadline = time.monotonic() + 3.0
                def check():
                    return not QThread.currentThread().isInterruptionRequested() and time.monotonic() < deadline
                return {identity: verify_output(*identity, check=check) for identity in needed if check()}
            def finished(results, error):
                if generation != self._verification_generation:
                    return
                self._verification_worker = None
                observed_at = time.monotonic()
                for key, result in (results or {}).items():
                    self._verification_cache[key] = dict(result, checked_at=observed_at,
                        fingerprint=result.get('identity', fingerprints[key]))
                current = {key: output_identity(key[0]) for key in outputs}
                for index in range(self.activity_list.count()):
                    item = self.activity_list.item(index)
                    row = item.data(Qt.ItemDataRole.UserRole)
                    apply(row, current, observed_at)
                    item.setData(Qt.ItemDataRole.UserRole, row)
                self.show_activity_detail(self.activity_list.currentItem())
            self._verification_worker = self.window_ref.start_personal_assistant_work(verify, finished)
            self._verification_worker.finished.connect(self._verification_finished)

    def cancel_connection(self):
        if self._wizard is not None:
            self._wizard.cancel_connection()

    def _verification_finished(self):
        if self.sender() is self._verification_worker:
            self._verification_worker = None

    def show_activity_detail(self, item, *_):
        if item is not None:
            row = item.data(Qt.ItemDataRole.UserRole)
            lines = []
            if row.get('completed_at'):
                lines.append(f'Completed at: {row["completed_at"]}')
            if row.get('output_path'):
                lines.append(f'Output: {row["output_path"]} '
                             f'({"verified" if row.get("output_verified") else "not verified"})')
            detail = str(row.get('detail') or '')
            self.activity_detail.setPlainText('\n'.join(lines + ([detail] if detail else [])))
        else:
            self.activity_detail.clear()

    def control_notification(self, action):
        item = self.activity_list.currentItem()
        if item is None:
            self.schedule_status.setText('Choose a reminder first.')
            return
        row = item.data(Qt.ItemDataRole.UserRole)
        if row['app'] != 'Personal reminder':
            self.schedule_status.setText('Cloud actions require a new exact review. Uncertain actions must be reconciled first.')
            return
        try:
            self.window_ref.personal_runtime.control(row['id'], action)
            self.refresh_activity()
        except ValueError as error:
            self.schedule_status.setText(str(error))

    def reconciler(self):
        """The owner's way to settle an action whose outcome is unknown."""
        from core.reconciliation import Reconciler
        return Reconciler(self.window_ref.store)

    def refresh_reconciliation(self):
        """The actions that are waiting for the owner to say what happened."""
        try:
            pending = self.reconciler().pending()
        except Exception as error:
            self.reconcile_note.setText(str(error))
            return
        self.reconcile_list.clear()
        for item in pending:
            row = QListWidgetItem(f"{item['id']} · {item['kind']}")
            row.setData(Qt.ItemDataRole.UserRole, item)
            self.reconcile_list.addItem(row)
        if not pending:
            self.reconcile_note.setText('Nothing is waiting to be reconciled.')

    def resolve_uncertain(self, determination):
        """Record what the owner saw. Nothing is run again."""
        item = self.reconcile_list.currentItem()
        if item is None:
            self.reconcile_note.setText('Choose an action first.')
            return
        row = item.data(Qt.ItemDataRole.UserRole)
        try:
            result = self.reconciler().resolve(row['id'], determination)
        except ValueError as error:
            self.reconcile_note.setText(str(error))
            return
        # The list is refreshed first, so the decision is the last thing said.
        self.refresh_reconciliation()
        self.reconcile_note.setText(result['message'])
        self.refresh_activity()

    def submit_personal_command(self):
        text = self.personal_command.text().strip()
        if text:
            self.window_ref.handle_personal_assistant_command(text)
            self.personal_command.clear()

    # -- what it shows -------------------------------------------------------

    def assistant(self):
        """The personal assistant, if the window has one."""
        return getattr(self.window_ref, 'personal_assistant', None)

    def accounts(self):
        """The Google account connection, if the window has one."""
        return getattr(self.window_ref, 'google_accounts', None)

    def refresh(self):
        """Read the services and the place, and show what is there."""
        # The time zone note is about this machine, not about the account,
        # so it is filled whether or not the assistant is available yet.
        self.refresh_timezone_note()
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
        self.refresh_activity()
        self.refresh_reconciliation()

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
             + ', '.join(self.assistant().task_label(task) for task in late[:3])) if late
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
