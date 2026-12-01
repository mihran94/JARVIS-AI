"""The coding path that needs no Codex CLI: JARVIS does the work itself.

WHAT IS COVERED
    * When the Codex CLI is not installed, the coding request starts
      JARVIS's own coding mission instead of stopping.
    * The mission runs in the project, the change is made through the
      approval boundary, and the answer reaches the conversation.
    * The steps of the mission reach the Mission Control console.
    * A refused change changes nothing.
    * Emergency Stop cancels the coding mission.
"""
import json
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import subprocess
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication
from providers import routing

import desktop.app as desktop
from developer_studio.projects import SavedProject


def git(folder, *args):
    return subprocess.run(
        ['git', '-C', str(folder), '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
         *args], capture_output=True, text=True, check=True)


@pytest.fixture
def project(tmp_path):
    """A Git project whose test fails until the value is fixed."""
    folder = tmp_path / 'project-a'
    folder.mkdir()
    git(folder, 'init', '-b', 'main')
    (folder / 'app.py').write_text('VALUE = 1\n', encoding='utf-8')
    (folder / 'test_app.py').write_text(
        'from app import VALUE\n\n\ndef test_value():\n    assert VALUE == 2\n',
        encoding='utf-8')
    git(folder, 'add', '-A')
    git(folder, 'commit', '-m', 'first')
    return folder


def window(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    win = desktop.Window(tmp_path)
    monkeypatch.setattr(win, 'get_key', lambda provider: 'fake-key')
    monkeypatch.setattr(desktop.QMessageBox, 'warning',
                        staticmethod(lambda *args, **kwargs: None))
    return win, app


def save_project(win, name='project-a', path=None, tests=None):
    if tests is None:
        tests = f'{sys.executable} -m pytest -q'
    from developer_studio.projects import load_projects, save_projects
    projects = load_projects(win.store)
    projects.append(SavedProject(name=name, path=str(path), editor='VS Code',
                                  test_command=tests))
    save_projects(win.store, projects)


def answer_with(answers):
    """A provider that answers the mission with the given JSON."""
    remaining = list(answers)

    def stream(spec, model, key, messages, check, emit, **kwargs):
        if remaining:
            return remaining.pop(0)
        return json.dumps({'action': 'answer', 'answer': 'The work is done.',
                           'thought': 'Done.'})

    return stream


def wait_for(win, app, seconds=25):
    """Wait for the mission to start and then to finish."""
    deadline = time.monotonic() + seconds
    started = False
    while time.monotonic() < deadline:
        app.processEvents()
        if win.coding_mission_worker is not None:
            started = True
        elif started or (win.coding and win.coding.get('outcome')):
            return True
        time.sleep(0.01)
    return False


# ── the path ───────────────────────────────────────────────────────────────

def test_selected_api_agent_isolates_change_and_tests_need_separate_approval(tmp_path, monkeypatch, project):
    win, app = window(tmp_path, monkeypatch)
    try:
        save_project(win, path=project)
        routing.set_coding_provider(win.store, 'OpenAI')
        win.chat_provider.setCurrentText('Gemini')
        assert win.chat_provider.currentText() == 'Gemini'
        monkeypatch.setattr(win, 'codex_is_available', lambda: True)
        approvals = []
        providers = []
        (project / 'app.py').write_text('VALUE = 100  # owner edit\n', encoding='utf-8')

        def confirm(action):
            assert QThread.currentThread() is win.thread()
            approvals.append(action)
            return True

        monkeypatch.setattr(win, 'confirm', confirm)
        response = answer_with([
            json.dumps({'action': 'tool', 'tool': 'read_file',
                        'arguments': {'path': 'app.py'}, 'thought': 'Look first.'}),
            json.dumps({'action': 'tool', 'tool': 'write_file',
                        'arguments': {'path': 'app.py', 'content': 'VALUE = 2\n'},
                        'thought': 'The value is wrong.'}),
            json.dumps({'action': 'answer', 'answer': 'I changed app.py.', 'thought': 'Done.'}),
        ])

        def stream(spec, *args, **kwargs):
            assert QThread.currentThread() is not win.thread()
            providers.append(spec)
            return response(spec, *args, **kwargs)

        monkeypatch.setattr(win.router, 'stream', stream)
        command = 'fix the failing test in project-a and run tests'
        request = win.coding_request(command)
        assert request is not None and request.make_change and request.run_tests
        win.start_coding_task(request, command)
        assert 'OpenAI' in win.coding_pending[2].target
        win.finish_coding_approval(True)
        assert wait_for(win, app)
        outcome = win.coding['outcome']
        assert outcome.status == 'completed', outcome.summary
        assert outcome.test_status == 'not run'
        assert win.test_worker is None
        assert approvals and 'write_file' in approvals[0].target and approvals[0].digest
        assert providers and all(spec == win.router.spec('OpenAI') for spec in providers)
        assert (project / 'app.py').read_text(encoding='utf-8') == 'VALUE = 100  # owner edit\n'
        assert (Path(outcome.worktree) / 'app.py').read_text(encoding='utf-8') == 'VALUE = 2\n'
        assert 'VALUE = 1' in outcome.diff and 'VALUE = 2' in outcome.diff
        assert 'owner edit' not in outcome.diff
        step, _, approval, _ = win.coding_pending
        assert step['key'] == 'tests'
        assert approval.kind == 'run_project_tests'
        assert outcome.worktree in approval.target and 'pytest' in approval.target
        win.finish_coding_approval(True)
        deadline = time.monotonic() + 20
        while win.test_worker is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert outcome.test_status == 'passed', outcome.test_output
        assert any('changed app.py' in message['content'] for message in win.store.messages(win.session))
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_the_steps_reach_the_mission_console(tmp_path, monkeypatch, project):
    win, app = window(tmp_path, monkeypatch)
    try:
        save_project(win, path=project)
        monkeypatch.setattr('developer_studio.codex_task.codex_executable',
                            lambda: (_ for _ in ()).throw(ValueError('not installed')))
        monkeypatch.setattr(win, 'confirm', lambda action: True)
        monkeypatch.setattr(win.router, 'stream', answer_with([
            json.dumps({'action': 'tool', 'tool': 'list_files', 'arguments': {},
                        'thought': 'Look around.'}),
            json.dumps({'action': 'answer', 'answer': 'I looked.', 'thought': 'Done.'}),
        ]))
        request = win.coding_request('fix the value in project-a')
        win.start_coding_task(request, 'fix the value in project-a')
        win.finish_coding_approval(True)
        assert wait_for(win, app)
        labels = [entry['label'] for entry in win.mission_panel.timeline.entries()]
        assert any('list_files' in label for label in labels)
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_a_refused_change_changes_nothing(tmp_path, monkeypatch, project):
    win, app = window(tmp_path, monkeypatch)
    try:
        save_project(win, path=project)
        monkeypatch.setattr('developer_studio.codex_task.codex_executable',
                            lambda: (_ for _ in ()).throw(ValueError('not installed')))
        monkeypatch.setattr(win.router, 'stream', answer_with([
            json.dumps({'action': 'tool', 'tool': 'write_file',
                        'arguments': {'path': 'app.py', 'content': 'VALUE = 9\n'},
                        'thought': 'A guess.'}),
            json.dumps({'action': 'answer', 'answer': 'I tried.', 'thought': 'Done.'}),
        ]))
        # The owner declines every change.
        monkeypatch.setattr(win, 'confirm', lambda action: False)
        request = win.coding_request('fix the value in project-a')
        win.start_coding_task(request, 'fix the value in project-a')
        win.finish_coding_approval(True)
        assert wait_for(win, app)
        assert (project / 'app.py').read_text(encoding='utf-8') == 'VALUE = 1\n'
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_missing_selected_codex_does_not_send_project_to_another_agent(tmp_path, monkeypatch, project):
    win, app = window(tmp_path, monkeypatch)
    try:
        save_project(win, path=project)
        routing.set_coding_provider(win.store, 'Codex')
        monkeypatch.setattr(win, 'codex_is_available', lambda: False)
        monkeypatch.setattr(win.router, 'stream', lambda *a, **kw: pytest.fail('An API received a Codex project'))
        command = 'fix the value in project-a and run tests'
        win.start_coding_task(win.coding_request(command), command)
        assert 'Codex' in win.coding_pending[2].target
        win.finish_coding_approval(True)
        assert win.coding['outcome'].status == 'blocked'
        assert 'not available' in win.coding['outcome'].message
        assert win.coding_pending is None and win.test_worker is None
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_stop_inside_ui_approval_cannot_authorize_write(tmp_path, monkeypatch, project):
    win, app = window(tmp_path, monkeypatch)
    try:
        save_project(win, path=project)
        routing.set_coding_provider(win.store, 'MiniMax')
        monkeypatch.setattr(win.router, 'stream', answer_with([
            json.dumps({'action': 'tool', 'tool': 'write_file',
                        'arguments': {'path': 'app.py', 'content': 'VALUE = 9\n'},
                        'thought': 'A guess.'}),
        ]))

        def confirm(action):
            assert QThread.currentThread() is win.thread()
            win.stop()
            return True

        monkeypatch.setattr(win, 'confirm', confirm)
        command = 'fix the value in project-a'
        win.start_coding_task(win.coding_request(command), command)
        win.finish_coding_approval(True)
        assert wait_for(win, app)
        outcome = win.coding['outcome']
        assert outcome.status == 'cancelled', outcome.message
        assert (Path(outcome.worktree) / 'app.py').read_text(encoding='utf-8') == 'VALUE = 1\n'
        assert win.coding_pending is None
        win.resume()
        assert not win.coding_task_active()
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_changed_coding_selection_requires_a_new_review(tmp_path, monkeypatch, project):
    win, app = window(tmp_path, monkeypatch)
    try:
        save_project(win, path=project)
        routing.set_coding_provider(win.store, 'OpenAI')
        monkeypatch.setattr(win.router, 'stream', lambda *a, **kw: pytest.fail('New agent was not approved'))
        command = 'fix the value in project-a'
        win.start_coding_task(win.coding_request(command), command)
        assert 'OpenAI' in win.coding_pending[2].target
        routing.set_coding_provider(win.store, 'MiniMax')
        win.finish_coding_approval(True)
        assert win.coding['outcome'].status == 'blocked'
        assert 'changed' in win.coding['outcome'].message
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()
