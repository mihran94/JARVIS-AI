"""The new panel parts in a real window: language, time zone and reconciliation."""
import json
import time

import pytest
from PySide6.QtWidgets import QApplication

from desktop.app import Window


def spin(until, timeout=5):
    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(.005)
    assert until()


@pytest.fixture
def window(tmp_path, monkeypatch):
    from core.local_model import LocalModelStatus, LocalModelSupervisor

    monkeypatch.setattr(LocalModelSupervisor, 'status', lambda self: LocalModelStatus())
    window = Window(tmp_path)
    yield window
    window.exit_requested = True
    window.close()
    spin(lambda: not window._assistant_workers)
    QApplication.processEvents()
    window.deleteLater()
    QApplication.processEvents()


def test_the_notification_language_can_be_chosen_and_is_saved(window):
    panel = window.personal_assistant_panel
    assert panel.language_combo.count() == 3
    panel.language_combo.setCurrentIndex(panel.language_combo.findData('ta'))
    panel.save_notification_settings()
    assert window.personal_runtime.settings()['language'] == 'ta'


def test_the_time_zone_note_says_what_this_machine_can_do(window):
    panel = window.personal_assistant_panel
    panel.refresh_timezone_note()
    note = panel.timezone_note.text()
    assert note
    assert 'named zones' in note
    assert 'not installed' in note or 'present' in note


def test_the_time_zone_note_is_filled_before_the_assistant_exists(window):
    """The note is about this machine, so it is there either way."""
    panel = window.personal_assistant_panel
    assert panel.timezone_note.text()


def test_an_action_with_an_unknown_outcome_waits_for_the_owner(window):
    panel = window.personal_assistant_panel
    with window.store.connect() as db:
        db.execute("INSERT INTO jobs(id,app,status,detail) VALUES ('j-uncertain','Personal Assistant',"
                   "'outcome unknown',?)",
                   (json.dumps({'kind': 'update_sheet',
                                'arguments': {'id': 'sheet-1', 'range': 'A1:B2',
                                              'values': [['new']]}}),))
    panel.refresh_reconciliation()
    assert panel.reconcile_list.count() == 1
    assert 'j-uncertain' in panel.reconcile_list.item(0).text()


def test_the_owner_settles_an_action_and_nothing_is_run_again(window):
    panel = window.personal_assistant_panel
    with window.store.connect() as db:
        db.execute("INSERT INTO jobs(id,app,status,detail) VALUES ('j-owner','Personal Assistant',"
                   "'outcome unknown',?)",
                   (json.dumps({'kind': 'update_sheet',
                                'arguments': {'id': 'sheet-1', 'range': 'A1:B2',
                                              'values': [['new']]}}),))
    panel.refresh_reconciliation()
    panel.reconcile_list.setCurrentRow(0)
    panel.resolve_uncertain('completed')
    assert 'did happen' in panel.reconcile_note.text()
    assert panel.reconcile_list.count() == 0
    with window.store.connect() as db:
        row = db.execute("SELECT status FROM jobs WHERE id='j-owner'").fetchone()
    assert row['status'] == 'reconciled'


def test_the_history_shows_the_completion_time_and_the_output_path(window):
    panel = window.personal_assistant_panel
    with window.store.connect() as db:
        db.execute("INSERT INTO tasks(id,kind,status,detail) VALUES ('t-history','mission','completed',?)",
                   (json.dumps({'action': 'coding', 'at': 1767225600.0,
                                'details': {'path': 'C:/out/file.txt', 'sha256': ''}}),))
    panel.refresh_activity()
    row = None
    for index in range(panel.activity_list.count()):
        item = panel.activity_list.item(index)
        if item.data(256)['id'] == 't-history':
            row = item.data(256)
    assert row is not None
    assert row['completed_at']
    panel.activity_list.setCurrentRow(panel.activity_list.count() - 1)
    panel.show_activity_detail(panel.activity_list.currentItem())
    assert 'Completed at' in panel.activity_detail.toPlainText()
