"""Episode production desk inside the existing Video Editor."""
import copy
import json
from pathlib import Path
from zipfile import ZipFile

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget, QTableWidget,
    QTableWidgetItem, QHeaderView, QScrollArea)

from video_studio.episodes import (Episodes, STAGES, chatgpt_prompt, flow_sheet,
                                  import_script, new_episode, subtitles, validate)


class EpisodeProjects(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.records = Episodes(window.store)
        self.episode = new_episode()
        self.setWindowTitle('Episode projects · ChatGPT → Google Flow → CapCut')
        self.resize(960, 740)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        row = QHBoxLayout()
        self.selection = QComboBox()
        self.selection.setMinimumWidth(300)
        row.addWidget(self.selection, 1)
        self.button(row, 'Open', self.open_selected)
        self.button(row, 'New episode', self.create)
        self.button(row, 'Save episode', self.save)
        layout.addLayout(row)
        form = QFormLayout()
        self.series, self.title = QLineEdit(), QLineEdit()
        self.number, self.duration = QSpinBox(), QSpinBox()
        self.number.setRange(1, 100000)
        self.duration.setRange(1, 14400)
        self.duration.setSuffix(' seconds')
        self.stage = QComboBox()
        self.stage.addItems(STAGES)
        for label, field in (('Series / project', self.series), ('Episode title', self.title),
                             ('Episode number', self.number), ('Target duration', self.duration),
                             ('Your production stage', self.stage)):
            form.addRow(label, field)
        layout.addLayout(form)
        tabs = QTabWidget()
        self.brief = self.text_tab(tabs, 'Brief')
        self.brief.setPlaceholderText('Story, audience, tone, opening hook, ending…')
        self.continuity = self.text_tab(tabs, 'Continuity')
        self.continuity.setPlaceholderText('Character appearance, costumes, voices, references, previous episode…')
        self.script = self.text_tab(tabs, 'Script')
        scene_page = QWidget()
        scene_layout = QVBoxLayout(scene_page)
        self.scenes = QTableWidget(0, 4)
        self.scenes.setHorizontalHeaderLabels(['Seconds', 'Flow prompt', 'Tamil narration', 'English subtitle'])
        self.scenes.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.scenes.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        scene_layout.addWidget(self.scenes)
        scene_buttons = QHBoxLayout()
        self.button(scene_buttons, 'Add scene', self.add_scene)
        self.button(scene_buttons, 'Remove selected scene', self.remove_scene)
        scene_layout.addLayout(scene_buttons)
        tabs.addTab(scene_page, 'Scenes')
        self.response = self.text_tab(tabs, 'ChatGPT response')
        self.response.setPlaceholderText('Paste the complete ChatGPT response here, then select Import response.')
        assets = QWidget()
        asset_layout = QVBoxLayout(assets)
        self.clips = QPlainTextEdit()
        self.clips.setPlaceholderText('One downloaded clip path per line, in scene order.')
        asset_layout.addWidget(self.clips)
        self.button(asset_layout, 'Choose downloaded clips', self.choose_clips)
        asset_form = QFormLayout()
        self.capcut_project, self.export_path = QLineEdit(), QLineEdit()
        self.chatgpt_url, self.flow_url = QLineEdit(), QLineEdit()
        asset_form.addRow('ChatGPT conversation link', self.chatgpt_url)
        asset_form.addRow('Google Flow project link', self.flow_url)
        asset_form.addRow('CapCut project name / location', self.capcut_project)
        asset_form.addRow('Exported MP4 path', self.export_path)
        asset_layout.addLayout(asset_form)
        self.button(asset_layout, 'Choose exported MP4', self.choose_export)
        tabs.addTab(assets, 'Clips && CapCut')
        self.notes = self.text_tab(tabs, 'Edit notes')
        self.notes.setPlaceholderText('Cuts, music, narration, captions, review changes, next step…')
        layout.addWidget(tabs, 1)
        tools = QHBoxLayout()
        self.button(tools, 'Prepare in ChatGPT', self.open_chatgpt)
        self.button(tools, 'Import response', self.import_response)
        self.button(tools, 'Copy prompts / open Flow', self.open_flow)
        self.button(tools, 'CapCut controls', self.open_capcut)
        layout.addLayout(tools)
        actions = QHBoxLayout()
        self.button(actions, 'Export episode pack', self.export_pack)
        self.history = QComboBox()
        actions.addWidget(self.history, 1)
        self.button(actions, 'Restore revision', self.restore)
        layout.addLayout(actions)
        auto = QHBoxLayout()
        self.credit_limit = QSpinBox()
        self.credit_limit.setRange(0, 10000)
        self.credit_limit.setSpecialValueText('Check credits / quote first')
        self.credit_limit.setToolTip('Zero reads the balance and quotes the whole episode without generating clips.')
        auto.addWidget(self.credit_limit, 1)
        self.aspect = QComboBox()
        self.aspect.addItems(['9:16', '16:9'])
        auto.addWidget(self.aspect)
        self.resolution = QComboBox()
        self.resolution.addItems(['720p', '360p'])
        auto.addWidget(self.resolution)
        self.button(auto, 'Run automatically', self.start_auto)
        self.button(auto, 'Resume / approve quote', self.resume_auto)
        self.auto_cancel = self.button(auto, 'Cancel job', self.cancel_auto)
        layout.addLayout(auto)
        setup = QHBoxLayout()
        self.button(setup, 'Connect ChatGPT', lambda: self.connect_auto('chatgpt'))
        self.button(setup, 'Connect Google Flow', lambda: self.connect_auto('flow'))
        self.button(setup, 'Import KAAVALAN season pack', self.import_season)
        layout.addLayout(setup)
        self.status = QLabel('Stages are your production notes. Browser generation and CapCut export require actual completion in those apps.')
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.refresh_selection()
        self.load(self.episode)

    def button(self, layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(lambda: self.run(callback))
        layout.addWidget(button)
        return button

    def text_tab(self, tabs, label):
        field = QPlainTextEdit()
        tabs.addTab(field, label)
        return field

    def run(self, callback):
        try:
            self.window.policy.ticket()
            callback()
        except (ValueError, OSError, TypeError) as error:
            QMessageBox.warning(self, 'Episode project', str(error))
        except Exception as error:
            QMessageBox.warning(self, 'Action unavailable', str(error))

    def collect(self):
        value = copy.deepcopy(self.episode)
        try:
            scenes = []
            for row in range(self.scenes.rowCount()):
                cells = [self.scenes.item(row, column).text() if self.scenes.item(row, column) else ''
                         for column in range(4)]
                original = self.scenes.item(row, 0).data(Qt.ItemDataRole.UserRole) or {}
                scenes.append(dict(original, seconds=float(cells[0]), flow_prompt=cells[1], narration=cells[2], subtitle=cells[3]))
        except ValueError as error:
            raise ValueError('Enter the length of every scene in seconds.') from error
        value.update(series=self.series.text(), title=self.title.text(),
                     number=self.number.value(), duration=self.duration.value(),
                     stage=self.stage.currentText(), scenes=scenes,
                     chatgpt_url=self.chatgpt_url.text(), flow_url=self.flow_url.text(),
                     clips=[p.strip() for p in self.clips.toPlainText().splitlines() if p.strip()],
                     capcut_project=self.capcut_project.text(), export_path=self.export_path.text())
        for key in ('brief', 'continuity', 'script', 'notes', 'response'):
            value[key] = getattr(self, key).toPlainText()
        return value

    def load(self, episode, *, dirty=False):
        self.episode = copy.deepcopy(episode)
        if not dirty:
            self.saved_snapshot = copy.deepcopy(episode)
        for key in ('series', 'title', 'capcut_project', 'export_path', 'chatgpt_url', 'flow_url'):
            getattr(self, key).setText(episode.get(key, ''))
        for key in ('number', 'duration'):
            getattr(self, key).setValue(episode[key])
        self.stage.setCurrentText(episode['stage'])
        for key in ('brief', 'continuity', 'script', 'notes', 'response'):
            getattr(self, key).setPlainText(episode[key])
        self.scenes.setRowCount(0)
        for scene in episode['scenes']:
            self.add_scene(scene)
        self.clips.setPlainText('\n'.join(episode['clips']))
        self.history.clear()
        for old in episode.get('history', []):
            self.history.addItem(f'Revision {old["revision"]} · {old.get("updated_at", "")}', old)

    def add_scene(self, scene=None):
        scene = scene or dict(seconds=8, flow_prompt='', narration='', subtitle='')
        row = self.scenes.rowCount()
        self.scenes.insertRow(row)
        for column, key in enumerate(('seconds', 'flow_prompt', 'narration', 'subtitle')):
            self.scenes.setItem(row, column, QTableWidgetItem(str(scene[key])))
        self.scenes.item(row, 0).setData(Qt.ItemDataRole.UserRole, copy.deepcopy(scene))
        self.scenes.setRowHeight(row, 100)

    def remove_scene(self):
        row = self.scenes.currentRow()
        if row >= 0:
            self.scenes.removeRow(row)

    def refresh_selection(self):
        self.selection.clear()
        for episode in self.records.all():
            self.selection.addItem(f'{episode["series"]} · EP {episode["number"]}: {episode["title"]} · {episode["stage"]}', episode)
            if episode['id'] == self.episode['id']:
                self.selection.setCurrentIndex(self.selection.count() - 1)

    def discard_ok(self):
        if self.collect() == self.saved_snapshot:
            return True
        return QMessageBox.question(self, 'Unsaved episode', 'Discard unsaved episode changes?') == QMessageBox.Yes

    def create(self):
        if self.discard_ok():
            value = new_episode()
            value.update(series=self.series.text(), continuity=self.continuity.toPlainText(),
                         number=self.number.value() + 1)
            self.load(value)

    def open_selected(self):
        value = self.selection.currentData()
        if value and self.discard_ok():
            # Re-read so another dialog cannot leave this selection stale.
            value = next(e for e in self.records.all() if e['id'] == value['id'])
            self.load(value)
            self.status.setText('Episode reopened. Saved stages do not replay external actions.')

    def save(self):
        self.episode = self.records.save(self.collect())
        self.load(self.episode)
        self.refresh_selection()
        self.status.setText(f'Episode saved · revision {self.episode["revision"]}.')

    def restore(self):
        old = self.history.currentData()
        if old and self.discard_ok():
            value = copy.deepcopy(old)
            value.update(revision=self.episode['revision'], history=self.episode.get('history', []))
            self.load(value, dirty=True)
            self.status.setText('Earlier revision loaded. Save episode to keep it as a new revision.')

    def open_chatgpt(self):
        prompt = chatgpt_prompt(self.collect())
        self.save()
        QApplication.clipboard().setText(prompt)
        if not QDesktopServices.openUrl(QUrl(self.episode.get('chatgpt_url') or 'https://chatgpt.com/')):
            raise ValueError('Could not open ChatGPT. The episode prompt is on the clipboard.')
        self.status.setText('Episode saved. Paste the copied prompt into ChatGPT, then paste its JSON into ChatGPT response and import it.')

    def import_response(self):
        updated = import_script(self.collect(), self.response.toPlainText())
        self.load(updated, dirty=True)
        self.status.setText('Script and scenes imported for review. Save episode to keep this draft.')

    def open_flow(self):
        if hasattr(self.window, 'plugin_enabled') and not self.window.plugin_enabled('Google Flow'):
            raise ValueError('Google Flow is disabled in Settings → Plugins.')
        text = flow_sheet(self.collect())
        if not text:
            raise ValueError('Import or write scene prompts first.')
        self.save()
        QApplication.clipboard().setText(text)
        if not QDesktopServices.openUrl(QUrl(self.episode.get('flow_url') or 'https://flow.google.com/')):
            raise ValueError('Could not open Flow. Scene prompts are on the clipboard.')
        self.status.setText('Prompts copied. Generate clips in Flow, download them, then attach them in Clips & CapCut.')

    def choose_clips(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Downloaded Flow clips', '', 'Video clips (*.mp4 *.mov *.webm *.mkv)')
        if paths:
            self.clips.setPlainText('\n'.join(dict.fromkeys(self.collect()['clips'] + paths)))

    def choose_export(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Exported CapCut MP4', '', 'MP4 (*.mp4)')
        if path:
            self.export_path.setText(path)

    def open_capcut(self):
        self.save()
        self.accept()
        self.window.open_section('Video Editor')
        self.window.edit_in_capcut()

    def import_season(self):
        from video_studio.season_pack import read_season_pack
        if not self.discard_ok():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'KAAVALAN season pack', '', 'ZIP (*.zip)')
        if path:
            value = read_season_pack(path)
            existing = next((e for e in self.records.all() if e['id'] == value['id']), None)
            self.load(existing or self.records.save(value))
            self.refresh_selection()
            self.status.setText('Imported all 7 episodes as one 42-scene video, 5 minutes 15 seconds. Source files are unchanged.')

    def worker_busy(self):
        worker = getattr(self.window, 'episode_worker', None)
        return worker is not None and worker.isRunning()

    def start_auto(self):
        from video_studio.episode_runs import EpisodeRuns
        if self.worker_busy() or getattr(self.window, 'worker', None) is not None:
            raise ValueError('Finish or cancel the current task first.')
        self.save()
        folder = QFileDialog.getExistingDirectory(self, 'Choose the folder for this episode’s clips and MP4')
        if not folder:
            return
        run = EpisodeRuns(self.window.store).create(self.episode, folder, self.credit_limit.value(),
                                                    self.aspect.currentText(), self.resolution.currentText())
        self.launch_auto(run)

    def resume_auto(self):
        from video_studio.episode_runs import EpisodeRuns
        runs = EpisodeRuns(self.window.store)
        available = [r for r in runs.all(self.episode['id']) if r['status'] != 'completed']
        if not available:
            raise ValueError('There is no unfinished episode job.')
        run = available[0]
        quote = run.get('quote')
        if quote:
            if quote['remaining'] > quote['balance']:
                # Re-read credits without dispatching a clip; existing zero budget remains zero.
                self.status.setText('Rechecking available credits; no clips will start without an adequate approved limit.')
            else:
                run = copy.deepcopy(run)
                run['credits'] = max(run['credits'], run['reserved'] + quote['remaining'])
        self.launch_auto(run)

    def connect_auto(self, provider):
        self.launch_auto(None, connect=provider)

    def launch_auto(self, run, *, connect=''):
        from desktop.episode_worker import EpisodeWorker
        from security.policy import Action, ApprovalScope
        from video_studio.episode_runs import EpisodeRuns
        if self.worker_busy() or getattr(self.window, 'worker', None) is not None:
            raise ValueError('Finish or cancel the current task first.')
        if connect:
            summary = 'Open a dedicated ' + connect + ' browser window for you to sign in. No prompts or videos will be submitted.'
        else:
            references = [Path(p).name for p in run['episode'].get('reference_members', [])]
            summary = json.dumps(dict(episode=run['episode']['title'], duration=run['episode']['duration'],
                brief=run['episode']['brief'], output_folder=run['folder'],
                resume_native_project=run.get('native_project', ''),
                flow_credit_limit=run['credits'], format=run['aspect'], resolution=run['resolution'],
                upload_to_Google_Flow=references, send_to_ChatGPT='Episode brief, script and continuity only if a new script is needed',
                send_to_Gemini='CapCut screenshots and the opening-title editing goal, using the existing configured provider',
                capcut_goal='Add an editable opening title: ' + (run['episode'].get('series') or 'EPISODE')[:36] + '; free bold cinematic metallic/cyan styling, below the face, preserve video/audio/duration',
                stages='Create script if needed; quote credits; generate and download each scene; assemble cuts/audio/captions; create a CapCut project; visually edit its native title layer; export that same project',
                note='Needs the PC awake. CapCut will take foreground control. A zero limit only quotes. No subscriptions or credit purchases.'), ensure_ascii=False, indent=2)
        action = Action('episode_browser_connection' if connect else 'episode_production', summary,
                        approval_scope=ApprovalScope.ALWAYS)
        def start():
            if run:
                EpisodeRuns(self.window.store).change(run['id'], lambda value: value.update(credits=run['credits']))
            worker = EpisodeWorker(self.window, run_id=run['id'] if run else '', connect=connect)
            self.window.episode_worker = worker
            worker.progress.connect(self.status.setText)
            worker.result.connect(lambda status, message: self.status.setText(status + ': ' + message))
            worker.finished.connect(lambda: self.auto_finished(worker))
            self.auto_enabled(False)
            worker.start()
        self.window.gateway.run(action, self.window.confirm, start)

    def auto_enabled(self, enabled):
        for cls in (QPushButton, QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTableWidget):
            for widget in self.findChildren(cls):
                widget.setEnabled(enabled)
        self.auto_cancel.setEnabled(True)

    def cancel_auto(self):
        worker = getattr(self.window, 'episode_worker', None)
        if worker:
            worker.requestInterruption()
            self.status.setText('Cancelling; waiting for the active step to stop. No generation will be automatically retried.')

    def auto_finished(self, worker):
        self.auto_enabled(True)
        self.window.episode_worker = None
        current = (next((e for e in self.records.all() if e['id'] == self.episode['id']), None)
                   if worker.run_id else None)
        if current:
            self.load(current)
            self.refresh_selection()
        worker.deleteLater()
        if getattr(self.window, 'episode_close_pending', False) or getattr(self.window, 'close_when_done', False):
            self.window.episode_close_pending = False
            self.window.close()

    def export_pack(self):
        value = validate(self.collect())
        path, _ = QFileDialog.getSaveFileName(self, 'Export episode handoff', 'episode-pack.zip', 'ZIP (*.zip)')
        if not path:
            return
        self.save()
        value = self.episode
        # Exclusive creation avoids replacing an existing delivery or backup.
        with ZipFile(path, 'x') as archive:
            archive.writestr('episode.json', json.dumps(value, ensure_ascii=False, indent=2))
            archive.writestr('script.txt', value['script'])
            archive.writestr('flow-prompts.txt', flow_sheet(value))
            archive.writestr('english.srt', subtitles(value))
            archive.writestr('capcut-checklist.txt', 'Import downloaded clips in scene order. Add narration and english.srt.\n'
                'Check continuity, music levels, caption timing and final duration. Preview before export.\n'
                'Clip paths (media is not included):\n' + '\n'.join(value['clips']) + '\n\nEdit notes:\n' + value['notes'])
        self.status.setText(f'Episode pack saved: {Path(path).name}. Media files are referenced; subtitles need a timing review.')

    def closeEvent(self, event):
        if self.discard_ok():
            event.accept()
        else:
            event.ignore()

    def reject(self):
        if self.discard_ok():
            super().reject()


def open_episode_projects(window):
    window.policy.ticket()
    dialog = getattr(window, 'episode_projects_dialog', None)
    if dialog is None:
        dialog = EpisodeProjects(window)
        window.episode_projects_dialog = dialog
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
