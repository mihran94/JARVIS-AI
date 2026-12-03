"""A cancellable thread shared by episode connection setup and production."""
import asyncio
import time

from PySide6.QtCore import QThread, Signal

from automation.browser import BrowserSession
from security.policy import Stopped
from video_studio.episode_pipeline import CreditApprovalRequired, EpisodePipeline
from video_studio.episode_runs import EpisodeRuns, ReconciliationRequired


class EpisodeWorker(QThread):
    progress = Signal(str)
    result = Signal(str, str)

    def __init__(self, window, *, run_id='', connect='', parent=None):
        super().__init__(parent or window)
        self.store, self.root, self.policy = window.store, window.root, window.policy
        self.ticket = self.policy.ticket()
        self.run_id, self.connection_provider = run_id, connect
        self.native_key = ''
        if not connect:
            from desktop.episode_native import EpisodeNativeVisual
            self.native_visual = EpisodeNativeVisual(self)
            self.native_key = window.get_key('Gemini')
            self.native_model = window.selected_model('Gemini')

    def native_edit(self, source, final, episode, check, executable):
        from desktop.episode_native import native_episode_edit
        existing = EpisodeRuns(self.store).get(self.run_id).get('native_project')
        return native_episode_edit(source, final, episode, check, executable,
            None, self.native_key, self.native_model, self.progress.emit,
            lambda kind: self.store.get('input:' + kind, True), visual_editor=self.native_visual.perform,
            existing_project=existing)

    def check(self):
        self.policy.check(self.ticket)
        if self.isInterruptionRequested():
            raise Stopped('Episode work cancelled. External actions are not automatically repeated.')
        if not self.connection_provider:
            for setting in ('plugin:Google Flow', 'plugin:CapCut', 'automation:self_control', 'input:mouse', 'input:keyboard'):
                if not self.store.get(setting, True):
                    raise Stopped('Episode automation permission was disabled: ' + setting)

    async def connection(self):
        provider = self.connection_provider
        if provider not in ('chatgpt', 'flow'):
            raise ValueError('Choose ChatGPT or Google Flow.')
        profile = 'browser-profile-chatgpt' if provider == 'chatgpt' else 'browser-profile-episode-flow'
        url = 'https://chatgpt.com/' if provider == 'chatgpt' else 'https://flow.google.com/'
        session = BrowserSession(self.root / profile)
        try:
            await session.start()
            await session.page.goto(url, wait_until='domcontentloaded', timeout=30000)
            self.progress.emit('Sign in yourself in the new browser window. JARVIS will detect the ready page; it will not enter credentials.')
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                self.check()
                page = session.page
                if provider == 'flow':
                    ready = (page.url.startswith('https://flow.google.com/')
                             and await page.get_by_role('button', name='New project', exact=True).count() == 1)
                else:
                    ready = (page.url.startswith('https://chatgpt.com/')
                             and await page.locator('#prompt-textarea').count() == 1
                             and not await page.get_by_role('button', name='Log in', exact=True).count())
                if ready:
                    return provider + ' browser connection is ready.'
                await asyncio.sleep(.5)
            raise ValueError('Sign-in was not completed in five minutes. Use Connect again when ready.')
        finally:
            await session.close()

    def run(self):
        runs = EpisodeRuns(self.store)
        try:
            self.check()
            if self.connection_provider:
                message = asyncio.run(self.connection())
            else:
                runs.status(self.run_id, 'running')
                pipeline = EpisodePipeline(self.store, self.root, self.check, self.progress.emit,
                                           native_editor=self.native_edit)
                message = asyncio.run(pipeline.run(self.run_id))
            self.result.emit('completed', message)
        except CreditApprovalRequired as error:
            runs.status(self.run_id, 'awaiting_credit_approval', str(error))
            self.result.emit('awaiting_credit_approval', str(error))
        except Exception as error:
            status = 'cancelled' if isinstance(error, Stopped) else 'blocked'
            if self.run_id:
                # Preserve every claimed step, even after cancellation/timeout.
                runs.status(self.run_id, status, str(error))
            self.result.emit(status, str(error))
        finally:
            self.native_key = ''
