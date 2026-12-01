"""Driving one provider page in the authorized browser session.

WHAT THIS IS
    The part of the browser agent that actually touches the provider: it
    opens the site the plan named, puts the approved prompt in the prompt
    box, presses send once, and reads the answer back off the page.

WHAT THIS IS NOT
    It never signs in, it never fills a password, it never clicks a
    CAPTCHA, and it never presses send twice. When a provider asks the
    owner to sign in or to prove they are human, it stops and says so, and
    the owner finishes that in the visible browser window.

    The selectors are best effort, because a provider is free to change
    its page. When the page does not look the way it is expected to, the
    driver says so instead of clicking something it did not recognise.

Nothing here needs Qt, so it can be driven from a test.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
import time

from automation.browser import BrowserSession, BrowserTaskError, origin

#: How long the page gets to load before the driver gives up.
OPEN_TIMEOUT_MS = 30_000

#: How long the send button gets to be found.
ACTION_TIMEOUT_MS = 8_000


class ProviderBoundaryError(BrowserTaskError):
    """The provider asked the owner to sign in or to prove they are human."""


@dataclass(frozen=True)
class ProviderSelectors:
    """Where a provider keeps the parts the driver needs."""

    prompt: tuple = ()
    send: tuple = ()
    answer: tuple = ()
    #: Words on a page that mean the owner has to act first.
    boundary: tuple = ()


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

#: Words that mean the owner has to act before the request can go through.
_BOUNDARY_WORDS = (
    'sign in', 'log in', 'login', 'verify you are human', "i'm not a robot",
    'captcha', 'unusual traffic', 'consent',
)

#: The selectors used for each provider.
SELECTORS = {
    'gemini': ProviderSelectors(
        prompt=('rich-text-area .ql-editor', 'rich-text-area', 'div[contenteditable="true"]',
                'textarea'),
        send=('button[aria-label*="send" i]', 'button.send-button', 'button[type="submit"]'),
        answer=('model-response', 'message-content', '[data-test-id="model-response"]',
                '.model-response-text'),
    ),
    'chatgpt': ProviderSelectors(
        prompt=('#prompt-textarea', 'div[contenteditable="true"][id*="prompt"]',
                'div[contenteditable="true"]', 'textarea'),
        send=('button[data-testid="send-button"]', 'button[aria-label*="send" i]',
              'button[type="submit"]'),
        answer=('[data-message-author-role="assistant"]', '.markdown', '[class*="prose"]'),
    ),
}


@dataclass
class ProviderPage:
    """What the driver found on the page, and what it did to it."""

    url: str = ''
    submitted: bool = False
    answer: str = ''
    sent_at: float = 0.0
    notes: list = field(default_factory=list)


class ProviderSession:
    """One provider page in the authorized browser session."""

    def __init__(self, session: BrowserSession, provider: str = 'gemini'):
        self.session = session
        self.provider = provider
        self.selectors = SELECTORS.get(provider, ProviderSelectors())
        self.page_state = ProviderPage()
        self._sent = False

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
            if 'recaptcha' in lowered or 'hcaptcha' in lowered or 'challenges.cloudflare.com' in lowered:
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

    # -- the prompt -------------------------------------------------------

    async def _first(self, selectors, timeout=ACTION_TIMEOUT_MS):
        """The first element that matches one of the selectors."""
        page = self.session.page
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if await locator.count() and await locator.is_visible():
                    return locator
            except Exception:
                continue
        return None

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
            raise BrowserTaskError(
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
        if value and prompt.strip() and prompt.strip() not in value:
            raise BrowserTaskError('The provider did not keep the approved prompt.')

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
        """
        check()
        if self._sent:
            raise BrowserTaskError('The prompt was already sent to this provider.')
        button = await self._first(self.selectors.send or _SEND_BUTTONS)
        if button is None:
            raise BrowserTaskError(
                'The send button was not found. Check the provider page in the browser '
                'and try again.')
        check()
        await button.click(timeout=ACTION_TIMEOUT_MS)
        self._sent = True
        self.page_state.submitted = True
        self.page_state.sent_at = time.time()

    # -- the answer --------------------------------------------------------

    async def read_answer(self) -> str:
        """The answer as it stands on the page right now."""
        page = self.session.page
        for selector in self.selectors.answer or _ANSWER_BOXES:
            try:
                locator = page.locator(selector)
                count = await locator.count()
            except Exception:
                continue
            if not count:
                continue
            parts = []
            for index in range(min(count, 6)):
                try:
                    text = await locator.nth(index).inner_text(timeout=ACTION_TIMEOUT_MS)
                except Exception:
                    continue
                if text and text.strip():
                    parts.append(text.strip())
            if parts:
                self.page_state.answer = '\n'.join(parts)
                return self.page_state.answer
        return ''

    async def wait_for_answer(self, check=lambda: None, timeout: float = 120.0,
                              settle: float = 1.5, poll: float = 0.5) -> str:
        """Read the answer until it stops changing.

        The answer is read from the page only. Nothing is inferred, and an
        answer that never arrives returns an empty string rather than a
        guess.
        """
        deadline = time.monotonic() + max(timeout, 0.0)
        last = ''
        stable_since = None
        while True:
            check()
            text = (await self.read_answer()).strip()
            if text and text != last:
                last = text
                stable_since = time.monotonic()
            elif text and stable_since is not None and (time.monotonic() - stable_since) >= settle:
                return text
            if time.monotonic() >= deadline:
                return ''
            await self._sleep(poll)
        return ''

    async def _sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)

    # -- the artifact -----------------------------------------------------

    async def download_artifact(self, name: str, check=lambda: None) -> Path:
        """Download the file the provider offered, into the staging area.

        The file is staged, not saved. The owner still has to approve the
        exact destination before anything is written where it will stay.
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
        suggested = download.suggested_filename or name
        target = Path(session.profile) / 'downloads'
        target.mkdir(parents=True, exist_ok=True)
        saved = target / Path(suggested).name
        await download.save_as(str(saved))
        check()
        return saved


def provider_profile(root, provider: str = 'gemini') -> Path:
    """Where the authorized profile for a provider lives."""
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
    await driver.fill_prompt(plan.prompt, check)
    await workflow.submit_async(lambda _plan: driver.submit(check))
    answer = await _wait_for_answer(driver, workflow, check, timeout, settle, poll)
    staged = None
    if download:
        staged = await driver.download_artifact(plan.filename or 'download', check)
    return answer, staged, driver


async def _wait_for_answer(driver, workflow, check, timeout, settle, poll):
    """Read the answer until it stops changing, or the time runs out."""
    deadline = time.monotonic() + max(timeout, 0.0)
    last = ''
    stable_since = None
    while True:
        check()
        text = (await driver.read_answer()).strip()
        if text and text != last:
            last = text
            stable_since = time.monotonic()
        elif text and stable_since is not None and (time.monotonic() - stable_since) >= settle:
            return workflow.accept_answer(text)
        if time.monotonic() >= deadline:
            workflow.timeout()
            raise BrowserTaskError(workflow.reason)
        await asyncio.sleep(poll)


__all__ = ['ACTION_TIMEOUT_MS', 'OPEN_TIMEOUT_MS', 'ProviderBoundaryError', 'ProviderPage',
           'ProviderSelectors', 'ProviderSession', 'SELECTORS', 'provider_profile',
           'run_provider_workflow']
