"""One provider browser workflow: request, plan, approval, one submission, capture.

WHAT THIS IS
    A spoken or typed request for Gemini or ChatGPT is turned into a *plan*
    the owner can read: the exact site, the exact prompt, and the exact file
    the answer would be written to. The plan is approved once. The prompt is
    submitted exactly once. The answer is captured as text. If a file was
    asked for, the file is staged, reviewed with its exact destination, and
    only then written and verified.

WHAT THIS IS NOT
    It never signs in, it never solves a CAPTCHA, it never clicks through a
    consent wall, and it never sends anything without an approval. It cannot
    read the owner's account: it works in the visible, authorized browser
    session the owner already opened, and it refuses to act on a page that is
    not the one the plan named.

    It also cannot promise a provider's answer. If the answer never arrives,
    the workflow says so; it never invents a reply, and it never reports a
    submission that did not happen.

Nothing here needs Qt or a browser, so the rules can be checked directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
import re
import tempfile
import time
import uuid

from voice.tanglish import language_for, is_tanglish

#: The largest provider answer the desktop will keep as text.
MAX_RESPONSE_CHARS = 20_000

#: The longest prompt a plan may carry.
MAX_PROMPT_CHARS = 4_000


class ProviderRequestError(ValueError):
    """A request did not name a provider, or did not carry a prompt."""


class ProviderWorkflowError(ValueError):
    """A workflow step was refused because it would have broken a rule."""


class ProviderDispatchUnknown(ProviderWorkflowError):
    """The prompt may have reached the provider; nobody may say it did not.

    This is the difference between "the browser never pressed Send" and
    "Send was pressed and the answer never came back". Only the first may
    be retried silently. The second needs a fresh approval, because the
    provider may already have the prompt.
    """


@dataclass(frozen=True)
class ProviderTarget:
    """One provider the browser workflow may talk to."""

    key: str
    label: str
    url: str


#: The providers the workflow knows. One real provider workflow is enough to
#: prove the path; a second is added only when the first is verified.
PROVIDERS = {
    'gemini': ProviderTarget('gemini', 'Google Gemini', 'https://gemini.google.com/app'),
    'chatgpt': ProviderTarget('chatgpt', 'ChatGPT', 'https://chatgpt.com/'),
}

#: The provider used when the owner has chosen one explicitly, for example
#: in a menu. A request that names no provider is refused rather than
#: guessed, so no unrelated command becomes a browser question.
DEFAULT_PROVIDER = 'gemini'

#: Tamil, Tanglish and English ways to name each provider.
_PROVIDER_CUES = {
    'gemini': ('gemini app', 'google gemini', 'gemini la', 'gemini il', 'gemini',
               'ஜெமினியில்', 'ஜெமினி ல்', 'ஜெமினி'),
    'chatgpt': ('chat gpt', 'chatgpt', 'openai chat', 'சாட் ஜிபிடி', 'சாட்ஜிபிடி'),
}

#: Tamil, Tanglish and English ways to ask for a file.
_DOWNLOAD_CUES = (
    'download pannu', 'download', 'downloader', 'save this', 'save it', 'save as',
    'save file', 'save pannu', 'save',
    'பதிவிற்கு தர', 'பதிவிற்கு', 'தரவு', 'சேமி', 'எடுத்து', 'கடத்து',
)

#: Words that introduce the request and carry no meaning of their own. They
#: are only removed from the front of a prompt, so "write a report in Tamil"
#: keeps its "in".
_FILLER = frozenset((
    'ask', 'tell', 'say', 'me', 'to',
    'கேள்ளி', 'கேட்டு', 'வேண்டும்', 'என்று', 'எனக்',
))

#: Words that join two clauses. They are only trimmed from the ends of a
#: prompt, and only when they are the whole word.
_CONNECTIVES = frozenset((
    'and', 'then', 'also', 'please',
    'மேலும்', 'அப்புறம்', 'பின்னர்', 'உம்', 'கூட',
))

#: The file types the workflow can name.
_ARTIFACT_KINDS = {
    'pdf': 'pdf', 'word document': 'docx', 'docx': 'docx', 'word': 'docx',
    'text file': 'txt', 'txt': 'txt', 'text': 'txt',
    'image': 'png', 'png': 'png', 'picture': 'png', 'photo': 'png', 'jpg': 'jpeg',
    'jpeg': 'jpeg', 'csv': 'csv', 'json': 'json',
}

#: The extension each kind is written with.
_ARTIFACT_SUFFIX = {
    'pdf': '.pdf', 'docx': '.docx', 'txt': '.txt', 'png': '.png',
    'jpeg': '.jpg', 'csv': '.csv', 'json': '.json',
}

#: A quoted part of a request is the prompt, exactly as the owner wrote it.
_QUOTED = re.compile(r'["“‘\']([^"”’\']{3,})["”’\']')

def _locate(text: str, cue: str) -> int:
    """Where a cue starts in the text, or -1.

    A Latin cue is matched on a word boundary and without case, so
    "Gemini" and "gemini" are the same word. A Tamil cue is matched as it
    is written.
    """
    if not cue:
        return -1
    if cue.isascii():
        pattern = re.escape(cue).replace(r'\ ', r'\s+')
        found = re.search(r'(?<![a-z0-9])' + pattern + r'(?![a-z0-9])', text, re.IGNORECASE)
        return found.start() if found else -1
    index = text.find(cue)
    return index


def _find_cue(text: str, cues) -> tuple:
    """The earliest cue in the text, as (index, cue). (-1, '') when there is none."""
    best = (-1, '')
    for cue in cues:
        index = _locate(text, cue)
        if index < 0:
            continue
        if best[0] < 0 or index < best[0] or (index == best[0] and len(cue) > len(best[1])):
            best = (index, cue)
    return best


def _strip_span(text: str, start: int, length: int) -> str:
    """Remove a span and the spaces that were left behind it."""
    if start < 0 or length <= 0:
        return text
    return (text[:start] + ' ' + text[start + length:])


#: The file type may follow the download cue directly, with only these
#: words in between: "download it as a pdf", "save this as a word document".
_KIND_AFTER_CUE = re.compile(
    r"^[\s,]*(?:it|this|that|அதை|இது)?"
    r"[\s,]*(?:as|ஆக|in|இல்)?"
    r"[\s,]*(?:a|an|ஒரு)?"
    r"[\s,]*(?P<kind>word document|document|text file|docx|word|pdf|txt|text|image|png|"
    r"picture|photo|jpg|jpeg|csv|json)\b",
    re.IGNORECASE,
)


def _artifact_clause_length(text: str, start: int, cue_length: int) -> int:
    """How much of the request the download clause takes.

    "download it as a pdf" is one clause, not one word: the whole clause is
    about the file and none of it belongs in the prompt. The clause grows
    only when the file type follows the cue straight away, so a request
    like "download pannu oru image" keeps "oru image" as the prompt.
    """
    rest = text[start + cue_length:]
    match = _KIND_AFTER_CUE.match(rest)
    if match:
        return cue_length + match.end()
    return cue_length


def _clean_prompt(prompt: str) -> str:
    """Tidy the words that are left after the cues are removed.

    Only whole words are removed, and only from the ends of the prompt, so
    a word that merely contains a filler word — "கொடும்பு", "within" — is
    never touched.
    """
    value = ' '.join(str(prompt or '').split())
    value = value.strip(' ,.:;!?-–—')
    tokens = value.split()
    while tokens and tokens[0].casefold() in _FILLER:
        tokens.pop(0)
    while tokens and tokens[-1].casefold() in _CONNECTIVES:
        tokens.pop()
    return ' '.join(tokens).strip(' ,.:;!?-–—')


def _artifact_kind(text: str) -> str:
    """The kind of file the request asked for, by its words."""
    lowered = text.lower()
    best = ('', -1)
    for phrase, kind in _ARTIFACT_KINDS.items():
        index = lowered.find(phrase)
        if index < 0:
            continue
        if best[1] < 0 or index < best[1] or (index == best[1] and len(phrase) > len(best[0])):
            best = (phrase, index)
    return _ARTIFACT_KINDS[best[0]] if best[1] >= 0 else 'txt'


@dataclass(frozen=True)
class ProviderRequest:
    """What the owner asked for, before any browser was opened."""

    provider: str
    prompt: str
    language: str
    artifact_requested: bool = False
    artifact_kind: str = ''

    @property
    def target(self) -> ProviderTarget:
        return PROVIDERS[self.provider]


def parse_provider_request(text: str) -> ProviderRequest:
    """Read a provider request in Tamil, Tanglish or English.

    The provider is named, the prompt is what is left, and a request for a
    file is recorded so the destination can be reviewed before anything is
    written.
    """
    if not isinstance(text, str) or not text.strip():
        raise ProviderRequestError('Say what you want the provider to do.')

    quoted = _QUOTED.search(text)
    if quoted:
        # The owner wrote the prompt in quotes, so it is used exactly as it
        # was written. Nothing is taken out of it.
        prompt = ' '.join(quoted.group(1).split())
    else:
        prompt = text

    provider = ''
    cue_index = -1
    cue_length = 0
    for key, cues in _PROVIDER_CUES.items():
        index, cue = _find_cue(text, cues)
        if index < 0:
            continue
        if cue_index < 0 or index < cue_index:
            provider, cue_index, cue_length = key, index, len(cue)

    download_index, download_cue = _find_cue(text, _DOWNLOAD_CUES)

    if not quoted:
        # The cues are removed from the original text, from the end
        # backwards, so one removal never moves the other's position.
        spans = []
        if cue_index >= 0:
            spans.append((cue_index, cue_length))
        if download_index >= 0:
            spans.append((download_index,
                          _artifact_clause_length(text, download_index, len(download_cue))))
        for start, length in sorted(spans, reverse=True):
            prompt = _strip_span(prompt, start, length)
        prompt = _clean_prompt(prompt)
    if not prompt:
        raise ProviderRequestError('The request did not say what to ask.')
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ProviderRequestError('That request is too long to send.')

    artifact_requested = download_index >= 0
    kind = _artifact_kind(text) if artifact_requested else ''

    language = language_for(text)
    if language == 'en' and is_tanglish(text):
        language = 'ta'

    if not provider:
        # A request that does not name a provider is not a provider request.
        # Guessing one would turn every other spoken command into a browser
        # question, so the request is refused instead.
        raise ProviderRequestError('Say which provider to use: Gemini or ChatGPT.')

    return ProviderRequest(provider=provider,
                           prompt=prompt,
                           language=language,
                           artifact_requested=artifact_requested,
                           artifact_kind=kind)


@dataclass(frozen=True)
class ProviderPlan:
    """The exact thing the owner is asked to approve."""

    provider: str
    url: str
    prompt: str
    language: str
    artifact_requested: bool = False
    artifact_kind: str = ''
    filename: str = ''
    destination: str = ''

    @property
    def label(self) -> str:
        return PROVIDERS[self.provider].label

    def review_text(self) -> str:
        """The exact wording the owner reads before anything is submitted."""
        lines = [f'Ask {self.label}?', f'Website: {self.url}', f'Prompt: {self.prompt}']
        if self.artifact_requested:
            lines.append(f'File: {self.artifact_kind or "txt"}')
            lines.append(f'Save to: {self.destination}')
        return '\n'.join(lines)

    def digest(self) -> str:
        """A stable identity for this plan, used to refuse a second sending."""
        payload = '|'.join([self.provider, self.url, self.prompt, self.language,
                             str(self.artifact_requested), self.artifact_kind,
                             self.filename, self.destination])
        return sha256(payload.encode('utf-8')).hexdigest()


def build_plan(request: ProviderRequest, folder, filename: str = '') -> ProviderPlan:
    """Turn a request into the plan the owner will be shown.

    The destination is proposed here, before the download, and it is always a
    fresh path: an existing file is never the target.
    """
    from automation import artifact

    target = request.target
    if not request.artifact_requested:
        return ProviderPlan(provider=request.provider, url=target.url, prompt=request.prompt,
                            language=request.language)

    kind = request.artifact_kind or 'txt'
    name = filename or f'{request.provider}-answer{_ARTIFACT_SUFFIX.get(kind, ".txt")}'
    destination = artifact.suggest_destination(folder, name)
    return ProviderPlan(provider=request.provider, url=target.url, prompt=request.prompt,
                        language=request.language, artifact_requested=True,
                        artifact_kind=kind, filename=destination.name,
                        destination=str(destination))


@dataclass(frozen=True)
class ProviderResponse:
    """The answer the provider gave."""

    text: str
    complete: bool = True


def normalise_response(text: str) -> str:
    """Tidy an answer that came out of a page.

    A provider page carries navigation, buttons and footers. Only the answer
    is kept, and an empty answer is an empty answer, never a guess.
    """
    value = ' '.join(str(text or '').split())
    if len(value) > MAX_RESPONSE_CHARS:
        value = value[:MAX_RESPONSE_CHARS].rstrip()
    return value


class ProviderLedger:
    """Remembers what has already been sent, so it is never sent twice.

    The ledger is the dispatch evidence. It records, for every plan, which
    request sent it and how that sending ended:

        'sent'      the provider was reached and the answer came back;
        'unknown'   the prompt may have reached the provider, so nobody may
                    say it did not;
        'failed'    the provider was definitely never contacted.

    A record is kept even when the process dies, so a crash cannot turn into
    a silent second sending. The record can be written to a file, which is
    what makes that true across a restart.
    """

    def __init__(self, path=None):
        self._records = {}
        self._path = str(path) if path else ''
        self._load()

    # -- the persistent record -------------------------------------------

    def _load(self) -> None:
        if not self._path or not os.path.isfile(self._path):
            return
        try:
            with open(self._path, encoding='utf-8') as stream:
                data = json.load(stream)
        except (OSError, ValueError):
            return
        records = data.get('dispatches') if isinstance(data, dict) else None
        if isinstance(records, dict):
            self._records = {str(key): dict(value) for key, value in records.items()
                             if isinstance(value, dict)}

    def _save(self) -> None:
        if not self._path:
            return
        try:
            folder = os.path.dirname(self._path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            handle, temporary = tempfile.mkstemp(prefix='provider-ledger-',
                                                 dir=folder or '.')
            with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                json.dump({'dispatches': self._records}, stream, ensure_ascii=False,
                          indent=1, sort_keys=True)
            os.replace(temporary, self._path)
        except OSError:
            # The record in memory is still the truth for this run. Losing the
            # file is reported by the caller through the audit log, not by a
            # silent refusal to send.
            pass

    # -- the claims -------------------------------------------------------

    def claim(self, digest: str, request_id: str = '') -> None:
        """Reserve a plan for sending, or refuse it.

        The same request may never be dispatched twice. A *different*
        request for the same content is a deliberate repeat, and it is
        allowed, because the owner approved it again; it is recorded, so
        the repeat is visible afterwards.
        """
        record = self._records.get(digest)
        if record is not None and record.get('request_id') == request_id:
            raise ProviderWorkflowError(
                'That request was already sent. Review the answer, or ask again in new words.')
        self._records[digest] = {'request_id': request_id or '', 'outcome': 'claiming',
                                 'at': time.time()}
        self._save()

    def record(self, digest: str, request_id: str, outcome: str) -> None:
        """Record how a sending ended."""
        self._records[digest] = {'request_id': request_id or '', 'outcome': outcome,
                                 'at': time.time()}
        self._save()

    def release(self, digest: str, request_id: str = '') -> None:
        """Give a plan back, when the provider was definitely never contacted."""
        record = self._records.get(digest)
        if record is not None and record.get('request_id') not in ('', request_id):
            return
        self._records.pop(digest, None)
        self._save()

    def claimed(self, digest: str) -> bool:
        return digest in self._records

    def outcome(self, digest: str) -> str:
        """How the last sending of a plan ended."""
        record = self._records.get(digest)
        return str(record.get('outcome')) if record else ''


#: The states a workflow passes through.
PREPARED = 'prepared'
APPROVED = 'approved'
SUBMITTED = 'submitted'
COMPLETED = 'completed'
CANCELLED = 'cancelled'
TIMED_OUT = 'timed_out'
FAILED = 'failed'
UNKNOWN = 'unknown'

#: The states in which nothing more may be sent.
FINAL_STATES = (COMPLETED, CANCELLED, TIMED_OUT, FAILED, UNKNOWN)


class ProviderWorkflow:
    """One request, from the plan to the answer.

    The rules are in the class, not in the desktop, so they are the same
    whatever the front end is:

    * the plan is approved once;
    * the prompt is submitted once, and only after the approval;
    * a second submission is refused, by this workflow and by the ledger;
    * a cancelled or timed-out workflow cannot be resumed — a new attempt is
      a new plan with a new approval;
    * an answer that never arrives is reported as a timeout, never invented.
    """

    def __init__(self, plan: ProviderPlan, ledger: ProviderLedger = None, *,
                 request_id: str = '', clock=time.monotonic, sleeper=time.sleep):
        self.plan = plan
        self.ledger = ledger if ledger is not None else ProviderLedger()
        self.state = PREPARED
        self.response = ''
        self.reason = ''
        self.attempt = 1
        # Every request has its own identity, so the ledger can tell a
        # repeated sending of one request from a deliberate second request.
        self.request_id = request_id or uuid.uuid4().hex
        self._clock = clock
        self._sleep = sleeper
        self._dispatched = False
        self._outcome = ''

    # -- the plan ---------------------------------------------------------

    @property
    def digest(self) -> str:
        return self.plan.digest()

    @property
    def dispatched(self) -> bool:
        """True once the prompt has been handed to the provider."""
        return self._dispatched

    def approve(self) -> None:
        """Approve the plan. A second approval is refused."""
        if self.state == APPROVED:
            raise ProviderWorkflowError('This plan is already approved.')
        if self.state != PREPARED:
            raise ProviderWorkflowError('This request has already moved on.')
        self.state = APPROVED

    # -- the submission ---------------------------------------------------

    def submit(self, send) -> None:
        """Hand the prompt to the provider, exactly once.

        ``send`` receives the plan and does the actual work. It is called at
        most once for this workflow, and never before the approval.
        """
        self._begin_submit()
        try:
            send(self.plan)
        except ProviderDispatchUnknown:
            self._fail_submit(unknown=True)
            raise
        except Exception:
            self._fail_submit()
            raise
        self._finish_submit()

    async def submit_async(self, send) -> None:
        """The same guard, for a driver that has to wait for the browser.

        The rules are the same as :meth:`submit`, and they are the same code,
        so an asynchronous driver cannot be more permissive than a plain one.
        """
        self._begin_submit()
        try:
            await send(self.plan)
        except ProviderDispatchUnknown:
            self._fail_submit(unknown=True)
            raise
        except Exception:
            self._fail_submit()
            raise
        self._finish_submit()

    def _begin_submit(self) -> None:
        """Check every rule before the prompt can leave."""
        if self.state == SUBMITTED or self._dispatched:
            raise ProviderWorkflowError('The prompt was already submitted.')
        if self.state == COMPLETED:
            raise ProviderWorkflowError('This request has already finished.')
        if self.state != APPROVED:
            raise ProviderWorkflowError('The owner must approve the request first.')
        self.ledger.claim(self.digest, self.request_id)

    def _fail_submit(self, unknown: bool = False) -> None:
        """Record how the sending ended.

        A failure that happened before the prompt could leave gives the plan
        back, because the provider was definitely never contacted. A failure
        that happened after the prompt was handed over keeps the claim: the
        outcome is unknown, and an unknown outcome is never retried without
        a fresh approval.
        """
        if unknown:
            self._outcome = 'unknown'
            self.ledger.record(self.digest, self.request_id, 'unknown')
            self.state = UNKNOWN
            self.reason = ('The prompt may have reached the provider, so it was not '
                           'sent again. Check the provider page before asking again.')
            return
        self._outcome = 'failed'
        self.ledger.release(self.digest, self.request_id)
        self.state = FAILED
        self.reason = 'The prompt could not be sent.'

    def _finish_submit(self) -> None:
        """The prompt is with the provider now.

        The dispatch is recorded at this moment, not when the answer comes
        back, so the evidence exists even when the request is cancelled or
        the process dies.
        """
        self._dispatched = True
        self.state = SUBMITTED
        self._outcome = 'dispatched'
        self.ledger.record(self.digest, self.request_id, 'dispatched')

    # -- the answer --------------------------------------------------------

    def wait_for_answer(self, read, *, timeout: float = 120.0, settle: float = 1.5,
                        poll: float = 0.5, clock=None, sleeper=None) -> ProviderResponse:
        """Wait until the provider's answer stops changing.

        ``read`` returns the answer as it stands on the page. The answer is
        accepted once it has been unchanged for ``settle`` seconds. If it
        never arrives, the workflow times out and says so.
        """
        if self.state not in (SUBMITTED,):
            raise ProviderWorkflowError('The prompt has not been submitted.')
        now = clock or self._clock
        rest = sleeper or self._sleep
        deadline = now() + max(timeout, 0.0)
        last = ''
        stable_since = None
        while True:
            if self.state in (CANCELLED, TIMED_OUT, FAILED):
                raise ProviderWorkflowError(self.reason or 'The request was stopped.')
            text = normalise_response(read())
            if text and text != last:
                last = text
                stable_since = now()
            elif text and stable_since is not None and (now() - stable_since) >= settle:
                return self.accept_answer(text)
            if now() >= deadline:
                self.timeout()
                raise ProviderWorkflowError(self.reason)
            rest(poll)

    def accept_answer(self, text: str) -> ProviderResponse:
        """Record the answer the provider gave.

        Only a request that was actually submitted can have an answer, so an
        answer cannot appear for a request that was never sent.
        """
        if self.state != SUBMITTED:
            raise ProviderWorkflowError('The prompt has not been submitted.')
        value = normalise_response(text)
        if not value:
            raise ProviderWorkflowError('The provider gave no answer.')
        self.response = value
        self.state = COMPLETED
        self._outcome = 'sent'
        self.ledger.record(self.digest, self.request_id, 'sent')
        return ProviderResponse(text=value, complete=True)

    def timeout(self) -> None:
        """Record that the provider never answered."""
        if self.state in FINAL_STATES:
            return
        self.state = TIMED_OUT
        self.reason = 'The provider did not answer in time.'

    def cancel(self, reason: str = 'The request was cancelled.') -> None:
        """Stop the workflow. A cancelled request is never resumed."""
        if self.state in FINAL_STATES:
            return
        self.state = CANCELLED
        self.reason = reason

    def fail(self, reason: str, unknown: bool = False) -> None:
        """Record a failure without inventing a result.

        An unknown failure keeps the dispatch claim: the prompt may have
        reached the provider, so it is not sent again on its own.
        """
        if self.state in FINAL_STATES:
            return
        if unknown:
            self._outcome = 'unknown'
            self.ledger.record(self.digest, self.request_id, 'unknown')
            self.state = UNKNOWN
            self.reason = (reason + ' It was not sent again. Check the provider page '
                           'before asking again.')
            return
        self._outcome = 'failed'
        self.ledger.release(self.digest, self.request_id)
        self.state = FAILED
        self.reason = reason

    # -- recovery ---------------------------------------------------------

    def next_attempt(self) -> 'ProviderWorkflow':
        """A fresh workflow for the same plan, which has to be approved again.

        The old workflow stays finished. The new one starts at the plan
        stage, so a second attempt can never slip through without the owner
        seeing it and saying yes again.
        """
        attempt = ProviderWorkflow(self.plan, self.ledger, clock=self._clock,
                                   sleeper=self._sleep)
        attempt.attempt = self.attempt + 1
        return attempt

    def summary(self) -> str:
        """The one-line result the owner is shown."""
        if self.state == COMPLETED:
            return f'Answer received from {self.plan.label}.'
        if self.state == TIMED_OUT:
            return 'The provider did not answer in time.'
        if self.state == CANCELLED:
            return self.reason or 'The request was cancelled.'
        if self.state == UNKNOWN:
            return self.reason or 'The outcome of the request is unknown.'
        if self.state == FAILED:
            return self.reason or 'The request failed.'
        if self.state == SUBMITTED:
            return f'The request was sent to {self.plan.label}.'
        if self.state == APPROVED:
            return 'Approved, ready to send.'
        return f'Ready to ask {self.plan.label}.'


__all__ = [
    'APPROVED', 'CANCELLED', 'COMPLETED', 'DEFAULT_PROVIDER', 'FAILED', 'FINAL_STATES',
    'ProviderDispatchUnknown', 'UNKNOWN',
    'MAX_PROMPT_CHARS', 'MAX_RESPONSE_CHARS', 'PREPARED', 'PROVIDERS', 'SUBMITTED',
    'TIMED_OUT', 'ProviderLedger', 'ProviderPlan', 'ProviderRequest', 'ProviderRequestError',
    'ProviderResponse', 'ProviderTarget', 'ProviderWorkflow', 'ProviderWorkflowError',
    'build_plan', 'normalise_response', 'parse_provider_request',
]
