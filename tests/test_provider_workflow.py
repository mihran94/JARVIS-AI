"""The provider workflow, driven end to end without a browser and without Qt.

A fake driver stands in for the page. It records what was done, in order,
so the sequence can be checked: the page is opened, the prompt is written
before anything is sent, the prompt is sent once, the answer is recorded,
and a file is only staged when a file was asked for.
"""
import asyncio

import pytest

from automation import provider_browser as pb
from automation import provider_session


class FakeDriver:
    """A driver that records what it was told to do."""

    def __init__(self, answers=None, staged='staged.pdf'):
        self.calls = []
        self.answers = list(answers or ['The answer is 391.'])
        self.staged = staged

    async def open(self, url, check=lambda: None):
        check()
        self.calls.append(('open', url))

    async def fill_prompt(self, prompt, check=lambda: None):
        check()
        self.calls.append(('fill', prompt))

    async def submit(self, check=lambda: None):
        check()
        self.calls.append(('submit',))

    async def read_answer(self):
        self.calls.append(('read',))
        return self.answers[0] if self.answers else ''

    async def download_artifact(self, name, check=lambda: None):
        check()
        self.calls.append(('download', name))
        return self.staged


def plan(**kwargs):
    values = dict(provider='gemini', url=pb.PROVIDERS['gemini'].url,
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
    for call in driver.calls:
        if call[0] not in order:
            order.append(call[0])
    assert order == ['open', 'fill', 'submit', 'read']
    assert driver.calls[0][1] == 'https://gemini.google.com/app'
    assert driver.calls[1][1] == 'what is 17 times 23'
    assert answer.text == 'The answer is 391.'
    assert staged is None
    assert workflow.state == pb.COMPLETED


def test_the_prompt_is_sent_exactly_once():
    driver = FakeDriver()
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                               timeout=5, settle=0.1, poll=0.01))
    assert [call[0] for call in driver.calls].count('submit') == 1
    assert workflow.dispatched is True


def test_nothing_is_sent_when_the_owner_has_not_approved():
    driver = FakeDriver()
    workflow = pb.ProviderWorkflow(plan())
    with pytest.raises(pb.ProviderWorkflowError):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   timeout=5, settle=0.1, poll=0.01))
    assert 'submit' not in [call[0] for call in driver.calls]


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
    assert 'submit' not in [call[0] for call in driver.calls]


def test_an_answer_that_never_comes_is_a_timeout():
    driver = FakeDriver(answers=[''])
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    with pytest.raises(Exception):
        run(provider_session.run_provider_workflow(None, workflow.plan, workflow, driver=driver,
                                                   timeout=0.2, settle=0.1, poll=0.05))
    assert workflow.state == pb.TIMED_OUT
    assert workflow.response == ''
