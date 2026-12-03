"""One reviewed episode mission, with durable checkpoints and bounded spending."""
import asyncio
import hashlib
from pathlib import Path
import time
from zipfile import ZipFile

from automation.browser import BrowserSession
from automation.flow_episode import FlowEpisode
from automation.provider_session import ProviderSession
from automation.capcut_export import capcut_launcher, save_open_capcut_export
from video_studio.episode_runs import EpisodeRuns, ReconciliationRequired, file_receipt, verify_receipt
from video_studio.episodes import Episodes, chatgpt_prompt, import_script, subtitles, validate
from video_studio.preview import media_tools, render_preview
from video_studio.verification import probe


class CreditApprovalRequired(ValueError):
    pass


def episode_plan(episode):
    start, shots = 0, []
    for scene in validate(episode)['scenes']:
        end = start + round(scene['seconds'] * 1000)
        shots.append(dict(start_ms=start, end_ms=end, english_subtitle=scene['subtitle']))
        start = end
    return dict(title=episode['title'], shots=shots)


def extract_references(episode, directory):
    source = episode.get('source_pack')
    if not source or not episode.get('reference_members'):
        return []
    source_path = Path(source['path'])
    if hashlib.sha256(source_path.read_bytes()).hexdigest() != source['sha256']:
        raise ReconciliationRequired('The reviewed source pack changed.')
    folder = Path(directory) / 'references'
    folder.mkdir(exist_ok=True)
    result = []
    with ZipFile(source_path) as archive:
        for member in episode['reference_members']:
            name = Path(member).name
            if name not in ('Original_Hero_Face_Reference.jpg', 'KAAVALAN_AI_Final_Equal_Hero_Assistant_Design.png'):
                raise ValueError('This reference was not in the reviewed character kit.')
            info = archive.getinfo(member)
            if info.file_size > 10_000_000:
                raise ValueError('Reference image is too large.')
            contents = archive.read(member)
            target = folder / name
            if target.exists() and target.read_bytes() != contents:
                raise ReconciliationRequired('A staged reference image changed.')
            if not target.exists():
                with target.open('xb') as stream:
                    stream.write(contents)
            result.append(target)
    return result


class EpisodePipeline:
    def __init__(self, store, root, check, progress=lambda text: None, *,
                 session_factory=BrowserSession, flow_factory=FlowEpisode,
                 renderer=render_preview, exporter=save_open_capcut_export,
                 receipt=file_receipt, verify=verify_receipt, native_editor=None):
        self.store, self.root, self.check, self.progress = store, Path(root), check, progress
        self.runs, self.episodes = EpisodeRuns(store), Episodes(store)
        self.session_factory, self.flow_factory = session_factory, flow_factory
        self.renderer, self.exporter, self.receipt, self.verify = renderer, exporter, receipt, verify
        self.native_editor = native_editor

    async def script(self, run, episode):
        if episode['scenes']:
            return episode
        saved = self.runs.step(run['id'], 'chatgpt')
        if saved:
            return saved['episode']
        session = self.session_factory(self.root / 'browser-profile-chatgpt')
        try:
            driver = ProviderSession(session, 'chatgpt')
            self.progress('ChatGPT: creating the episode script…')
            await driver.open(episode.get('chatgpt_url') or 'https://chatgpt.com/', self.check)
            snapshot = await driver.snapshot()
            await driver.fill_prompt(chatgpt_prompt(episode), self.check)
            self.runs.claim(run['id'], 'chatgpt')
            await driver.submit(self.check)
            deadline, confirmed, stable = time.monotonic() + 300, '', 0
            while time.monotonic() < deadline:
                self.check()
                text, writing = await driver.read_answer_and_state(snapshot)
                if len(text) > 1_000_000:
                    raise ValueError('ChatGPT response was too large.')
                if text and not writing:
                    if text == confirmed and time.monotonic() - stable >= 2:
                        episode = import_script(episode, text)
                        episode['chatgpt_url'] = session.page.url
                        episode = self.episodes.save(episode)
                        self.runs.complete(run['id'], 'chatgpt', {'episode': episode})
                        return episode
                    if text != confirmed:
                        confirmed, stable = text, time.monotonic()
                else:
                    stable = time.monotonic()
                await asyncio.sleep(.5)
            raise ReconciliationRequired('ChatGPT did not confirm a complete answer. The prompt will not be sent twice.')
        finally:
            await session.close()

    async def run(self, ident):
        run = self.runs.get(ident)
        self.check()
        if run['status'] == 'completed':
            return self.verify(self.runs.step(ident, 'capcut'), self.check)
        folder = Path(run['folder'])
        folder.mkdir(exist_ok=True)
        if folder.is_symlink() or folder.resolve() != folder:
            raise ReconciliationRequired('The reviewed episode output folder changed.')
        episode = await self.script(run, run['episode'])
        # Reuse verified generated clips without opening Flow or spending again.
        saved_clips = [self.runs.step(ident, f'flow:{i}') for i in range(len(episode['scenes']))]
        if saved_clips and all(saved_clips):
            clips = [self.verify(saved, self.check) for saved in saved_clips]
            executable = capcut_launcher(self.store.get('editor_path:CapCut', ''))
            return await self.deliver(run, episode, clips, executable)
        flow_session = self.session_factory(self.root / 'browser-profile-episode-flow')
        clips = []
        try:
            flow = self.flow_factory(flow_session, self.check, self.progress)
            await flow.open(episode.get('flow_url') or 'https://flow.google.com/')
            await flow.project()
            balance = await flow.balance()
            costs, by_length = [], {}
            for scene in episode['scenes']:
                self.check()
                seconds = scene['seconds']
                if seconds not in by_length:
                    by_length[seconds] = await flow.configure(seconds, run['aspect'], run['resolution'])
                costs.append(by_length[seconds])
            remaining = sum(cost for i, cost in enumerate(costs) if not self.runs.step(ident, f'flow:{i}'))
            self.runs.change(ident, lambda value: value.update(quote=dict(balance=balance, costs=costs,
                              remaining=remaining, project_url=flow_session.page.url)))
            if remaining > balance:
                raise CreditApprovalRequired(f'Flow has {balance} credits; the remaining scenes need {remaining}. No new clips were generated.')
            if self.runs.get(ident)['reserved'] + remaining > run['credits']:
                raise CreditApprovalRequired(f'Flow quote: {remaining} credits for the remaining scenes; {balance} available. Review and approve this quote to continue.')
            # Dependencies are checked before spending any Flow credits.
            media_tools()
            executable = capcut_launcher(self.store.get('editor_path:CapCut', ''))
            references = extract_references(episode, folder)
            for index, (scene, estimated) in enumerate(zip(episode['scenes'], costs)):
                self.check()
                key = f'flow:{index}'
                saved = self.runs.step(ident, key)
                if saved:
                    clips.append(self.verify(saved, self.check))
                    continue
                self.progress(f'Flow: scene {index + 1}/{len(costs)}…')
                cost = await flow.configure(scene['seconds'], run['aspect'], run['resolution'])
                if cost != estimated or await flow.balance() < cost:
                    raise CreditApprovalRequired('Flow cost or available credits changed. Review a new quote before continuing.')
                prompt = (episode['continuity'] + '\n\n' + scene['flow_prompt']
                          + '\nScene context: episode ' + str(scene.get('source_episode', episode['number']))
                          + ', scene ' + str(scene.get('source_scene', index + 1))
                          + '\nTamil narration/dialogue: ' + scene['narration']
                          + '\nSound direction: ' + scene.get('sound', 'Cinematic ambience.'))
                await flow.fill(prompt)
                await flow.attach(references)
                # Reference uploads may take time. Read cost/settings again at dispatch.
                if await flow.configure(scene['seconds'], run['aspect'], run['resolution']) != cost:
                    raise CreditApprovalRequired('Flow cost changed while preparing references. No new generation was sent.')
                before = await flow.videos()
                self.runs.claim(ident, key, credits=cost, detail='One video, ' + run['aspect'] + ', ' + run['resolution'])
                source = await flow.generate(before)
                target = folder / f'scene-{index + 1:03}.mp4'
                await flow.download(source, target)
                info = await asyncio.to_thread(probe, target)
                self.check()
                if not info.has_video or info.duration + .5 < scene['seconds']:
                    raise ValueError('The downloaded Flow clip was not a playable video of the requested length.')
                if scene['narration'].strip() and not info.has_audio:
                    raise ValueError('Flow returned a silent clip although the scene needs narration. Review the asset; it will not be regenerated automatically.')
                receipt = await asyncio.to_thread(self.receipt, target, self.check)
                self.runs.complete(ident, key, receipt)
                clips.append(str(target))
        finally:
            await flow_session.close()
        return await self.deliver(run, episode, clips, executable)

    async def deliver(self, run, episode, clips, executable):
        ident, folder = run['id'], Path(run['folder'])
        self.check()
        media_tools()  # Check local prerequisites before claiming any delivery work.
        plan = episode_plan(episode)
        assembled = folder / 'capcut-source.mp4'
        saved = self.runs.step(ident, 'assembly')
        if saved:
            assembled = Path(self.verify(saved, self.check))
        else:
            self.runs.claim(ident, 'assembly')
            self.progress('Assembling the scene cuts, clip audio and English captions…')
            (folder / 'english.srt').write_text(subtitles(episode), encoding='utf-8')
            width, height = (1080, 1920) if run['aspect'] == '9:16' else (1920, 1080)
            await asyncio.to_thread(self.renderer, plan, clips, assembled, self.check,
                                    duration_ms=episode['duration'] * 1000, width=width, height=height,
                                    editing_export=True)
            self.runs.complete(ident, 'assembly', self.receipt(assembled, self.check))
        final = folder / 'final.mp4'
        saved = self.runs.step(ident, 'capcut')
        if saved:
            self.verify(saved, self.check)
        else:
            self.runs.claim(ident, 'capcut')
            self.progress('CapCut: creating its project, editing its native title layer and exporting MP4…')
            native = None
            if self.native_editor:
                native = await asyncio.to_thread(self.native_editor, assembled, final, episode, self.check, executable)
            else:
                await asyncio.to_thread(self.exporter, final, self.check, source=assembled, executable=executable)
            self.check()
            receipt = self.receipt(final, self.check)
            if native:
                receipt['native_edit'] = native
            self.runs.complete(ident, 'capcut', receipt)
        # A newer owner edit must never be overwritten by a background result.
        current = next(e for e in self.episodes.all() if e['id'] == episode['id'])
        if current['revision'] != episode['revision']:
            raise ReconciliationRequired('The episode changed during production. Output is saved; review it before updating the episode.')
        episode.update(clips=clips, export_path=str(final), stage='Delivered', flow_url=self.runs.get(ident).get('quote', {}).get('project_url', episode['flow_url']))
        self.episodes.save(episode)
        self.runs.status(ident, 'completed', 'CapCut MP4 exported and verified. Narration language/visual quality still need owner review.')
        return str(final)
