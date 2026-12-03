import json
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication, QMainWindow

from core.store import Store
from desktop.episode_projects import EpisodeProjects
from security.policy import Policy
from video_studio.episodes import (Episodes, chatgpt_prompt, flow_sheet, import_script,
                                  new_episode, subtitles)


def episode():
    value = new_episode()
    value.update(title='காவலன்', series='Mystery', duration=16)
    value['scenes'] = [dict(seconds=8, flow_prompt=f'Shot {i}', narration='காவலன்', subtitle='Guardian')
                       for i in range(2)]
    return value


def test_restart_isolation_and_stale_write(tmp_path):
    path = tmp_path / 'history.sqlite3'
    records = Episodes(Store(path))
    saved = records.save(episode())
    other = episode()
    other['number'] = 2
    records.save(other)
    stale = dict(saved)
    saved['script'] = 'New script'
    updated = records.save(saved)
    with pytest.raises(ValueError, match='another window'):
        records.save(stale)
    reopened = Episodes(Store(path)).all()
    assert len(reopened) == 2
    assert reopened[0]['script'] == 'New script'
    assert reopened[0]['history'][0]['script'] == ''
    assert updated['revision'] == 2


@pytest.mark.parametrize('bad', [dict(scenes=[{}]), dict(duration=True), dict(scenes='bad'),
                               dict(duration=17), dict(clips=[None])])
def test_bad_import_cannot_overwrite_saved_episode(tmp_path, bad):
    records = Episodes(Store(tmp_path / 'db.sqlite3'))
    saved = records.save(episode())
    with pytest.raises(ValueError):
        records.save(dict(saved, **bad))
    assert records.all()[0] == saved


def test_script_import_timing_and_untrusted_fields():
    original = episode()
    imported = import_script(original, '```json\n' + json.dumps(dict(script='தமிழ்', scenes=original['scenes'], id='evil', stage='Delivered')) + '\n```')
    assert imported['id'] == original['id']
    assert imported['stage'] == 'Idea'
    assert imported['script'] == 'தமிழ்'
    assert original['script'] == ''
    assert '00:00:08,000 --> 00:00:16,000' in subtitles(imported)
    assert 'Scene 2 · 8s' in flow_sheet(imported)
    assert '16 seconds' in chatgpt_prompt(imported)


def test_dialog_import_save_reopen_and_revision_restore(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    parent = QMainWindow()
    parent.store = Store(tmp_path / 'db.sqlite3')
    parent.policy = Policy()
    dialog = EpisodeProjects(parent)
    try:
        dialog.load(episode())
        dialog.save()
        ident = dialog.episode['id']
        dialog.response.setPlainText(json.dumps(dict(script='New script', scenes=episode()['scenes'])))
        dialog.import_response()
        assert dialog.collect() != dialog.saved_snapshot
        assert Episodes(parent.store).all()[0]['script'] == ''
        dialog.save()
        assert Episodes(parent.store).all()[0]['id'] == ident
        assert Episodes(parent.store).all()[0]['script'] == 'New script'
        dialog.history.setCurrentIndex(0)
        dialog.restore()
        assert dialog.script.toPlainText() == ''
        assert dialog.collect() != dialog.saved_snapshot
        dialog.save()
        reopened = EpisodeProjects(parent)
        reopened.open_selected()
        assert reopened.episode['revision'] == 3
        assert reopened.script.toPlainText() == ''
    finally:
        parent.deleteLater()
        app.processEvents()


def test_handoff_copies_prompt_without_submitting_or_claiming_video(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    parent = QMainWindow()
    parent.store = Store(tmp_path / 'db.sqlite3')
    parent.policy = Policy()
    dialog = EpisodeProjects(parent)
    urls = []
    monkeypatch.setattr('desktop.episode_projects.QDesktopServices.openUrl', lambda url: urls.append(url.toString()) or True)
    try:
        dialog.load(episode())
        dialog.open_chatgpt()
        assert 'Create this episode' in QApplication.clipboard().text()
        dialog.open_flow()
        assert 'Shot 0' in QApplication.clipboard().text()
        assert urls == ['https://chatgpt.com/', 'https://flow.google.com/']
        assert dialog.episode['stage'] == 'Idea'
        assert dialog.episode['export_path'] == ''
    finally:
        parent.deleteLater()
        app.processEvents()


def test_pack_contains_saved_revision_and_editable_subtitles(tmp_path, monkeypatch):
    from zipfile import ZipFile
    app = QApplication.instance() or QApplication([])
    parent = QMainWindow()
    parent.store = Store(tmp_path / 'db.sqlite3')
    parent.policy = Policy()
    dialog = EpisodeProjects(parent)
    path = tmp_path / 'pack.zip'
    monkeypatch.setattr('desktop.episode_projects.QFileDialog.getSaveFileName', lambda *a: (str(path), 'ZIP'))
    try:
        dialog.load(episode())
        dialog.export_pack()
        with ZipFile(path) as pack:
            assert json.loads(pack.read('episode.json'))['revision'] == 1
            assert '00:00:16,000' in pack.read('english.srt').decode()
            assert len(pack.namelist()) == 5
        before = path.read_bytes()
        with pytest.raises(FileExistsError):
            dialog.export_pack()
        assert path.read_bytes() == before
    finally:
        parent.deleteLater()
        app.processEvents()


def test_existing_video_voice_route_opens_episode_desk(tmp_path):
    from desktop.app import Window
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    try:
        assert window.route_video_brief('episode manage pannu')
        assert window.episode_projects_dialog.isVisible()
        assert isinstance(window.episode_projects_dialog, EpisodeProjects)
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
