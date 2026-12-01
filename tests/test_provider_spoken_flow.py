"""The spoken provider request, from the owner's voice to the dispatch.

WHAT IS COVERED
    * a spoken Tamil, Tanglish or English request becomes a provider review
      that names the exact website, the exact prompt and the exact file;
    * the provider is the one that was named, and a request that names
      none is not a provider request at all;
    * nothing is dispatched before the spoken approval;
    * the six-digit code of the review approves the request once, and the
      same code cannot approve it a second time;
    * a wrong code, a bare "yes" and an expired review approve nothing;
    * a revoked microphone permission and an Emergency Stop approve nothing.

WHAT THIS DOES NOT COVER
    The browser itself. The worker is a stub here, so this file proves the
    desktop's trust rules and the dispatch; the real browser, the real
    prompt and the real answer are proved by
    ``tests/test_provider_session_live.py``.
"""
import os
import queue
import threading
import time

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication

from desktop.app import Window
from desktop.voice_panel import VoiceWorker


class StubWorker:
    """Stands in for the browser worker.

    It records what the desktop dispatched and never opens a browser, so
    the trust rules can be checked without a provider session.
    """

    def __init__(self):
        self.inbox = queue.Queue()
        self.halt = threading.Event()
        self.result = _StubSignal()
        self.started = False

    def start(self):
        self.started = True

    def wait(self, milliseconds=None):
        return True

    def deleteLater(self):
        pass


class _StubSignal:
    def connect(self, *args, **kwargs):
        pass

    def emit(self, *args, **kwargs):
        pass


@pytest.fixture
def spoken(tmp_path, monkeypatch):
    """A window with a live voice session and a stubbed browser worker."""
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    panel = window.voice_panel
    panel.allow.setChecked(True)
    worker = VoiceWorker(panel.consent, lambda *_: None)
    panel.worker = worker
    panel.discard_recognition = False
    worker.transcript.connect(panel.on_transcript)

    stub = StubWorker()
    monkeypatch.setattr(window.browser_provider, '_worker_for',
                        lambda provider: stub)
    try:
        yield window, panel, worker, stub
    finally:
        window.voice_approval_timer.stop()
        panel.worker = None
        window.clear_voice_desktop_approval()
        worker.deleteLater()
        window.browser_provider.shutdown()
        window.close()
        window.deleteLater()
        app.processEvents()


def say(worker, text):
    """Speak a phrase, with the real Qt provenance the desktop insists on."""
    worker.transcript.emit(text)


TAMIL = 'ஜெமினி ல் தமிழ் வரலாறு பற்றி சொல்லு'
TANGLISH = 'gemini la oru report download pannu'
ENGLISH = 'Gemini, what is the capital of France'


@pytest.mark.parametrize('phrase', [TAMIL, TANGLISH, ENGLISH])
def test_a_spoken_request_becomes_a_review_that_names_everything(spoken, phrase):
    """The review shows the website, the prompt and the file."""
    window, panel, worker, stub = spoken
    say(worker, phrase)
    app = QApplication.instance()
    app.processEvents()

    review = window.voice_desktop_approval
    assert review is not None, 'the spoken request must open a review'
    assert review['provider_request'] is not None

    plan = window.browser_provider.plan
    assert plan is not None
    assert plan.provider == 'gemini'
    assert plan.url == 'https://gemini.google.com/app'

    label = window.chat_approval_label.text()
    assert 'https://gemini.google.com/app' in label
    assert plan.prompt in label

    # Nothing was dispatched. The browser has not been touched.
    assert stub.inbox.empty()


def test_the_review_names_the_exact_file_for_an_artifact_request(spoken):
    """A request for a file proposes a fresh path before anything is sent."""
    window, panel, worker, stub = spoken
    say(worker, TANGLISH)
    QApplication.instance().processEvents()

    plan = window.browser_provider.plan
    assert plan.artifact_requested is True
    assert plan.filename
    assert plan.destination
    label = window.chat_approval_label.text()
    assert plan.destination in label
    assert stub.inbox.empty()


def test_the_code_approves_the_request_once(spoken):
    """The spoken code dispatches the request, and only once."""
    window, panel, worker, stub = spoken
    say(worker, ENGLISH)
    app = QApplication.instance()
    app.processEvents()

    review = window.voice_desktop_approval
    assert review is not None
    code = review['code']

    say(worker, f'approve action {code}')
    app.processEvents()

    assert not stub.inbox.empty(), 'the approved request must be dispatched'
    plan, workflow, download, ticket, request_id = stub.inbox.get_nowait()
    assert plan.provider == 'gemini'
    assert plan.prompt == 'what is the capital of France'

    # The review is consumed, so the same code cannot approve it again.
    assert window.voice_desktop_approval is None
    say(worker, f'approve action {code}')
    app.processEvents()
    assert stub.inbox.empty(), 'the same code must not approve a second time'


def test_a_wrong_code_approves_nothing(spoken):
    window, panel, worker, stub = spoken
    say(worker, ENGLISH)
    app = QApplication.instance()
    app.processEvents()
    assert window.voice_desktop_approval is not None

    say(worker, 'approve action 000000')
    app.processEvents()
    assert stub.inbox.empty()
    assert window.voice_desktop_approval is not None, 'the review stays on screen'


def test_a_bare_yes_approves_nothing(spoken):
    window, panel, worker, stub = spoken
    say(worker, ENGLISH)
    app = QApplication.instance()
    app.processEvents()
    assert window.voice_desktop_approval is not None

    say(worker, 'yes')
    app.processEvents()
    assert stub.inbox.empty()
    assert window.voice_desktop_approval is not None


def test_an_expired_review_approves_nothing(spoken):
    """A review that has run out cannot be approved, and is taken away."""
    window, panel, worker, stub = spoken
    say(worker, ENGLISH)
    app = QApplication.instance()
    app.processEvents()
    review = window.voice_desktop_approval
    assert review is not None
    code = review['code']

    # The review expires ninety seconds after it was created.
    review['binding'] = review['binding'].__class__(
        code=review['binding'].code, request_id=review['binding'].request_id,
        digest=review['binding'].digest, session=review['binding'].session,
        consent_revision=review['binding'].consent_revision,
        origin=review['binding'].origin, label=review['binding'].label,
        expires_at=time.monotonic() - 1)

    say(worker, f'approve action {code}')
    app.processEvents()
    assert stub.inbox.empty()


def test_a_revoked_microphone_approves_nothing(spoken):
    """Taking the microphone away throws the review away with it."""
    window, panel, worker, stub = spoken
    say(worker, ENGLISH)
    app = QApplication.instance()
    app.processEvents()
    review = window.voice_desktop_approval
    assert review is not None
    code = review['code']

    panel.allow.setChecked(False)
    app.processEvents()

    say(worker, f'approve action {code}')
    app.processEvents()
    assert stub.inbox.empty()


def test_the_emergency_stop_approves_nothing(spoken):
    window, panel, worker, stub = spoken
    say(worker, ENGLISH)
    app = QApplication.instance()
    app.processEvents()
    review = window.voice_desktop_approval
    assert review is not None
    code = review['code']

    window.stop()
    app.processEvents()

    say(worker, f'approve action {code}')
    app.processEvents()
    assert stub.inbox.empty()


def test_a_request_that_names_no_provider_is_not_a_provider_request(spoken):
    """An ordinary command is not swallowed by the browser agent."""
    window, panel, worker, stub = spoken
    say(worker, 'what is the capital of France')
    app = QApplication.instance()
    app.processEvents()
    assert window.voice_desktop_approval is None
    assert window.browser_provider.plan is None
    assert stub.inbox.empty()


def test_a_decline_sends_nothing(spoken):
    window, panel, worker, stub = spoken
    say(worker, ENGLISH)
    app = QApplication.instance()
    app.processEvents()
    review = window.voice_desktop_approval
    assert review is not None

    say(worker, f'decline action {review["code"]}')
    app.processEvents()
    assert stub.inbox.empty()
    assert window.voice_desktop_approval is None
