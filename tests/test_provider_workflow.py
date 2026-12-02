"""The provider workflow, driven end to end without a browser and without Qt.

A fake driver stands in for the page. It records what was done, in order,
so the sequence can be checked: the page is opened, the conversation is
snapshotted, the prompt is written before anything is sent, the prompt is
sent once, the answer is recorded, and a file is only staged when a file
was asked for.

The fake also reproduces the awkward cases: an answer that was already on
the page, an answer that is still arriving, a sending whose outcome is
unknown, and a page that changes under the request.
"""
import asyncio

import pytest

from automation import provider_browser as pb
from automation import provider_session
from automation.provider_session import ProviderSnapshot


class FakeDriver:
    """A driver that records what it was told to do."""

    def __init__(self, answers=None, staged='staged.pdf', streaming=False,
                 existing='an earlier answer'):
        self.calls = []
        self.answers = list(answers or ['The answer is 391.'])
        self.staged = staged
        self.streaming = streaming
        self.existing = existing
        self.snapshot_state = ProviderSnapshot(count=1, last_text=existing, last_id='old-1')
        self.submit_error = None

    async def open(self, url, check=lambda: None):
        check()
        self.calls.append(('open', url))

    async def snapshot(self):
        self.calls.append(('snapshot',))
        return self.snapshot_state

    async def fill_prompt(self, prompt, check=lambda: None):
        check()
        self.calls.append(('fill', prompt))

    async def submit(self, check=lambda: None):
        check()
        self.calls.append(('submit',))
        if self.submit_error is not None:
            raise self.submit_error

    async def read_new_answer(self, snapshot):
        self.calls.append(('read',))
        return self.answers[0] if self.answers else ''

    async def read_answer_and_state(self, snapshot):
        """The answer and the "still writing" state, from the same instant.

        This is the contract the real driver offers, and the workflow only
        accepts an answer that was read after the provider had stopped.
        """
        self.calls.append(('read',))
        return (self.answers[0] if self.answers else ''), self.streaming

    async def generation_complete(self):
        self.calls.append(('complete',))
        return not self.streaming

    async def download_artifact(self, name, check=lambda: None):
        check()
        self.calls.append(('download', name))
        return self.staged

    def names(self):
        return [call[0] for call in self.calls]


def plan(provider='gemini', **kwargs):
    values = dict(provider=provider, url=pb.PROVIDERS[provider].url,
                  prompt='what is 17 times 23', language='en')
    values.update(kwargs)
    return pb.ProviderPlan(**values)


def run(coro):
    return asyncio.run(coro)


def test_the_plan_is_opened_and_the_prompt_is_written_before_it_is_sent():
    driver = FakeDriver()
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    answer, staged, _ = run(provider_session.run_provider_workflow(
        None, workflow.plan, workflow, driver=driver, timeout=5, settle=0.1, poll=0.01))
    order = []
    for name in driver.names():
        if name not in order:
            order.append(name)
    assert order[:5] == ['open', 'snapshot', 'fill', 'submit', 'read']
    assert driver.calls[0][1] == 'https://gemini.google.com/app'
    assert driver.calls[2][1] == 'what is 17 times 23'
    assert answer.text == 'The answer is 391.'
    assert staged is None
    assert workflow.state == pb.COMPLETED


def test_the_prompt_is_sent_exactly_once():
    driver = FakeDriver()
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                               timeout=5, settle=0.1, poll=0.01))
    assert driver.names().count('submit') == 1
    assert workflow.dispatched is True


def test_nothing_is_sent_when_the_owner_has_not_approved():
    driver = FakeDriver()
    workflow = pb.ProviderWorkflow(plan())
    with pytest.raises(pb.ProviderWorkflowError):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   timeout=5, settle=0.1, poll=0.01))
    assert 'submit' not in driver.names()


def test_a_file_is_staged_only_when_a_file_was_asked_for():
    driver = FakeDriver(staged='/tmp/staged.pdf')
    wanted = plan(artifact_requested=True, artifact_kind='pdf', filename='answer.pdf',
                  destination='/tmp/answer.pdf')
    workflow = pb.ProviderWorkflow(wanted)
    workflow.approve()
    _, staged, _ = run(provider_session.run_provider_workflow(
        None, wanted, workflow, driver=driver, download=True,
        timeout=5, settle=0.1, poll=0.01))
    assert staged == '/tmp/staged.pdf'
    assert ('download', 'answer.pdf') in driver.calls


def test_a_stopped_request_stops_the_workflow():
    driver = FakeDriver()

    def check():
        raise RuntimeError('the owner stopped it')

    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    with pytest.raises(RuntimeError):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   check=check, timeout=5, settle=0.1, poll=0.01))
    assert 'submit' not in driver.names()


def test_an_answer_that_never_comes_is_a_timeout():
    driver = FakeDriver(answers=[''])
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    with pytest.raises(Exception):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   timeout=0.2, settle=0.1, poll=0.05))
    assert workflow.state == pb.TIMED_OUT
    assert workflow.response == ''


# -- the fresh answer --------------------------------------------------------

def test_an_answer_that_was_already_on_the_page_is_not_the_result():
    """The conversation is snapshotted before the prompt is sent."""
    driver = FakeDriver(existing='the answer to an earlier question')
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                               timeout=5, settle=0.1, poll=0.01))
    assert 'snapshot' in driver.names()
    assert driver.snapshot_state.last_text == 'the answer to an earlier question'
    assert workflow.response == 'The answer is 391.'
    assert 'earlier question' not in workflow.response


def test_an_answer_that_is_still_arriving_is_not_accepted():
    """A pause in the stream is not proof that the answer is finished."""
    driver = FakeDriver(streaming=True)
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    with pytest.raises(Exception):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   timeout=0.3, settle=0.1, poll=0.05))
    assert workflow.state == pb.TIMED_OUT
    assert workflow.response == ''


# -- the two providers --------------------------------------------------------

def test_gemini_and_chatgpt_are_different_requests():
    gemini = FakeDriver()
    chatgpt = FakeDriver()
    first = pb.ProviderWorkflow(plan('gemini'))
    second = pb.ProviderWorkflow(plan('chatgpt', prompt='and in French'))
    first.approve()
    second.approve()
    run(provider_session.run_provider_workflow(None, first.plan, first, driver=gemini,
                                               timeout=5, settle=0.1, poll=0.01))
    run(provider_session.run_provider_workflow(None, second.plan, second, driver=chatgpt,
                                               timeout=5, settle=0.1, poll=0.01))
    assert gemini.calls[0][1] == 'https://gemini.google.com/app'
    assert chatgpt.calls[0][1] == 'https://chatgpt.com/'
    assert first.request_id != second.request_id


def test_a_provider_profile_is_its_own():
    gemini = provider_session.provider_profile('/tmp/root', 'gemini')
    chatgpt = provider_session.provider_profile('/tmp/root', 'chatgpt')
    assert gemini != chatgpt
    assert gemini.name == 'browser-profile-gemini'
    assert chatgpt.name == 'browser-profile-chatgpt'


# -- the ambiguous outcome ----------------------------------------------------

def test_a_sending_whose_outcome_is_unknown_is_not_retried():
    driver = FakeDriver()
    driver.submit_error = pb.ProviderDispatchUnknown('the click may have gone through')
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    with pytest.raises(pb.ProviderDispatchUnknown):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   timeout=5, settle=0.1, poll=0.01))
    assert workflow.state == pb.UNKNOWN
    assert workflow.dispatched is False
    # The claim is kept: the provider may already have the prompt.
    assert workflow.ledger.claimed(workflow.digest) is True
    assert workflow.ledger.outcome(workflow.digest) == 'unknown'


def test_a_failure_before_the_send_gives_the_plan_back():
    driver = FakeDriver()
    driver.submit_error = RuntimeError('the button was not there')
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    with pytest.raises(RuntimeError):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   timeout=5, settle=0.1, poll=0.01))
    assert workflow.state == pb.FAILED
    assert workflow.ledger.claimed(workflow.digest) is False


# -- stop, then a new approved task ------------------------------------------

def test_a_stopped_request_does_not_block_the_next_one():
    ledger = pb.ProviderLedger()
    first = pb.ProviderWorkflow(plan(), ledger)
    first.approve()
    first.cancel('the owner stopped it')
    assert first.state == pb.CANCELLED

    second = pb.ProviderWorkflow(plan(prompt='a different question'), ledger)
    second.approve()
    sent = []
    second.submit(lambda p: sent.append(p))
    assert len(sent) == 1
    assert second.state == pb.SUBMITTED


def test_a_finished_request_does_not_answer_a_later_cancellation():
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    workflow.submit(lambda p: None)
    workflow.accept_answer('an answer')
    assert workflow.state == pb.COMPLETED
    # Cancelling a finished request must not change what was reported.
    workflow.cancel()
    assert workflow.state == pb.COMPLETED
    assert workflow.response == 'an answer'
