"""Deterministic browser approval races, without a real browser or account."""
import asyncio
from types import SimpleNamespace

import pytest

from automation.browser import BrowserAction, BrowserSession, BrowserTaskError
from security.policy import Policy, Stopped


class FakeElement:
    def __init__(self, on_evaluate=None, on_visible=None, on_fill=None):
        self.on_evaluate = on_evaluate or (lambda: None)
        self.on_visible = on_visible or (lambda: None)
        self.on_fill = on_fill or (lambda: None)
        self.fills = []

    async def count(self):
        return 1

    async def element_handle(self, **kwargs):
        return self

    async def is_visible(self):
        self.on_visible()
        return True

    async def evaluate(self, script):
        self.on_evaluate()
        return True

    async def fill(self, value, **kwargs):
        self.fills.append(value)
        self.on_fill()

    async def input_value(self):
        return self.fills[-1]


class FakePage:
    def __init__(self):
        self.url = 'https://example.com/previous'
        self.element = FakeElement()
        self.response = SimpleNamespace(ok=True, status=200)
        self.next_url = None
        self.on_goto = lambda: None

    def is_closed(self):
        return False

    async def goto(self, target, **kwargs):
        self.url = self.next_url or target
        self.on_goto()
        return self.response

    def get_by_label(self, *args, **kwargs):
        return self.element

    def get_by_text(self, *args, **kwargs):
        return self.element


def fixture_session(tmp_path):
    session = BrowserSession(tmp_path)
    session.page = FakePage()
    session.allowed = 'https://example.com'
    async def start():
        pass
    session.start = start
    return session


def test_failed_same_origin_open_revokes_previous_document(tmp_path):
    session = fixture_session(tmp_path)
    previous = session.document()
    session.page.response = SimpleNamespace(ok=False, status=503)
    session.page.next_url = session.page.url
    with pytest.raises(BrowserTaskError):
        asyncio.run(session.perform(BrowserAction('open', 'https://example.com/new'), None, lambda: None))
    with pytest.raises(BrowserTaskError):
        session.document()
    assert session.revision != previous[1]


def test_redirect_does_not_authorize_another_origin(tmp_path):
    session = fixture_session(tmp_path)
    session.page.next_url = 'https://other.example/redirect'
    with pytest.raises(BrowserTaskError):
        asyncio.run(session.perform(BrowserAction('open', 'https://example.com/new'), None, lambda: None))
    assert not session.allowed
    session.page.url = 'https://example.com/previous'
    with pytest.raises(BrowserTaskError):
        session.document()


def test_successful_open_authorizes_only_fresh_document(tmp_path):
    session = fixture_session(tmp_path)
    previous = session.document()
    status, _, current = asyncio.run(session.perform(
        BrowserAction('open', 'https://example.com/previous'), None, lambda: None))
    assert status == 'verified'
    assert current != previous
    assert current == session.document()


def test_stop_during_navigation_does_not_grant_authority(tmp_path):
    session = fixture_session(tmp_path)
    policy = Policy()
    ticket = policy.ticket()
    session.page.on_goto = policy.stop
    with pytest.raises(Stopped):
        asyncio.run(session.perform(BrowserAction('open', 'https://example.com/new'), None,
                                    lambda: policy.check(ticket)))
    assert not session.allowed


def test_navigation_during_field_validation_never_fills(tmp_path):
    session = fixture_session(tmp_path)
    document = session.document()
    session.page.element.on_evaluate = lambda: setattr(session, 'revision', session.revision + 1)
    with pytest.raises(BrowserTaskError):
        asyncio.run(session.perform(BrowserAction('fill', 'Draft', 'Private draft'), document, lambda: None))
    assert session.page.element.fills == []


def test_stop_during_text_verification_is_not_verified(tmp_path):
    session = fixture_session(tmp_path)
    policy = Policy()
    ticket = policy.ticket()
    session.page.element.on_visible = policy.stop
    with pytest.raises(Stopped):
        asyncio.run(session.perform(BrowserAction('verify', 'Saved'), session.document(),
                                    lambda: policy.check(ticket)))


def test_stop_during_fill_cannot_report_success(tmp_path):
    session = fixture_session(tmp_path)
    policy = Policy()
    ticket = policy.ticket()
    session.page.element.on_fill = policy.stop
    with pytest.raises(Stopped):
        asyncio.run(session.perform(BrowserAction('fill', 'Draft', 'hello'), session.document(),
                                    lambda: policy.check(ticket)))
    assert session.page.element.fills == ['hello']  # A dispatched operation cannot be undone.
