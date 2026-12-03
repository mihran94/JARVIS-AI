"""The browser agent's provider request, in the main composer.

The window already knows how to review an action and how to run it. This
module adds one kind of action to that path: asking Gemini or ChatGPT a
question in the authorized browser session.

The order of events is the same for every provider request:

    the request is understood;
    the owner is shown the exact website, the exact prompt and, when a file
    was asked for, the exact file path;
    the owner approves it — by voice when a voice session is running, and
    with the ordinary confirmation when there is none;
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
from automation import provider_approval
from automation import provider_browser as pb
from automation.browser import BrowserSession, BrowserTaskError
from automation.provider_session import (ProviderBoundaryError, ProviderControlError,
                                         provider_profile, run_provider_workflow)
from security.policy import Action, ApprovalScope, Denied, Stopped


class ProviderThread(QThread):
    """Runs one provider request away from the window's thread.

    One thread belongs to one provider, because each provider has its own
    authorized browser profile. A profile is never shared and never copied,
    so one provider can never borrow the other's session.
    """

    result = Signal(str, str, object, str)

    def __init__(self, profile, provider, policy, parent):
        super().__init__(parent)
        self.profile = profile
        self.provider = provider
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
            plan, workflow, download, ticket, request_id = request
            if plan.provider != self.provider:
                # The worker belongs to one provider. A request for another
                # provider never runs here.
                self.result.emit('unverified',
                                 'That request belongs to a different provider.',
                                 None, request_id)
                continue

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
                self.result.emit('cancelled', workflow.summary(), None, request_id)
                continue
            except ProviderBoundaryError as error:
                workflow.fail(str(error))
                self.result.emit('unverified', str(error), None, request_id)
                continue
            except ProviderControlError as error:
                workflow.fail(str(error))
                self.result.emit('unverified', str(error), None, request_id)
                continue
            except BrowserTaskError as error:
                workflow.fail(str(error))
                self.result.emit('unverified', str(error), None, request_id)
                continue
            except pb.ProviderDispatchUnknown as error:
                # The prompt may have reached the provider. Nobody may say it
                # did not, and it is not sent again on its own.
                workflow.fail(str(error), unknown=True)
                self.result.emit('unverified', workflow.summary(), None, request_id)
                continue
            except Exception:
                # A browser error may carry a URL or a typed value, so the
                # reason is not repeated to the owner.
                workflow.fail('The browser could not complete the request.')
                self.result.emit('unverified', workflow.summary(), None, request_id)
                continue
            finally:
                try:
                    await session.close()
                except Exception:
                    pass
            self.result.emit('verified', answer.text, staged, request_id)


class ProviderControl(QObject):
    """Turns a spoken or typed request into one approved provider request."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        root = Path(window.root)
        # The dispatch evidence is kept on disk, so a restart cannot turn
        # into a silent second sending.
        self.ledger = pb.ProviderLedger(root / 'provider-dispatches.json')
        # The registry is what makes a late callback harmless: a result that
        # belongs to a request that is no longer current is dropped.
        self.registry = provider_approval.RequestRegistry()
        self.workers = {}
        self.retired_workers = []
        self.workflow = None
        self.plan = None
        self.request_id = ''
        self.ticket = None
        self.task = None
        self.reviewing = False
        self.busy = False
        self.review = None

    # -- the request ------------------------------------------------------

    def prepare(self, text: str, spoken: bool = True) -> bool:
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
        if spoken and w.spoken_approval_source() is None:
            # Without a trusted voice turn there is no spoken approval, so
            # the ordinary confirmation is used instead.
            spoken = False

        try:
            folder = Path(w.root) / 'downloads'
            folder.mkdir(parents=True, exist_ok=True)
            plan = pb.build_plan(request, folder)
        except (artifact.ArtifactError, OSError) as error:
            w.browser_output.setPlainText(str(error))
            return True

        self.plan = plan
        self.request_id = self.registry.start()
        # The approval is always asked for, in every approval mode.
        action = Action('provider_request', plan.review_text(), plan.digest(),
                        ApprovalScope.ALWAYS)
        ticket = w.policy.ticket()

        self.reviewing = True
        try:
            if spoken:
                review = {'action': action, 'plan': plan, 'request_id': self.request_id,
                          'ticket': ticket, 'digest': plan.digest(),
                          'label': plan.review_text()}
                label = w.arm_provider_voice_review(review)
                if label:
                    self.review = review
                    w.chat_approval_label.setText(label)
                    w.chat_approval_label.setToolTip(
                        'Exact action content fingerprint: ' + action.digest)
                    w.chat_approval.show()
                    w.reveal_voice_desktop_review()
                    w.refresh_voice_hud()
                    w.browser_output.setPlainText(
                        plan.review_text() + '\nSay "approve action" with the code to send it.')
                    return True
                # The window could not arm a spoken review; fall through to the
                # ordinary confirmation rather than sending anything.
                self.review = None

            token = w.policy.approve(action, lambda _action: w.confirm(action))
            w.policy.execute(action, token, self._operation(plan, ticket))
        except (Denied, Stopped, OSError) as error:
            w.browser_output.setPlainText(f'The request was not sent. {error}')
        finally:
            self.reviewing = False
        return True

    def _operation(self, plan, ticket):
        """The work that runs once the owner has approved the request."""
        w = self.window

        def operation():
            w.policy.check(ticket)
            workflow = pb.ProviderWorkflow(plan, self.ledger, request_id=self.request_id)
            workflow.approve()
            worker = self._worker_for(plan.provider)
            self.workflow = workflow
            self.ticket = ticket
            self.task = w.store.task('provider_request', plan.url)
            w.store.finish(self.task, 'running')
            worker.inbox.put_nowait(
                (plan, workflow, plan.artifact_requested, ticket, self.request_id))
            w.browser_output.setPlainText(f'Asking {plan.label}. {plan.prompt}')
            w.refresh_prime_state()

        return operation

    def _worker_for(self, provider: str) -> ProviderThread:
        """The worker for one provider, created when there is none.

        A retired worker is never reused: a new one is made for the next
        request, so a stopped thread can never receive new work.
        """
        worker = self.workers.get(provider)
        if worker is not None and worker.halt.is_set():
            self.workers.pop(provider, None)
            if worker.isRunning():
                self.retired_workers.append(worker)
            else:
                worker.deleteLater()
            worker = None
        if worker is None:
            profile = provider_profile(self.window.root, provider)
            worker = ProviderThread(profile, provider, self.window.policy, self)
            worker.result.connect(self.finished_request)
            worker.start()
            self.workers[provider] = worker
        return worker

    # -- the spoken approval ----------------------------------------------

    def current_digest(self) -> str:
        """The fingerprint of the request that is on screen, if any."""
        return self.plan.digest() if self.plan is not None else ''

    def review_is_current(self, review) -> bool:
        """Whether the spoken review on screen still names this request."""
        request = review.get('provider_request') if isinstance(review, dict) else None
        if request is None:
            return False
        if self.plan is None or self.plan.digest() != request['digest']:
            return False
        if self.request_id != request['request_id']:
            return False
        if self.workflow is not None or self.busy:
            return False
        return True

    def approve_by_voice(self, approved: bool) -> None:
        """Carry out a spoken decision about the current provider request."""
        review = self.review
        if review is None:
            return
        self.review = None
        w = self.window
        if not approved:
            w.browser_output.setPlainText('The request was declined. Nothing was sent.')
            w.statusBar().showMessage('The provider request was declined. Nothing was sent.',
                                      15000)
            return
        action = review['action']
        try:
            # The spoken code was the explicit review. The grant is still
            # taken from the policy, so it is one-use and an emergency stop
            # can throw it away.
            token = w.policy.approve(action, lambda _action: True)
            w.policy.execute(action, token, self._operation(review['plan'], review['ticket']))
        except (Denied, Stopped, OSError) as error:
            w.browser_output.setPlainText(f'The request was not sent. {error}')

    def cancel_review(self, review, reason: str) -> None:
        """A review that was cancelled never sends anything."""
        request = review.get('provider_request') if isinstance(review, dict) else None
        if request is not None and self.review is request:
            self.review = None
            self.window.browser_output.setPlainText(reason + ' Nothing was sent.')

    # -- the result -------------------------------------------------------

    @Slot(str, str, object, str)
    def finished_request(self, status, message, staged, request_id):
        """The answer, or the reason there is not one.

        A result that belongs to a request that is no longer current is
        dropped: a late callback may not publish a success, and it may not
        replace a newer request.
        """
        w = self.window
        if not self.registry.is_current(request_id):
            # A stale callback from a retired worker. It may not publish a
            # success and it may not replace a newer request.
            return
        try:
            w.policy.check(self.ticket)
        except Stopped:
            status, message, staged = 'cancelled', 'The request was cancelled.', None
        self.busy = False
        # A finished request no longer owns the cancellation slot.
        self.workflow = None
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
        audit = Action('provider_download', proposal.destination, digest, ApprovalScope.ALWAYS)
        try:
            token = w.policy.approve(
                audit, lambda _: w.confirm(
                    Action(audit.kind, proposal.review_text(), digest)))
        except (Denied, Stopped) as error:
            w.browser_output.setPlainText(f'The file was not written. {error}')
            return

        def save():
            w.policy.check(ticket)
            # The bytes are checked against the ones that were reviewed, and
            # the file is created exclusively, so nothing is replaced.
            result = artifact.finalise_exclusive(source, destination, proposal.kind,
                                                  expected_sha256=proposal.sha256)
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
        for worker in [*self.workers.values(), *self.retired_workers]:
            worker.halt.set()
        self.review = None

    def has_running_workers(self):
        return any(worker.isRunning() for worker in [*self.workers.values(), *self.retired_workers])

    def shutdown(self):
        """Request cancellation without blocking Qt or dropping live QThreads.

        Window's close timer keeps the parent alive until all workers exit.
        A finished thread can then be removed safely on a later close tick.
        """
        self.stop()
        for provider, worker in list(self.workers.items()):
            if not worker.isRunning():
                worker.deleteLater()
                self.workers.pop(provider, None)
        for worker in list(self.retired_workers):
            if not worker.isRunning():
                worker.deleteLater()
                self.retired_workers.remove(worker)
        self.busy = False
        self.workflow = None
