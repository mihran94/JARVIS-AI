"""The browser agent's provider request, in the main composer.

The window already knows how to review an action and how to run it. This
module adds one kind of action to that path: asking Gemini or ChatGPT a
question in the authorized browser session.

The order of events is the same for every provider request:

    the request is understood;
    the owner is shown the exact website, the exact prompt and, when a file
    was asked for, the exact file path;
    the owner approves;
    the prompt is sent once;
    the answer is shown;
    a file, if there is one, is staged and then reviewed on its own before
    it is written.

Nothing is sent before the approval, and a request that was cancelled is
not resumed.
"""
from __future__ import annotations

import asyncio
from hashlib import sha256
from pathlib import Path
from queue import Empty, Queue
import threading

from PySide6.QtCore import QObject, QThread, Signal, Slot

from automation import artifact
from automation import provider_browser as pb
from automation.browser import BrowserSession, BrowserTaskError
from automation.provider_session import ProviderBoundaryError, run_provider_workflow
from security.policy import Action, Denied, Stopped


class ProviderThread(QThread):
    """Runs one provider request away from the window's thread."""

    result = Signal(str, str, object)

    def __init__(self, profile, policy, parent):
        super().__init__(parent)
        self.profile = profile
        self.policy = policy
        self.inbox = Queue(maxsize=1)
        self.halt = threading.Event()

    def run(self):
        asyncio.run(self.serve())

    async def serve(self):
        while not self.halt.is_set():
            try:
                request = self.inbox.get_nowait()
            except Empty:
                await asyncio.sleep(0.05)
                continue
            if request is None:
                break
            plan, workflow, download, ticket = request

            def check():
                self.policy.check(ticket)
                if self.halt.is_set():
                    raise Stopped('The request was cancelled.')

            session = BrowserSession(self.profile)
            try:
                answer, staged, _ = await run_provider_workflow(
                    session, plan, workflow, check=check, download=download)
            except Stopped:
                workflow.cancel('The request was cancelled.')
                self.result.emit('cancelled', workflow.summary(), None)
                continue
            except ProviderBoundaryError as error:
                workflow.fail(str(error))
                self.result.emit('unverified', str(error), None)
                continue
            except BrowserTaskError as error:
                workflow.fail(str(error))
                self.result.emit('unverified', str(error), None)
                continue
            except Exception:
                # A browser error may carry a URL or a typed value, so the
                # reason is not repeated to the owner.
                workflow.fail('The browser could not complete the request.')
                self.result.emit('unverified', workflow.summary(), None)
                continue
            finally:
                try:
                    await session.close()
                except Exception:
                    pass
            self.result.emit('verified', answer.text, staged)


class ProviderControl(QObject):
    """Turns a spoken or typed request into one approved provider request."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.ledger = pb.ProviderLedger()
        self.worker = None
        self.workflow = None
        self.plan = None
        self.ticket = None
        self.task = None
        self.reviewing = False
        self.busy = False

    # -- the request ------------------------------------------------------

    def prepare(self, text: str) -> bool:
        """Understand a request and ask the owner to approve it.

        Returns False when the request was not a provider request at all, so
        the caller can carry on with whatever it was doing.
        """
        if self.reviewing or self.busy:
            return False
        try:
            request = pb.parse_provider_request(text)
        except pb.ProviderRequestError:
            return False

        w = self.window
        try:
            folder = Path(w.root) / 'downloads'
            folder.mkdir(parents=True, exist_ok=True)
            plan = pb.build_plan(request, folder)
        except (artifact.ArtifactError, OSError) as error:
            w.browser_output.setPlainText(str(error))
            return True

        self.plan = plan
        self.reviewing = True
        try:
            digest = plan.digest()
            ticket = w.policy.ticket()
            audit = Action('provider_request', plan.url, digest)
            try:
                token = w.policy.approve(
                    audit, lambda _: w.confirm(Action(audit.kind, plan.review_text(), digest)))
            except (Denied, Stopped) as error:
                w.browser_output.setPlainText(f'The request was not sent. {error}')
                return True

            def enqueue():
                w.policy.check(ticket)
                workflow = pb.ProviderWorkflow(plan, self.ledger)
                workflow.approve()
                if self.worker is None:
                    self.worker = ProviderThread(
                        Path(w.root) / f'browser-profile-{plan.provider}', w.policy, self)
                    self.worker.result.connect(self.finished_request)
                    self.worker.start()
                self.workflow = workflow
                self.ticket = ticket
                self.task = w.store.task('provider_request', plan.url)
                w.store.finish(self.task, 'running')
                self.busy = True
                self.worker.inbox.put_nowait(
                    (plan, workflow, plan.artifact_requested, self.ticket))
                w.browser_output.setPlainText(f'Asking {plan.label}. {plan.prompt}')
                w.refresh_prime_state()

            w.policy.execute(audit, token, enqueue)
        except (Denied, Stopped, OSError) as error:
            w.browser_output.setPlainText(f'The request was not sent. {error}')
        finally:
            self.reviewing = False
        return True

    # -- the result -------------------------------------------------------

    @Slot(str, str, object)
    def finished_request(self, status, message, staged):
        w = self.window
        try:
            w.policy.check(self.ticket)
        except Stopped:
            status, message, staged = 'cancelled', 'The request was cancelled.', None
        self.busy = False
        w.browser_output.setPlainText(message)
        if self.task is not None:
            w.store.finish(self.task, status, f'Provider request {status}.')
            self.task = None
        w.refresh_prime_state()
        if status == 'verified' and staged:
            self.propose_download(staged)

    def propose_download(self, staged):
        """Ask where the downloaded file should be saved.

        This is a separate review from the one that started the request, so
        approving the question does not approve the file's destination.
        """
        w = self.window
        try:
            source = Path(staged)
            contents = artifact.read_bytes(source)
            folder = Path(w.root) / 'downloads'
            name = self.plan.filename if self.plan and self.plan.filename else source.name
            destination = artifact.suggest_destination(folder, name)
            proposal = artifact.DownloadProposal(
                name=destination.name,
                destination=str(destination),
                kind=artifact.kind_of(destination, contents),
                size=len(contents),
                sha256=sha256(contents).hexdigest(),
                source=self.plan.url if self.plan else '')
        except (artifact.ArtifactError, OSError) as error:
            w.browser_output.setPlainText(str(error))
            return

        digest = proposal.digest()
        ticket = w.policy.ticket()
        audit = Action('provider_download', proposal.destination, digest)
        try:
            token = w.policy.approve(
                audit, lambda _: w.confirm(
                    Action(audit.kind, proposal.review_text(), digest)))
        except (Denied, Stopped) as error:
            w.browser_output.setPlainText(f'The file was not written. {error}')
            return

        def save():
            w.policy.check(ticket)
            result = artifact.finalise(source, destination, proposal.kind)
            if not result.ok:
                w.browser_output.setPlainText(f'The file was not written. {result.reason}')
                return
            w.browser_output.setPlainText(
                f'Saved and verified {result.name} · {result.size} bytes · {result.path}')

        try:
            w.policy.execute(audit, token, save)
        except (Denied, Stopped, OSError) as error:
            w.browser_output.setPlainText(f'The file was not written. {error}')

    # -- the stop ---------------------------------------------------------

    def stop(self):
        """Stop a request that is running."""
        if self.workflow is not None:
            self.workflow.cancel('The request was cancelled.')
        if self.worker is not None:
            self.worker.halt.set()

    def shutdown(self):
        """Stop the worker when the window closes.

        The worker thread has to be finished before Qt destroys it, or the
        thread is torn down while it is still running.
        """
        self.stop()
        worker = self.worker
        if worker is None:
            return
        worker.halt.set()
        worker.wait(3000)
        self.worker = None
        self.busy = False
