"""Use the existing bounded visual editor before exporting the same CapCut project."""
import json
import os
from pathlib import Path
import time
import threading

from PySide6.QtCore import Qt, QObject, Signal, Slot

from automation.capcut_export import prepare_capcut_project, save_open_capcut_export, _capcut_ui
from desktop.capcut_visual import CapCutVisualWorker
from video_studio.verification import probe


class EpisodeNativeVisual(QObject):
    """Keep the visual QThread and screen capture owned by the GUI thread."""
    requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        from desktop.capcut_visual import CapCutCapture
        self.capture = CapCutCapture(self)
        self.requested.connect(self.start, Qt.ConnectionType.QueuedConnection)

    def perform(self, goal, key, model, check, allowed, target, progress):
        request = dict(goal=goal, key=key, model=model, check=check, allowed=allowed,
                       target=target, progress=progress, event=threading.Event(), cancelled=False)
        self.requested.emit(request)
        failure = None
        start_deadline = time.monotonic() + 15
        while not request['event'].wait(.1):
            if not request.get('worker') and time.monotonic() > start_deadline:
                request['cancelled'] = True
                raise RuntimeError('The CapCut visual controller did not respond on the GUI thread.')
            try:
                check()
            except Exception as error:
                failure = error
                request['cancelled'] = True
                if request.get('worker'):
                    request['worker'].requestInterruption()
        if failure:
            raise failure
        check()
        if request.get('status') != 'completed':
            raise RuntimeError(request.get('detail', 'CapCut did not verify its native edit.'))
        return request['detail']

    @Slot(object)
    def start(self, request):
        try:
            if request['cancelled']:
                request['event'].set()
                return
            worker = CapCutVisualWorker(request['goal'], request['key'], request['model'], self.capture,
                request['check'], request['allowed'], request['target'], self, max_actions=24, activate_on_start=True)
            request['key'] = ''
            request['worker'] = worker
            worker.progress.connect(request['progress'])
            worker.result.connect(lambda status, detail: request.update(status=status, detail=detail))
            def finished():
                worker.key = ''
                request.pop('worker', None)
                worker.deleteLater()
                request['event'].set()
            worker.finished.connect(finished)
            worker.start()
        except Exception as error:
            request.update(status='failed', detail=str(error), key='')
            request['event'].set()


def project_for_source(source, check, *, timeout=10, exclude=()):
    """Read native evidence only; never modify a CapCut draft behind its UI."""
    root = Path(os.environ.get('LOCALAPPDATA', '')) / 'CapCut/User Data/Projects/com.lveditor.draft'
    deadline = time.monotonic() + timeout
    while True:
        check()
        matches = []
        candidates = sorted(root.glob('*/draft_content.json'), key=lambda p: p.stat().st_mtime, reverse=True)[:100]
        for path in candidates:
            if path in exclude:
                continue
            try:
                value = json.loads(path.read_text(encoding='utf-8-sig'))
                videos = value.get('materials', {}).get('videos', [])
                if any(os.path.normcase(os.path.abspath(v.get('path', ''))) == os.path.normcase(str(Path(source).resolve())) for v in videos):
                    if any(t.get('type') == 'video' and t.get('segments') for t in value.get('tracks', [])):
                        matches.append((path, value))
            except (OSError, ValueError):
                continue
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise RuntimeError('Several CapCut projects contain this source; inspect the project before retrying.')
        if time.monotonic() >= deadline:
            raise RuntimeError('The imported CapCut video timeline could not be verified.')
        time.sleep(.25)


def title_for_episode(episode):
    # A short literal avoids clipped text in a portrait frame.
    return (episode.get('series') or 'EPISODE').strip()[:36]


def cyan_style(content):
    """Independent color evidence, rather than a model's style assertion."""
    if isinstance(content, dict):
        for key, value in content.items():
            if (key == 'color' and isinstance(value, list) and len(value) == 3
                    and all(type(v) in (int, float) and 0 <= v <= 1 for v in value)
                    and value[2] >= .4 and value[2] >= value[1] * .7
                    and value[2] > value[0] + .05 and value[1] > value[0] + .03):
                return True
            if cyan_style(value):
                return True
    elif isinstance(content, list):
        return any(cyan_style(v) for v in content)
    return False


def native_episode_edit(source, final, episode, check, executable, capture, key, model, progress, allowed, *, visual_editor=None, existing_project=None):
    if not key:
        raise ValueError('Add the Gemini key in API Providers for native CapCut visual editing.')
    title = title_for_episode(episode)
    root = Path(os.environ.get('LOCALAPPDATA', '')) / 'CapCut/User Data/Projects/com.lveditor.draft'
    if existing_project:
        path = Path(existing_project).resolve(strict=True) / 'draft_content.json'
        if path.parent.parent != root.resolve() or path.is_symlink():
            raise ValueError('Resume requires an existing native CapCut project.')
        before = json.loads(path.read_text(encoding='utf-8-sig'))
        videos = before.get('materials', {}).get('videos', [])
        if not any(os.path.normcase(os.path.abspath(v.get('path', ''))) == os.path.normcase(str(Path(source).resolve())) for v in videos):
            raise ValueError('The resumed CapCut project contains a different source.')
        with _capcut_ui(check) as ui:
            ui.bind_existing()
            target = (ui.pid, ui.editor)
    else:
        previous_drafts = set(root.glob('*/draft_content.json'))
        target = prepare_capcut_project(source, executable, check, return_target=True)
        path, before = project_for_source(source, check, exclude=previous_drafts)
    goal = ('Add ONE editable title reading exactly "' + title + '" for the opening 3 seconds. '
            'Use a free bold cinematic metallic/cyan text style, readable inside the portrait frame, '
            'below the face. Keep all video, original audio and the full timeline duration unchanged. '
            'Do not buy or use Pro assets. Do not export; the verified exporter will do that. '
            'Use Text > Add text > Default text, replace the text using ctrl+a, then style it. '
            'IMPORTANT: clicking the BODY of the Default text card only PREVIEWS it. After hovering/selecting '
            'the card, click its small cyan PLUS (+) in the LOWER-RIGHT corner to add a real timeline layer. '
            'Do not repeatedly click the card body. Previewing — Text is not an editable timeline layer. '
            'Once a text track exists, select it and replace its text in the right-side Text input. '
            'Font size is the small NUMBER to the RIGHT of the slider, not the B/U/I buttons below. '
            'After clicking the number, use ctrl+a, type 18, then enter; clicking repeatedly does not change it. '
            'Keep bold if already enabled. Scroll DOWN inside the right properties pane to reveal color/style controls. '
            'Stop with verified:false if the goal cannot be completed within the action budget.')
    if existing_project:
        goal = ('Continue the ALREADY OPEN project named "' + path.parent.name + '". '
                'It contains ONE editable opening title layer for the first 3 seconds. '
                'Keep that existing layer. Desired exact title: "' + title + '". '
                'If already correct, do not retype it. Finish its free cinematic styling: '
                'bold, size 18, cyan/silver color and dark shadow, positioned below the face. '
                'Font size is the small NUMBER to the RIGHT of the slider. '
                'To change it, click the number ONCE, ctrl+a ONCE, TYPE 18, then enter. '
                'Do not repeat ctrl+a instead of typing. Keep bold if already enabled. '
                'Font size and bold are near the TOP of the right properties pane: scroll UP if they are hidden. '
                'The title content box at the top is FIXED: scrolling inside that box will not scroll settings. '
                'For the observed 1280x720 layout, scroll over the LOWER settings area near normalized x=850,y=440, '
                'not y=250 which is the fixed text box. Check each fresh image before using a location. '
                'After setting font size, scroll DOWN for color/style presets. Stop scrolling when the needed controls are visible. '
                'For the cinematic cyan/metallic look, prefer the FREE BLUE shaded 3D preset in the SECOND row, SECOND column '
                'of Preset style. The FIRST-row second-column Aa preset is plain white with black outline: do not use that one. '
                'The BLUE tile is immediately LEFT of the GREEN Aa tile. In the observed 1280x720 layout '
                'with the fully visible two-row grid, its center is normalized x=753,y=468. '
                'x=787,y=468 is the GREEN tile and must not be used. Verify the fresh image matches before clicking. '
                'If the second row is clipped, scroll the settings slightly to reveal it before selecting it. '
                'Keep video, audio, timeline duration and the title first-3-second timing unchanged. '
                'Do NOT add text layers or import another video. Do not use Pro, buy, export or share. '
                'If the project name differs or controls cannot be used, stop with verified:false. '
                'Return done verified:true only after a fresh frame visibly proves the completed style.')
        for material in before.get('materials', {}).get('texts', []):
            try:
                saved_title = json.loads(material.get('content', '{}')).get('text')
            except (TypeError, ValueError):
                continue
            if saved_title == title and material.get('font_size') == 18:
                goal += ' Saved draft evidence: the exact title and size 18 are ALREADY saved. Keep them; concentrate on the blue shaded preset.'
    result = {}
    if visual_editor:
        detail = visual_editor(goal, key, model, check, allowed, target, progress)
        result.update(status='completed', detail=detail)
    else:
        worker = CapCutVisualWorker(goal, key, model, capture, check, allowed, target, max_actions=24)
        worker.result.connect(lambda status, detail: result.update(status=status, detail=detail), Qt.ConnectionType.DirectConnection)
        worker.progress.connect(progress, Qt.ConnectionType.DirectConnection)
        worker.run()
    check()
    if result.get('status') != 'completed':
        raise RuntimeError(result.get('detail', 'CapCut did not verify its native edit.'))
    # A model's assertion alone cannot count as a real native edit.
    deadline = time.monotonic() + 8
    while True:
        check()
        after = json.loads(path.read_text(encoding='utf-8-sig'))
        texts = {v['id']: v for v in after.get('materials', {}).get('texts', [])}
        verified = False
        for track in after.get('tracks', []):
            if track.get('type') != 'text':
                continue
            for segment in track.get('segments', []):
                content = texts.get(segment.get('material_id'), {}).get('content', '{}')
                try:
                    parsed = json.loads(content)
                    text = parsed.get('text')
                except (TypeError, ValueError):
                    continue
                timing = segment.get('target_timerange', {})
                if text == title and timing.get('start') == 0 and abs(timing.get('duration', 0) - 3_000_000) < 100_000:
                    verified = True
                    style = cyan_style(parsed)
        if verified:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError('CapCut did not save the requested editable opening title. Export was withheld.')
        time.sleep(.25)
    if after.get('duration') != before.get('duration'):
        raise RuntimeError('CapCut unexpectedly changed the episode duration. Inspect before exporting.')
    if not style:
        raise RuntimeError('CapCut saved the title but not the requested cyan/blue style. Export was withheld for visual review.')
    media_tracks = lambda data: [t for t in data.get('tracks', []) if t.get('type') in ('video', 'audio')]
    if media_tracks(after) != media_tracks(before):
        raise RuntimeError('CapCut unexpectedly changed a video or audio track. Inspect before exporting.')
    save_open_capcut_export(final, check, expected_target=target)
    check()
    info, original = probe(final), probe(source)
    if abs(info.duration - original.duration) > .5 or (original.has_audio and not info.has_audio):
        raise RuntimeError('CapCut export duration or audio differs from the reviewed source.')
    return dict(project=str(path.parent), title=title, visual_review=result['detail'])
