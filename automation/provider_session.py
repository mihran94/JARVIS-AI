"""Driving one provider page in the authorized browser session.

WHAT THIS IS
    The part of the browser agent that actually touches the provider: it
    opens the site the plan named, puts the approved prompt in the prompt
    box, presses send once, and reads the *new* answer back off the page.

WHAT THIS IS NOT
    It never signs in, it never fills a password, it never clicks a
    CAPTCHA, and it never presses send twice. When a provider asks the
    owner to sign in or to prove they are human, it stops and says so, and
    the owner finishes that in the visible browser window.

    It also never offers an old message as the answer. The state of the
    conversation is taken before the prompt is sent, and only what arrives
    after that is the result.

    The selectors are best effort, because a provider is free to change
    its page. When the page does not look the way it is expected to, the
    driver says so instead of clicking something it did not recognise, and
    a control that matches more than one element is refused rather than
    guessed at.

Nothing here needs Qt, so it can be driven from a test.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import os
from pathlib import Path
import tempfile
import time

from automation.browser import BrowserSession, BrowserTaskError, origin
from automation.provider_browser import ProviderDispatchUnknown

#: How long the page gets to load before the driver gives up.
OPEN_TIMEOUT_MS = 30_000

#: How long the send button gets to be found.
ACTION_TIMEOUT_MS = 8_000


class ProviderBoundaryError(BrowserTaskError):
    """The provider asked the owner to sign in or to prove they are human."""


class ProviderControlError(BrowserTaskError):
    """The page did not look the way the driver needed it to look."""


@dataclass(frozen=True)
class ProviderSelectors:
    """Where a provider keeps the parts the driver needs."""

    prompt: tuple = ()
    send: tuple = ()
    answer: tuple = ()
    #: The control that is present only while the answer is still arriving.
    streaming: tuple = ()


#: The prompt boxes, in the order they are tried.
_PROMPT_BOXES = (
    'textarea[aria-label*="prompt" i]',
    'div[contenteditable="true"][role="textbox"]',
    'div[contenteditable="true"]',
    'textarea',
)

#: The send buttons, in the order they are tried.
_SEND_BUTTONS = (
    'button[aria-label*="send" i]',
    'button[aria-label*="submit" i]',
    'button[aria-label*="ask" i]',
    'button[type="submit"]',
)

#: The answer containers, in the order they are tried.
_ANSWER_BOXES = (
    '[data-message-author-role="assistant"]',
    'message-content',
    '.model-response-text',
    '.response-content',
    '[class*="response" i]',
)

#: The control a provider shows while it is still writing the answer.
_STREAMING_CONTROLS = (
    'button[aria-label*="stop" i]',
    'button[aria-label*="stop generating" i]',
    '[data-testid="stop-button"]',
)

#: Words that mean the owner has to act before the request can go through.
_BOUNDARY_WORDS = (
    'sign in', 'log in', 'login', 'verify you are human', "i'm not a robot",
    'captcha', 'unusual traffic',
)

#: The selectors used for each provider.
SELECTORS = {
    'gemini': ProviderSelectors(
        prompt=('rich-text-area .ql-editor', 'rich-text-area', 'div[contenteditable="true"]',
                'textarea'),
        send=('button[aria-label*="send" i]', 'button.send-button', 'button[type="submit"]'),
        answer=('model-response', 'message-content', '[data-test-id="model-response"]',
                '.model-response-text'),
        streaming=('button[aria-label*="stop" i]', 'button.send-button[disabled]'),
    ),
    'chatgpt': ProviderSelectors(
        prompt=('#prompt-textarea', 'div[contenteditable="true"][id*="prompt"]',
                'div[contenteditable="true"]', 'textarea'),
        send=('button[data-testid="send-button"]', 'button[aria-label*="send" i]',
              'button[type="submit"]'),
        answer=('[data-message-author-role="assistant"]', '.markdown', '[class*="prose"]'),
        streaming=('button[data-testid="stop-button"]', 'button[aria-label*="stop" i]'),
    ),
}


@dataclass(frozen=True)
class ProviderSnapshot:
    """The conversation as it stood before the prompt was sent.

    Everything that arrives after this snapshot is new. Anything that was
    already on the page is not the answer to this request.
    """

    count: int = 0
    last_text: str = ''
    last_id: str = ''


@dataclass
class ProviderPage:
    """What the driver found on the page, and what it did to it."""

    url: str = ''
    submitted: bool = False
    answer: str = ''
    sent_at: float = 0.0
    notes: list = field(default_factory=list)
    snapshot: ProviderSnapshot = field(default_factory=ProviderSnapshot)


class ProviderSession:
    """One provider page in the authorized browser session."""

    def __init__(self, session: BrowserSession, provider: str = 'gemini'):
        self.session = session
        self.provider = provider
        self.selectors = SELECTORS.get(provider, ProviderSelectors())
        self.page_state = ProviderPage()
        self._sent = False
        #: The exact prompt that was written into the box and read back.
        self._prompt_text = ''

    # -- the page ---------------------------------------------------------

    async def open(self, url: str, check=lambda: None) -> ProviderPage:
        """Open the provider page and confirm it is the one that was planned.

        A redirect to a sign-in page, or to a different site altogether, is
        refused: the workflow only ever acts on the site the owner approved.
        """
        check()
        expected = origin(url)
        await self.session.start()
        check()
        response = await self.session.page.goto(url, wait_until='domcontentloaded',
                                                timeout=OPEN_TIMEOUT_MS)
        check()
        if not response or not response.ok:
            raise BrowserTaskError('The provider did not return a page.')
        current = origin(self.session.page.url)
        if current != expected:
            raise ProviderBoundaryError(
                f'The provider redirected to {current}. Open {expected} in the browser '
                'and try again.')
        self.session.allowed = expected
        self.page_state.url = self.session.page.url
        await self._check_boundary(check)
        return self.page_state

    async def _check_boundary(self, check) -> None:
        """Stop if the owner has to sign in or prove they are human."""
        check()
        page = self.session.page
        try:
            if await page.locator('input[type="password"]').count():
                raise ProviderBoundaryError(
                    'The provider asked for a password. Sign in yourself in the visible '
                    'browser window, then ask again.')
            frames = [frame.url for frame in page.frames]
        except ProviderBoundaryError:
            raise
        except Exception:
            return
        for url in frames:
            lowered = url.lower()
            if ('recaptcha' in lowered or 'hcaptcha' in lowered
                    or 'challenges.cloudflare.com' in lowered):
                raise ProviderBoundaryError(
                    'The provider asked for a human check. Complete it in the visible '
                    'browser window, then ask again.')
        try:
            body = (await page.inner_text('body', timeout=ACTION_TIMEOUT_MS))[:6000].lower()
        except Exception:
            return
        for word in _BOUNDARY_WORDS:
            if word in body:
                self.page_state.notes.append(f'boundary word seen: {word}')
                raise ProviderBoundaryError(
                    'The provider is asking the owner to sign in or to confirm first. '
                    'Finish that in the visible browser window, then ask again.')

    def _assert_origin(self) -> None:
        """The page must still be the site the plan named."""
        allowed = self.session.allowed
        if not allowed:
            raise ProviderControlError('The browser was not opened for this provider.')
        try:
            current = origin(self.session.page.url)
        except BrowserTaskError:
            raise ProviderControlError(
                'The browser is no longer on the provider site.') from None
        if current != allowed:
            raise ProviderControlError(
                f'The browser moved to {current}, so nothing was sent. Open {allowed} '
                'and try again.')

    # -- the controls -----------------------------------------------------

    async def _first(self, selectors, timeout=ACTION_TIMEOUT_MS, *, ambiguous_is_error=True):
        """The one element that matches a selector.

        A selector that matches more than one element is ambiguous, and an
        ambiguous control is refused: clicking the first of two equally
        plausible buttons is a guess, and the driver does not guess.
        """
        page = self.session.page
        for selector in selectors:
            try:
                locator = page.locator(selector)
                count = await locator.count()
            except Exception:
                continue
            if not count:
                continue
            if count > 1:
                try:
                    visible = 0
                    for index in range(count):
                        if await locator.nth(index).is_visible():
                            visible += 1
                    if visible > 1:
                        if ambiguous_is_error:
                            raise ProviderControlError(
                                f'The page has more than one control that matches '
                                f'"{selector}". Check the page and try again.')
                except ProviderControlError:
                    raise
                except Exception:
                    continue
            try:
                element = locator.first
                if await element.count() and await element.is_visible():
                    return element
            except Exception:
                continue
        return None

    # -- the conversation state -------------------------------------------

    async def snapshot(self) -> ProviderSnapshot:
        """The conversation as it stands now, before anything is sent."""
        page = self.session.page
        for selector in self.selectors.answer or _ANSWER_BOXES:
            try:
                locator = page.locator(selector)
                count = await locator.count()
            except Exception:
                continue
            if not count:
                continue
            last = ''
            last_id = ''
            try:
                last = (await locator.nth(count - 1).inner_text(timeout=ACTION_TIMEOUT_MS)).strip()
                last_id = await locator.nth(count - 1).evaluate(
                    "e => e.id || e.getAttribute('data-id') || ''")
            except Exception:
                pass
            return ProviderSnapshot(count=count, last_text=last, last_id=last_id)
        return ProviderSnapshot()

    async def read_new_answer(self, snapshot: ProviderSnapshot) -> str:
        """Only the answers that arrived after the snapshot.

        An answer that was already on the page is never the result of this
        request, so it is not read at all.
        """
        page = self.session.page
        for selector in self.selectors.answer or _ANSWER_BOXES:
            try:
                locator = page.locator(selector)
                count = await locator.count()
            except Exception:
                continue
            if count <= snapshot.count:
                continue
            parts = []
            for index in range(snapshot.count, count):
                try:
                    # The DOM's own text, not the rendered text. The page
                    # writes the answer into the DOM the moment it is
                    # written, but the browser may not have painted it yet,
                    # and the rendered text can therefore still be the
                    # previous, half-written answer.
                    text = await locator.nth(index).evaluate(
                        'element => element.textContent', timeout=ACTION_TIMEOUT_MS)
                except Exception:
                    continue
                if text and text.strip():
                    parts.append(text.strip())
            if parts:
                return '\n'.join(parts)
        return ''

    async def read_answer_and_state(self, snapshot):
        """The answer and the provider's own state, from the same instant.

        This is one evaluation, so the answer and the "still writing"
        state cannot disagree. Two separate reads cannot be safe here: the
        page may write the last of an answer between them, and a read that
        says "the provider has finished" paired with an answer that was
        read before it stopped reports a part of the answer as if it were
        the whole answer.

        It returns ``(answer, still_writing)``.
        """
        page = self.session.page
        answer_selectors = list(self.selectors.answer or _ANSWER_BOXES)
        streaming_selectors = list(self.selectors.streaming or _STREAMING_CONTROLS)
        try:
            payload = await page.evaluate(
                """([answers, streaming, after]) => {
                    const shown = (node) => node && node.getClientRects().length > 0;
                    const writing = streaming.some(
                        (selector) => Array.from(document.querySelectorAll(selector)).some(shown));
                    for (const selector of answers) {
                        const nodes = Array.from(document.querySelectorAll(selector));
                        const parts = nodes.slice(after)
                            .map((node) => (node.textContent || '').trim())
                            .filter(Boolean);
                        if (parts.length) {
                            return { text: parts.join('\\n'), writing: writing };
                        }
                    }
                    return { text: '', writing: writing };
                }""", [answer_selectors, streaming_selectors, int(snapshot.count)])
        except Exception:
            return '', True
        if not isinstance(payload, dict):
            return '', True
        return str(payload.get('text') or ''), bool(payload.get('writing'))

    async def generation_complete(self) -> bool:
        """Whether the provider has finished writing.

        A pause in the stream is not proof. The provider's own stop control
        is the proof: while it is on the page, the answer is still coming.
        """
        page = self.session.page
        for selector in self.selectors.streaming or _STREAMING_CONTROLS:
            try:
                locator = page.locator(selector)
                if await locator.count() and await locator.first.is_visible():
                    return False
            except Exception:
                continue
        return True

    # -- the prompt -------------------------------------------------------

    async def fill_prompt(self, prompt: str, check=lambda: None) -> None:
        """Put the approved prompt into the provider's prompt box.

        The box is filled but not sent. Sending is a separate, explicit
        step, so a filled prompt can always be read by the owner first.
        """
        check()
        if self._sent:
            raise BrowserTaskError('The prompt was already sent to this provider.')
        box = await self._first(self.selectors.prompt or _PROMPT_BOXES)
        if box is None:
            raise ProviderControlError(
                'The provider prompt box was not found. Open the site and check it in the '
                'browser, then ask again.')
        await box.click(timeout=ACTION_TIMEOUT_MS)
        check()
        try:
            await box.fill(prompt, timeout=ACTION_TIMEOUT_MS)
        except Exception:
            # A rich text editor does not always accept fill(). Typing does.
            await box.type(prompt, delay=1, timeout=ACTION_TIMEOUT_MS)
        check()
        value = await self._read_prompt_value(box)
        # A missing readback is not a verification. The exact approved text
        # has to be there, or the request is not sent.
        if not value:
            raise ProviderControlError(
                'The provider did not show the approved prompt, so nothing was sent.')
        if value.strip() != prompt.strip():
            raise ProviderControlError(
                'The provider prompt box does not hold the approved prompt, so nothing '
                'was sent.')
        self._prompt_text = prompt

    async def _read_prompt_value(self, box) -> str:
        try:
            return await box.evaluate(
                "e => (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') ? e.value : e.innerText")
        except Exception:
            return ''

    # -- the submission ---------------------------------------------------

    async def submit(self, check=lambda: None) -> None:
        """Press send, exactly once.

        The second call is refused by this object and by the workflow that
        owns it, so a page that re-renders cannot cause a second prompt to
        be sent.

        Everything is checked again immediately before the click: the site,
        the sign-in boundary, and the exact approved prompt. If the click
        itself fails, the outcome is reported as unknown, because the
        provider may already have the prompt.
        """
        check()
        if self._sent:
            raise BrowserTaskError('The prompt was already sent to this provider.')
        self._assert_origin()
        await self._check_boundary(check)
        box = await self._first(self.selectors.prompt or _PROMPT_BOXES)
        if box is None:
            raise ProviderControlError(
                'The provider prompt box was not found, so nothing was sent.')
        if not self._prompt_text:
            raise ProviderControlError(
                'The approved prompt was never written to the page, so nothing was sent.')
        value = await self._read_prompt_value(box)
        if not value or value.strip() != self._prompt_text.strip():
            raise ProviderControlError(
                'The provider prompt box does not hold the approved prompt, so nothing '
                'was sent.')
        button = await self._first(self.selectors.send or _SEND_BUTTONS)
        if button is None:
            raise ProviderControlError(
                'The send button was not found. Check the provider page in the browser '
                'and try again.')
        check()
        try:
            await button.click(timeout=ACTION_TIMEOUT_MS)
        except Exception as error:
            # The click may have reached the page before the error. Nobody
            # may say it did not.
            raise ProviderDispatchUnknown(
                'The send button was pressed, but the provider did not confirm it. '
                'Check the provider page before asking again.') from error
        self._sent = True
        self.page_state.submitted = True
        self.page_state.sent_at = time.time()

    # -- the answer --------------------------------------------------------

    async def wait_for_answer(self, snapshot: ProviderSnapshot, check=lambda: None,
                              timeout: float = 120.0, settle: float = 1.5,
                              poll: float = 0.5) -> str:
        """Read the new answer until the provider has finished writing it.

        The answer is read from the page only. Nothing is inferred, and an
        answer that never arrives returns an empty string rather than a
        guess.
        """
        deadline = time.monotonic() + max(timeout, 0.0)
        last = ''
        stable_since = None
        while True:
            check()
            text = (await self.read_new_answer(snapshot)).strip()
            complete = await self.generation_complete()
            if text and text != last:
                last = text
                stable_since = time.monotonic()
            elif text and complete and stable_since is not None and (
                    time.monotonic() - stable_since) >= settle:
                self.page_state.answer = text
                return text
            if time.monotonic() >= deadline:
                return ''
            await asyncio.sleep(poll)
        return ''

    # -- the artifact -----------------------------------------------------

    async def download_artifact(self, name: str, check=lambda: None) -> Path:
        """Download the file the provider offered, into the staging area.

        The file is staged under a unique name, so two downloads never
        share a path, and it is not the file the owner keeps: the exact
        destination still has to be reviewed and approved.
        """
        check()
        session = self.session
        page = session.page
        link = await self._first((
            'a[download]',
            'a[href$=".pdf"]',
            'a[href$=".docx"]',
            'a[href$=".txt"]',
            'a[href$=".png"]',
            'a[href$=".csv"]',
        ))
        if link is None:
            raise BrowserTaskError('The provider did not offer a file to download.')
        async with page.expect_download(timeout=ACTION_TIMEOUT_MS) as waiting:
            await link.click(timeout=ACTION_TIMEOUT_MS)
            download = await waiting.value
        check()
        folder = Path(session.profile) / 'downloads'
        folder.mkdir(parents=True, exist_ok=True)
        handle, unique = tempfile.mkstemp(prefix='artifact-', suffix='.part', dir=str(folder))
        os.close(handle)
        target = Path(unique)
        try:
            await download.save_as(str(target))
        except Exception:
            target.unlink(missing_ok=True)
            raise
        check()
        return target


def provider_profile(root, provider: str = 'gemini') -> Path:
    """Where the authorized profile for a provider lives.

    Each provider has its own profile. A profile is never copied and never
    shared, so one provider can never borrow the other's session.
    """
    return Path(root) / f'browser-profile-{provider}'


async def run_provider_workflow(session, plan, workflow, *, check=lambda: None,
                                 download: bool = False, timeout: float = 120.0,
                                 settle: float = 1.5, poll: float = 0.5, driver=None):
    """Open the plan's site, send the prompt once, and read the answer.

    The workflow owns the rules: nothing is sent before the owner approved
    it, the prompt is sent exactly once, and an answer cannot be recorded
    for a request that was never sent. This function only does the work.

    It returns the answer and, when a file was asked for, the path of the
    staged download. The staged file is not the file the owner keeps: it
    still has to be reviewed and saved to its exact destination.
    """
    driver = driver if driver is not None else ProviderSession(session, plan.provider)
    await driver.open(plan.url, check)
    snapshot = await driver.snapshot()
    await driver.fill_prompt(plan.prompt, check)
    await workflow.submit_async(lambda _plan: driver.submit(check))
    answer = await _wait_for_answer(driver, workflow, snapshot, check, timeout, settle, poll)
    staged = None
    if download:
        staged = await driver.download_artifact(plan.filename or 'download', check)
    return answer, staged, driver


async def _wait_for_answer(driver, workflow, snapshot, check, timeout, settle, poll):
    """Read the answer until the provider has finished writing it.

    The answer and the provider's own "still writing" state are read in
    **one** evaluation, so they are always from the same instant. That is
    what makes this safe: the page may write the last of an answer
    between two reads, and two reads cannot tell which of them belongs
    to the finished answer.

    The answer that is reported is one that was read after the provider
    had stopped, and two such reads have to agree for the settle time.
    """
    deadline = time.monotonic() + max(timeout, 0.0)
    last = ''
    confirmed = ''
    completed_at = None
    while True:
        check()
        text, writing = await driver.read_answer_and_state(snapshot)
        text = text.strip()
        if not writing:
            if completed_at is None:
                completed_at = time.monotonic()
            if (text and text == confirmed
                    and (time.monotonic() - completed_at) >= settle):
                return workflow.accept_answer(text)
            confirmed = text
        if text and text != last:
            last = text
        if time.monotonic() >= deadline:
            workflow.timeout()
            raise BrowserTaskError(workflow.reason)
        await asyncio.sleep(poll)


__all__ = ['ACTION_TIMEOUT_MS', 'OPEN_TIMEOUT_MS', 'ProviderBoundaryError',
           'ProviderControlError', 'ProviderPage', 'ProviderSelectors', 'ProviderSession',
           'ProviderSnapshot', 'SELECTORS', 'provider_profile', 'run_provider_workflow']
