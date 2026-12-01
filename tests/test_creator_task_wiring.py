"""Checks that a creator job is recorded as one durable task.

The record itself is covered by ``test_creator_task.py``. These tests cover
the seam: the video workflow opens the record, the stages are written into it,
and the record survives the window that made it.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.creator_task import COMPLETED, WORKING, CreatorTaskStore
from desktop.app import Window


def make_window(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    return app, window


def test_a_creator_task_is_opened_and_recorded(tmp_path):
    app, window = make_window(tmp_path)
    try:
        task = window.start_creator_task('a product video for the launch')
        assert task is not None
        assert task.request == 'a product video for the launch'
        assert [stage.name for stage in task.stages] == [
            'planning', 'research', 'assets', 'editing', 'revision', 'delivery']
        stage = window.record_creator_stage(
            'planning', COMPLETED, detail='Shot plan produced.',
            receipt={'shots': 4})
        assert stage.status == COMPLETED
        assert stage.receipt == {'shots': 4}
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_the_record_is_written_next_to_the_database(tmp_path):
    app, window = make_window(tmp_path)
    try:
        task = window.start_creator_task('a product video for the launch')
        stored = CreatorTaskStore(tmp_path / 'creator-tasks.json').get(task.id)
        assert stored is not None
        assert stored.request == 'a product video for the launch'
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_the_record_survives_the_window(tmp_path):
    app, window = make_window(tmp_path)
    task = window.start_creator_task('a product video for the launch')
    window.record_creator_stage('planning', COMPLETED, detail='Shot plan produced.')
    window.close()
    window.deleteLater()
    app.processEvents()

    reopened = CreatorTaskStore(tmp_path / 'creator-tasks.json').get(task.id)
    assert reopened is not None
    assert reopened.stage('planning').status == COMPLETED


def test_the_stages_are_shown_as_they_are_recorded(tmp_path):
    app, window = make_window(tmp_path)
    try:
        window.start_creator_task('a product video for the launch')
        text = window.creator_status.text()
        assert 'CREATOR TASK' in text
        assert 'planning: Working' in text
        window.record_creator_stage('planning', COMPLETED, detail='Shot plan produced.')
        assert 'planning: Completed' in window.creator_status.text()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def test_no_creator_task_means_no_claim(tmp_path):
    app, window = make_window(tmp_path)
    try:
        window.refresh_creator_status()
        assert window.creator_status.text() == ''
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
