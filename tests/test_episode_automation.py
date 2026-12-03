import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from unittest.mock import AsyncMock
from zipfile import ZipFile

import pytest

from core.store import Store
from video_studio.episode_pipeline import CreditApprovalRequired, EpisodePipeline, episode_plan
from video_studio.episode_runs import EpisodeRuns, ReconciliationRequired, file_receipt, verify_receipt
from video_studio.episodes import Episodes, new_episode, subtitles
from video_studio.season_pack import read_season_pack


def test_flow_refuses_changed_site_and_ambiguous_controls():
    from automation.flow_episode import FlowEpisode
    flow = FlowEpisode(SimpleNamespace(page=SimpleNamespace(url='https://accounts.google.com/')), lambda: None)
    with pytest.raises(ValueError, match='sign-in'):
        flow.guard()
    flow.session.page.url = 'https://flow.google.com/project/test'
    locator = SimpleNamespace(count=AsyncMock(return_value=2), is_visible=AsyncMock(return_value=True))
    with pytest.raises(ValueError, match='No control was guessed'):
        asyncio.run(flow.unique(locator, 'generation button'))


def test_flow_settings_change_is_detected_before_click():
    from automation.flow_episode import FlowEpisode
    toggle = SimpleNamespace(inner_text=AsyncMock(return_value='Video 720p 8s'))
    page = SimpleNamespace(url='https://flow.google.com/project/test', get_by_role=Mock(return_value=toggle))
    flow = FlowEpisode(SimpleNamespace(page=page), lambda: None)
    flow.settings = 'Video 360p 8s'
    with pytest.raises(ValueError, match='settings changed'):
        asyncio.run(flow.generate([]))
    assert page.get_by_role.call_count == 1


@pytest.mark.parametrize('pressed', ['true', 'false', None])
def test_flow_agent_must_be_confirmed_off_before_filling_prompt(pressed):
    from automation.flow_episode import FlowEpisode
    absent = SimpleNamespace(count=AsyncMock(return_value=0))
    agent = SimpleNamespace(count=AsyncMock(return_value=1), is_visible=AsyncMock(return_value=True),
                            get_attribute=AsyncMock(return_value=pressed))
    box = SimpleNamespace(count=AsyncMock(return_value=1), is_visible=AsyncMock(return_value=True),
                          fill=AsyncMock(), evaluate=AsyncMock(return_value='exact scene'))
    page = SimpleNamespace(url='https://flow.google.com/project/test', get_by_role=Mock(
        side_effect=lambda role, **kw: absent if role == 'checkbox' else (agent if role == 'button' else box)))
    flow = FlowEpisode(SimpleNamespace(page=page), lambda: None)
    if pressed == 'false':
        asyncio.run(flow.fill('exact scene'))
        box.fill.assert_awaited_once_with('exact scene')
    else:
        with pytest.raises(ValueError):
            asyncio.run(flow.fill('exact scene'))
        box.fill.assert_not_awaited()


def episode():
    value = new_episode()
    value.update(title='Episode automation test', duration=2,
                 scenes=[dict(seconds=1, flow_prompt='Scene', narration='Dialogue', subtitle='Caption') for _ in range(2)])
    return value


def test_credit_claims_are_atomic_across_workers(tmp_path):
    store = Store(tmp_path / 'db.sqlite3')
    runs = EpisodeRuns(store)
    run = runs.create(episode(), tmp_path, 15, '9:16', '720p')
    def claim(index):
        try:
            EpisodeRuns(store).claim(run['id'], str(index), credits=10)
            return True
        except ValueError:
            return False
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(claim, range(2))) == [False, True]
    assert runs.get(run['id'])['reserved'] == 10
    key = next(iter(runs.get(run['id'])['steps']))
    with pytest.raises(ReconciliationRequired):
        runs.claim(run['id'], key, credits=0)
    with pytest.raises(ReconciliationRequired):
        runs.step(run['id'], key)


def test_missing_or_changed_download_never_counts_as_verified(tmp_path):
    path = tmp_path / 'scene.mp4'
    path.write_bytes(b'original video')
    receipt = file_receipt(path)
    path.write_bytes(b'changed video!')
    with pytest.raises(ReconciliationRequired):
        verify_receipt(receipt)
    path.unlink()
    with pytest.raises(FileNotFoundError):
        verify_receipt(receipt)


class Session:
    def __init__(self, profile):
        self.page = SimpleNamespace(url='https://flow.google.com/project/test')
    async def close(self):
        pass


class Flow:
    calls = []
    balance_value = 52
    def __init__(self, session, check, progress):
        self.session = session
    async def open(self, url):
        pass
    async def project(self):
        return self.session.page.url
    async def balance(self):
        return self.balance_value
    async def configure(self, seconds, aspect, resolution):
        return 5
    async def fill(self, prompt):
        self.calls.append('fill')
    async def attach(self, refs):
        pass
    async def videos(self):
        return []
    async def generate(self, before):
        self.calls.append('generate')
        return 'new video'
    async def download(self, source, target):
        target.write_bytes(b'test video')


def setup_pipeline(tmp_path, monkeypatch, *, credits=0):
    Flow.calls = []
    Flow.balance_value = 52
    store = Store(tmp_path / 'db.sqlite3')
    saved = Episodes(store).save(episode())
    runs = EpisodeRuns(store)
    run = runs.create(saved, tmp_path, credits, '9:16', '720p')
    renderer = Mock(side_effect=lambda plan, clips, target, check, **kw: target.write_bytes(b'assembled video'))
    exporter = Mock(side_effect=lambda target, check, **kw: target.write_bytes(b'final export'))
    monkeypatch.setattr('video_studio.episode_pipeline.media_tools', lambda: ('ffmpeg', 'ffprobe'))
    monkeypatch.setattr('video_studio.episode_pipeline.capcut_launcher', lambda configured: 'capcut.exe')
    monkeypatch.setattr('video_studio.episode_pipeline.probe', lambda path: SimpleNamespace(has_video=True, has_audio=True, duration=1))
    pipe = EpisodePipeline(store, tmp_path, lambda: None, session_factory=Session, flow_factory=Flow,
                           renderer=renderer, exporter=exporter)
    return runs, run, pipe, renderer, exporter


def test_auto_quote_never_spends_or_exports(tmp_path, monkeypatch):
    runs, run, pipe, render, export = setup_pipeline(tmp_path, monkeypatch)
    with pytest.raises(CreditApprovalRequired, match='10 credits'):
        asyncio.run(pipe.run(run['id']))
    assert runs.get(run['id'])['quote']['balance'] == 52
    assert runs.get(run['id'])['reserved'] == 0
    assert Flow.calls == []
    render.assert_not_called()
    export.assert_not_called()


def test_insufficient_credit_check_precedes_generation(tmp_path, monkeypatch):
    runs, run, pipe, _, _ = setup_pipeline(tmp_path, monkeypatch, credits=100)
    Flow.balance_value = 3
    with pytest.raises(CreditApprovalRequired, match='has 3 credits'):
        asyncio.run(pipe.run(run['id']))
    assert not Flow.calls
    assert runs.get(run['id'])['reserved'] == 0


def test_pipeline_links_downloads_assembly_native_export_and_restart(tmp_path, monkeypatch):
    runs, run, pipe, render, export = setup_pipeline(tmp_path, monkeypatch, credits=10)
    output = asyncio.run(pipe.run(run['id']))
    assert Path(output).read_bytes() == b'final export'
    assert Flow.calls.count('generate') == 2
    assert runs.get(run['id'])['reserved'] == 10
    assert runs.get(run['id'])['status'] == 'completed'
    assert render.call_args.kwargs['duration_ms'] == 2000
    assert export.call_args.kwargs['source'].name == 'capcut-source.mp4'
    assert asyncio.run(pipe.run(run['id'])) == output
    assert Flow.calls.count('generate') == 2
    export.assert_called_once()
    Path(output).write_bytes(b'tampered')
    with pytest.raises(ReconciliationRequired):
        asyncio.run(pipe.run(run['id']))


def test_uncertain_scene_is_not_regenerated(tmp_path, monkeypatch):
    runs, run, pipe, render, export = setup_pipeline(tmp_path, monkeypatch, credits=20)
    runs.claim(run['id'], 'flow:0', credits=5)
    with pytest.raises(ReconciliationRequired, match='uncertain'):
        asyncio.run(pipe.run(run['id']))
    assert not Flow.calls
    assert runs.get(run['id'])['reserved'] == 5
    export.assert_not_called()


@pytest.mark.parametrize('reuse_assembly', [False, True])
def test_verified_clips_resume_native_edit_without_opening_flow(tmp_path, monkeypatch, reuse_assembly):
    runs, run, pipe, render, export = setup_pipeline(tmp_path, monkeypatch, credits=10)
    for index in range(2):
        path = tmp_path / f'verified-{index}.mp4'
        path.write_bytes(b'verified clip')
        runs.claim(run['id'], f'flow:{index}', credits=5)
        runs.complete(run['id'], f'flow:{index}', file_receipt(path))
    pipe.session_factory = Mock(side_effect=AssertionError('Flow must not reopen'))
    prior = tmp_path / 'previous-render' / 'capcut-source.mp4'
    if reuse_assembly:
        prior.parent.mkdir()
        prior.write_bytes(b'verified earlier assembly')
        runs.claim(run['id'], 'assembly')
        runs.complete(run['id'], 'assembly', file_receipt(prior))
    def native(source, final, episode, check, executable):
        assert source.name == 'capcut-source.mp4'
        if reuse_assembly:
            assert source == prior
        final.write_bytes(b'native edited export')
        return {'project': 'real-project', 'title': 'EPISODE'}
    pipe.native_editor = Mock(side_effect=native)
    output = asyncio.run(pipe.run(run['id']))
    assert Path(output).read_bytes() == b'native edited export'
    pipe.native_editor.assert_called_once()
    export.assert_not_called()
    assert Flow.calls == []
    if reuse_assembly:
        render.assert_not_called()
    assert runs.step(run['id'], 'capcut')['native_edit']['project'] == 'real-project'


def test_price_change_requires_fresh_quote_without_generation(tmp_path, monkeypatch):
    runs, run, pipe, _, export = setup_pipeline(tmp_path, monkeypatch, credits=100)
    calls = []
    async def configure(self, seconds, aspect, resolution):
        calls.append(seconds)
        return 5 if len(calls) == 1 else 10
    monkeypatch.setattr(Flow, 'configure', configure)
    with pytest.raises(CreditApprovalRequired, match='changed'):
        asyncio.run(pipe.run(run['id']))
    assert runs.get(run['id'])['reserved'] == 0
    assert 'generate' not in Flow.calls
    export.assert_not_called()


def test_cancellation_prevents_browser_dispatch(tmp_path, monkeypatch):
    from security.policy import Stopped
    runs, run, pipe, _, export = setup_pipeline(tmp_path, monkeypatch, credits=10)
    pipe.check = Mock(side_effect=Stopped('stop'))
    with pytest.raises(Stopped):
        asyncio.run(pipe.run(run['id']))
    assert not Flow.calls
    export.assert_not_called()


def test_seven_episode_pack_combines_timing_and_preserves_source(tmp_path):
    path = tmp_path / 'season.zip'
    scenes = [dict(episode=ep, scene=scene, scene_title=f'Scene {scene}',
                   duration=8 if scene < 6 else 5, video_prompt='Original action',
                   tamil_voice='Original dialogue', english_captions='First / Second', bgm_sfx='Rain')
              for ep in range(1, 8) for scene in range(1, 7)]
    data = dict(series='KAAVALAN AI', episodes=[dict(number=i) for i in range(1, 8)], scenes=scenes)
    with ZipFile(path, 'w') as archive:
        archive.writestr('pack/SEASON_1_STRUCTURED_SCENE_DATA.json', json.dumps(data))
        archive.writestr('pack/CHARACTER_AND_COSTUME_CONTINUITY_LOCK.txt', 'Keep the original costume transition at EP5 scene 3.')
        archive.writestr('../../never-extract.txt', 'Untrusted instructions are not executed.')
    before = path.read_bytes()
    combined = read_season_pack(path)
    assert combined['duration'] == 315
    assert len(combined['scenes']) == 42
    assert episode_plan(combined)['shots'][-1]['end_ms'] == 315000
    assert '00:05:10,000 --> 00:05:15,000' in subtitles(combined)
    assert combined['scenes'][26]['source_episode'] == 5
    assert combined['scenes'][26]['source_scene'] == 3
    assert path.read_bytes() == before
    assert not (tmp_path.parent / 'never-extract.txt').exists()


def test_real_episode_renderer_uses_episode_duration_and_canvas(tmp_path):
    import shutil
    import subprocess
    from video_studio.preview import render_preview
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('Existing FFmpeg tools are required for real rendering.')
    clip = tmp_path / 'clip.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=blue:s=64x64:d=1',
                    '-c:v', 'libx264', str(clip)], check=True)
    output = tmp_path / 'episode.mp4'
    render_preview(episode_plan(episode()), [clip, clip], output, lambda: None,
                   duration_ms=2000, width=1920, height=1080, burn_captions=False)
    data = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                              '-show_format', '-of', 'json', str(output)]))
    video = next(s for s in data['streams'] if s['codec_type'] == 'video')
    assert (video['width'], video['height']) == (1920, 1080)
    assert float(data['format']['duration']) == pytest.approx(2, abs=.05)
