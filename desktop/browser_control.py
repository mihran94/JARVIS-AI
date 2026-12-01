"""The main composer's browser actions. Page contents remain transient and local."""
import asyncio
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from queue import Empty, Queue
import threading

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import QFileDialog, QInputDialog

from automation import artifact
from automation.browser import (BrowserAction, BrowserSession, BrowserTaskError,
                                 origin, parse_browser, read_asset)
from desktop.attachments import is_sensitive
from security.policy import Action, Denied, Stopped


class BrowserThread(QThread):
    result = Signal(str, str, object, object)

    def __init__(self, profile, policy, parent):
        super().__init__(parent)
        self.session = BrowserSession(profile)
        self.policy = policy
        self.inbox = Queue(maxsize=1)
        self.halt = threading.Event()

    def run(self):
        asyncio.run(self.serve())

    async def serve(self):
        try:
            while not self.halt.is_set():
                try:
                    action, ticket, document = self.inbox.get_nowait()
                except Empty:
                    await asyncio.sleep(0.05)
                    continue

                def check():
                    self.policy.check(ticket)
                    if self.halt.is_set():
                        raise Stopped('Browser action cancelled.')

                task = asyncio.create_task(self.session.perform(action, document, check))
                try:
                    while not task.done():
                        await asyncio.wait([task], timeout=0.05)
                        check()
                    status, message, new_document = task.result()
                    check()
                    self.result.emit(status, message, new_document, self.session.staged_artifact)
                except Stopped:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    self.result.emit('cancelled', 'Browser stopped. Check any previously dispatched action on the site.', None, None)
                except BrowserTaskError as error:
                    self.result.emit('unverified', str(error), None, None)
                except Exception:
                    # Playwright error strings may include URL tokens and field values.
                    self.result.emit('unverified', 'The browser could not verify the result. Check the browser before repeating the action.', None, None)
        finally:
            try:
                await self.session.close()
            except Exception:
                pass


class BrowserControl(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.worker = self.task = self.document = None
        self.ticket = None
        self.reviewing = False

    def stop(self):
        self.document = None
        if self.worker:
            self.worker.halt.set()

    def command(self, request):
        w = self.window
        if self.reviewing:
            return
        self.reviewing = True
        try:
            action = parse_browser(request)
            if action.verb == 'close':
                self.stop()
                w.browser_output.setPlainText('Closing browser session.')
                return
            if self.task or (self.worker and self.worker.halt.is_set()):
                raise BrowserTaskError('Wait for the current browser action to finish.')
            ticket = w.policy.ticket()
            document = self.document
            if action.verb == 'open':
                destination = origin(action.target)
                preview = 'Open this address in the dedicated browser profile?\n' + action.target
            elif action.verb == 'download':
                destination = self.document[0] if self.document else 'the current authorized site'
                preview = (f'Download "{action.target}" from {destination}?\n'
                           'The file is staged for a separate save review. '
                           'Nothing is written until that destination is approved.')
            else:
                if not self.worker or (not self.document and action.verb != 'inspect'):
                    raise BrowserTaskError('Open the site and inspect the page first.')
                destination = self.document[0] if self.document else 'the current authorized site'
                preview = f'{action.verb.title()} on {destination}\n{action.target}'
            if action.verb == 'fill':
                value, ok = QInputDialog.getMultiLineText(w, 'Browser draft', 'Text for ' + action.target)
                if not ok:
                    return
                if len(value) > 16000:
                    raise BrowserTaskError('Use at most 16,000 characters in one draft.')
                action = replace(action, value=value)
                preview += '\n\n' + value
            if action.verb == 'upload':
                chosen, _ = QFileDialog.getOpenFileName(w, 'Choose the asset to send')
                if not chosen:
                    return
                path = Path(chosen)
                if is_sensitive(path):
                    raise BrowserTaskError('Choose a non-sensitive asset.')
                asset_hash = sha256(read_asset(path)).hexdigest()
                action = replace(action, value=str(path), asset_hash=asset_hash)
                preview += '\nSend file to this site: ' + str(path)
            digest = action.digest(document)
            audit = Action('browser_' + action.verb, destination, digest)
            token = w.policy.approve(audit, lambda _: w.confirm(Action(audit.kind, preview, digest)))
            def enqueue():
                w.policy.check(ticket)
                if self.worker is None:
                    self.worker = BrowserThread(w.root / 'browser-profile', w.policy, self)
                    self.worker.result.connect(self.finished_action)
                    self.worker.finished.connect(self.closed)
                    self.worker.start()
                self.ticket = ticket
                self.task = w.store.task(audit.kind, destination)
                w.store.finish(self.task, 'running')
                self.worker.inbox.put_nowait((action, ticket, document))
                w.browser_output.setPlainText(f'{action.verb.title()} in progress on {destination}…')
                w.refresh_prime_state()
            w.policy.execute(audit, token, enqueue)
        except (BrowserTaskError, Denied, Stopped, OSError) as error:
            w.browser_output.setPlainText(str(error))
        finally:
            self.reviewing = False

    @Slot(str, str, object, object)
    def finished_action(self, status, message, document, staged=None):
        if self.task is None:
            return
        try:
            self.window.policy.check(self.ticket)
            if self.worker.halt.is_set():
                raise Stopped()
        except Stopped:
            status, message, document = 'cancelled', 'Browser action stopped. Review the site before retrying.', None
        self.document = document
        self.window.browser_output.setPlainText(message)
        # Do not persist page contents, URLs with queries, user-entered values or filenames.
        self.window.store.finish(self.task, status, 'Browser action ' + status + '.')
        self.task = None
        self.window.refresh_prime_state()
        if status == 'downloaded' and staged:
            self.propose_download(staged)

    def propose_download(self, staged):
        """Ask the owner where the downloaded file should be saved.

        This is a separate review from the one that started the download,
        and it names the exact path, type and size. Approving the prompt
        does not approve this destination.
        """
        w = self.window
        try:
            folder = Path(w.root) / 'downloads'
            destination = artifact.suggest_destination(folder, staged.get('name') or 'download')
            proposal = artifact.DownloadProposal(
                name=staged.get('name') or destination.name,
                destination=str(destination),
                kind=staged.get('kind') or 'unknown',
                size=int(staged.get('size') or 0),
                sha256=staged.get('sha256') or '',
                source=self.document[0] if self.document else '')
        except artifact.ArtifactError as error:
            w.browser_output.setPlainText(str(error))
            return
        digest = proposal.digest()
        audit = Action('browser_download', proposal.destination, digest)
        try:
            token = w.policy.approve(audit, lambda _: w.confirm(
                Action(audit.kind, proposal.review_text(), digest)))
        except (Denied, Stopped) as error:
            w.browser_output.setPlainText(
                f'Download cancelled. The file was not written. {error}')
            return

        def enqueue():
            action = BrowserAction('save', target=proposal.kind,
                                   value=proposal.destination,
                                   asset_hash=proposal.sha256)
            ticket = w.policy.ticket()
            self.worker.inbox.put_nowait((action, ticket, self.document))
            self.ticket = ticket
            self.task = w.store.task('browser_download', proposal.destination)
            w.store.finish(self.task, 'running')
            w.browser_output.setPlainText(f'Saving to {proposal.destination}…')
            w.refresh_prime_state()

        try:
            w.policy.execute(audit, token, enqueue)
        except (Denied, Stopped) as error:
            w.browser_output.setPlainText(
                f'The file was not written. {error}')

    @Slot()
    def closed(self):
        if self.task:
            self.finished_action('cancelled', 'Browser session closed.', None)
        self.worker.deleteLater()
        self.worker = self.document = None
        if self.window.close_when_done:
            self.window.close()
