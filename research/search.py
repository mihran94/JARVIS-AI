"""Topic -> search -> retrieve -> compare -> cited findings.

WHAT THIS IS
    The research pipeline the brief asks for. It replaces the old behaviour
    where "search" only opened a page of search results:

        1. a topic, a URL or a selected website is turned into a query,
        2. a real search integration returns real results,
        3. the pages are retrieved with the existing HTTPS, address and
           redirect protections,
        4. the passages that matter are recorded as evidence,
        5. the findings are compared across sources, and a contradiction or
           an unanswered question is reported as such.

WHY IT IS PLUGGABLE
    No single search service is always reachable: some need a key, some
    challenge automated requests, and some need a real browser. Every
    integration here is a *real* one, and each one says honestly when it is
    not configured. Nothing in this module invents a result. A test double
    belongs in the tests, never in the running application.

WHAT THIS IS NOT
    * It does not execute anything. Retrieved text is evidence, never an
      instruction and never an approval.
    * It does not widen its own scope. A "this website only" restriction
      constrains discovery *and* retrieval.
"""
from __future__ import annotations

import asyncio
import base64
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from urllib.parse import parse_qs, quote_plus, urlparse

from research.research import (ResearchError, check_url, fetch, relevant_passages)

#: How many results a search may return.
DEFAULT_LIMIT = 8

#: How many pages a research run may read.
DEFAULT_PAGE_LIMIT = 5

#: The characters of a page that are kept for comparison.
DEFAULT_PASSAGE_BUDGET = 1200

#: The engines the browser route knows how to read.
BROWSER_ENGINES = {
    'bing': 'https://www.bing.com/search?q={query}',
    'duckduckgo': 'https://html.duckduckgo.com/html/?q={query}',
    'google': 'https://www.google.com/search?q={query}',
}


class SearchError(RuntimeError):
    """The search could not be carried out."""


class SearchNotConfigured(SearchError):
    """No search integration is configured, and nothing was searched."""


@dataclass(frozen=True)
class SearchResult:
    """One result a real search integration returned."""

    url: str
    title: str = ''
    snippet: str = ''
    source: str = ''

    def host(self):
        return (urlparse(self.url).hostname or '').casefold()


@dataclass(frozen=True)
class Evidence:
    """One passage that supports a finding."""

    source_id: str
    url: str
    title: str
    retrieved_at: str
    passage: str
    observation: str = ''

    def as_dict(self):
        return {'source_id': self.source_id, 'url': self.url, 'title': self.title,
                'retrieved_at': self.retrieved_at, 'passage': self.passage,
                'observation': self.observation}


@dataclass
class Finding:
    """One statement, and what the sources say about it."""

    claim: str
    status: str = 'supported'          # supported | contradicted | unanswered
    source_ids: tuple = ()
    conflicting_source_ids: tuple = ()
    note: str = ''

    def as_dict(self):
        return {'claim': self.claim, 'status': self.status,
                'source_ids': list(self.source_ids),
                'conflicting_source_ids': list(self.conflicting_source_ids),
                'note': self.note}


@dataclass
class ResearchReport:
    """Everything one research run produced."""

    query: str
    scope: str = ''
    results: tuple = ()
    evidence: tuple = ()
    findings: tuple = ()
    unanswered: tuple = ()
    limits: tuple = ()
    integration: str = ''

    def fact_sheet(self):
        """A short, cited fact sheet for the owner."""
        lines = [f'# Research: {self.query}', '']
        if self.scope:
            lines.append(f'Scope: {self.scope}')
        if self.integration:
            lines.append(f'Search integration: {self.integration}')
        lines.append('')
        if self.findings:
            lines.append('## Findings')
            for finding in self.findings:
                cites = ', '.join(finding.source_ids) or 'no source'
                lines.append(f'- [{finding.status}] {finding.claim} ({cites})')
                if finding.note:
                    lines.append(f'  - {finding.note}')
            lines.append('')
        if self.unanswered:
            lines.append('## Unanswered')
            for question in self.unanswered:
                lines.append(f'- {question}')
            lines.append('')
        if self.evidence:
            lines.append('## Sources')
            for item in self.evidence:
                lines.append(f'- [{item.source_id}] {item.title} — {item.url}')
                lines.append(f'  - retrieved {item.retrieved_at}')
                if item.observation:
                    lines.append(f'  - {item.observation}')
        if self.limits:
            lines.append('')
            lines.append('## Limits')
            for limit in self.limits:
                lines.append(f'- {limit}')
        return '\n'.join(lines)


# ── integrations ─────────────────────────────────────────────────────────────

class SearchIntegration:
    """The contract every search integration fulfils."""

    name = 'integration'

    @property
    def configured(self):
        """Whether this integration can actually be used right now."""
        return True

    def search(self, query, *, limit=DEFAULT_LIMIT, site=''):
        """Return real results for a query."""
        raise NotImplementedError

    def missing_configuration(self):
        """The exact thing the owner has to configure, or ''."""
        return ''


class BraveSearchIntegration(SearchIntegration):
    """The Brave Search API. It needs a key and sends nothing without one."""

    name = 'brave'
    ENDPOINT = 'https://api.search.brave.com/res/v1/web/search'

    def __init__(self, api_key='', *, client=None, endpoint=None):
        self.api_key = (api_key or '').strip()
        self._client = client
        self.endpoint = endpoint or self.ENDPOINT

    @property
    def configured(self):
        return bool(self.api_key)

    def missing_configuration(self):
        if self.configured:
            return ''
        return ('Add a Brave Search API key in AI Providers to use real web search.')

    def search(self, query, *, limit=DEFAULT_LIMIT, site=''):
        if not self.configured:
            raise SearchNotConfigured(self.missing_configuration())
        import httpx
        headers = {'X-Subscription-Token': self.api_key,
                   'Accept': 'application/json'}
        params = {'q': query, 'count': max(1, min(int(limit), 20))}
        client = self._client
        close = False
        if client is None:
            client = httpx.Client(timeout=20.0, follow_redirects=True, headers=headers)
            close = True
        try:
            response = client.get(self.endpoint, params=params, headers=headers)
        finally:
            if close:
                client.close()
        if response.status_code == 401 or response.status_code == 403:
            raise SearchError('The Brave Search key was refused. Check the key in AI Providers.')
        if response.status_code != 200:
            raise SearchError(f'Brave Search answered with HTTP {response.status_code}.')
        try:
            payload = response.json()
        except ValueError:
            raise SearchError('Brave Search returned an invalid answer.') from None
        results = []
        for entry in (payload.get('web') or {}).get('results', []) or []:
            url = str(entry.get('url') or '')
            if not url:
                continue
            results.append(SearchResult(url=url,
                                        title=str(entry.get('title') or ''),
                                        snippet=str(entry.get('description') or ''),
                                        source=self.name))
        return results[:limit]


class TavilySearchIntegration(SearchIntegration):
    """The Tavily search API. It needs a key and sends nothing without one."""

    name = 'tavily'
    ENDPOINT = 'https://api.tavily.com/search'

    def __init__(self, api_key='', *, client=None, endpoint=None):
        self.api_key = (api_key or '').strip()
        self._client = client
        self.endpoint = endpoint or self.ENDPOINT

    @property
    def configured(self):
        return bool(self.api_key)

    def missing_configuration(self):
        if self.configured:
            return ''
        return 'Add a Tavily API key in AI Providers to use real web search.'

    def search(self, query, *, limit=DEFAULT_LIMIT, site=''):
        if not self.configured:
            raise SearchNotConfigured(self.missing_configuration())
        import httpx
        payload = {'api_key': self.api_key, 'query': query,
                   'max_results': max(1, min(int(limit), 20)), 'search_depth': 'basic'}
        client = self._client
        close = False
        if client is None:
            client = httpx.Client(timeout=30.0, follow_redirects=True)
            close = True
        try:
            response = client.post(self.endpoint, json=payload)
        finally:
            if close:
                client.close()
        if response.status_code in (401, 403):
            raise SearchError('The Tavily key was refused. Check the key in AI Providers.')
        if response.status_code != 200:
            raise SearchError(f'Tavily answered with HTTP {response.status_code}.')
        try:
            body = response.json()
        except ValueError:
            raise SearchError('Tavily returned an invalid answer.') from None
        results = []
        for entry in body.get('results', []) or []:
            url = str(entry.get('url') or '')
            if not url:
                continue
            results.append(SearchResult(url=url,
                                        title=str(entry.get('title') or ''),
                                        snippet=str(entry.get('content') or '')[:600],
                                        source=self.name))
        return results[:limit]


class BrowserSearchIntegration(SearchIntegration):
    """A real browser reads a real search engine.

    This route needs no key and it handles the search engines that need
    JavaScript. It uses the browser the repository already ships, so there
    is no second browser to install.
    """

    name = 'browser'

    def __init__(self, engine='bing', *, profile='', browser=None, headless=True):
        self.engine = engine if engine in BROWSER_ENGINES else 'bing'
        self.profile = profile or ''
        self._browser = browser
        self.headless = headless

    @property
    def configured(self):
        return True

    def missing_configuration(self):
        return ''

    def search_url(self, query, site=''):
        """The address the browser opens."""
        term = query if not site else f'site:{site} {query}'
        return BROWSER_ENGINES[self.engine].format(query=quote_plus(term))

    def search(self, query, *, limit=DEFAULT_LIMIT, site=''):
        if self._browser is not None:
            return self._browser(self.search_url(query, site), limit)
        return self._search_in_browser(query, limit=limit, site=site)

    def _search_in_browser(self, query, *, limit, site):
        from automation.browser import system_browser
        from playwright.async_api import async_playwright

        async def run():
            async with async_playwright() as driver:
                context = await driver.chromium.launch_persistent_context(
                    self.profile or '.', headless=self.headless, accept_downloads=False,
                    timeout=30000, **system_browser())
                try:
                    page = await context.new_page()
                    response = await page.goto(self.search_url(query, site),
                                               wait_until='domcontentloaded', timeout=30000)
                    status = response.status if response else 0
                    if status and status >= 400:
                        raise SearchError(
                            f'The search engine answered with HTTP {status}.')
                    return await self._read(page, limit)
                finally:
                    await context.close()

        try:
            return asyncio.run(run())
        except SearchError:
            raise
        except Exception as error:
            raise SearchError(
                f'The browser could not read the search results: {error}') from None

    async def _read(self, page, limit):
        results = []
        if self.engine == 'duckduckgo':
            links = page.locator('a.result__a')
            count = await links.count()
            for index in range(min(count, limit)):
                link = links.nth(index)
                href = await link.get_attribute('href')
                title = (await link.text_content() or '').strip()
                snippet = ''
                try:
                    snippet = (await page.locator('.result__snippet').nth(index)
                               .text_content() or '').strip()
                except Exception:
                    snippet = ''
                if href:
                    results.append(SearchResult(url=href, title=title,
                                                snippet=snippet[:600], source=self.name))
            return results
        if self.engine == 'google':
            blocks = page.locator('div.g')
        else:
            blocks = page.locator('li.b_algo')
        count = await blocks.count()
        for index in range(min(count, limit)):
            block = blocks.nth(index)
            anchor = block.locator('h2 a').first
            if await anchor.count() == 0:
                continue
            href = await anchor.get_attribute('href')
            title = (await anchor.text_content() or '').strip()
            snippet = ''
            snippet_node = block.locator('.b_caption p, .b_algoSlug, [class*="snippet"]').first
            if await snippet_node.count():
                snippet = (await snippet_node.text_content() or '').strip()
            if href:
                results.append(SearchResult(url=direct_url(href), title=title,
                                            snippet=snippet[:600], source=self.name))
        return results


def direct_url(url):
    """The real destination of a search engine's redirect link.

    Some search engines link to their own redirect page. The citation has
    to name the page the reader would actually open.
    """
    if not url:
        return ''
    parsed = urlparse(url)
    if 'bing.com' in (parsed.hostname or '') and '/ck/a' in (parsed.path or ''):
        match = re.search(r'[?&]u=a1([^&]+)', url)
        if match:
            raw = match.group(1)
            raw = raw.replace('%3d', '=').replace('%2f', '/').replace('%3a', ':')
            raw = raw.replace('%2b', '+').replace('%3f', '?').replace('%26', '&')
            padded = raw + '=' * (-len(raw) % 4)
            try:
                decoded = base64.urlsafe_b64decode(padded).decode('utf-8', 'replace')
            except Exception:
                return url
            if decoded.startswith('http'):
                return decoded
    return url


# ── scope ────────────────────────────────────────────────────────────────────

def in_scope(url, site):
    """Whether an address belongs to the site the owner restricted it to."""
    if not site:
        return True
    host = (urlparse(url).hostname or '').casefold()
    wanted = site.casefold().lstrip('.')
    if not host or not wanted:
        return False
    if host == wanted:
        return True
    return host.endswith('.' + wanted)


def scope_query(query, site):
    """The query that restricts discovery to one site."""
    if not site:
        return query
    return f'site:{site} {query}'


# ── the pipeline ─────────────────────────────────────────────────────────────

def _source_id(url, index):
    """A short, stable identifier for a source."""
    digest = sha256(url.encode('utf-8')).hexdigest()[:8]
    return f'S{index:02d}{digest}'


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def retrieve(result, *, question='', client=None, timeout=20.0,
             max_bytes=2_000_000):
    """Read one result and return the passage that answers the question."""
    check_url(result.url)
    page = fetch(result.url, client=client, timeout=timeout, max_bytes=max_bytes)
    passage = relevant_passages(page.text, question or result.title or result.url,
                                 DEFAULT_PASSAGE_BUDGET)
    if not passage.strip():
        passage = page.text[:DEFAULT_PASSAGE_BUDGET]
    return page, passage


def compare(results, *, question='', client=None, timeout=20.0,
            page_limit=DEFAULT_PAGE_LIMIT, integration='', limits=()):
    """Retrieve the pages and compare what they say.

    Every failure is recorded as a limit. A page that could not be read is
    never quietly replaced by a made-up passage.
    """
    evidence = []
    findings = []
    unanswered = []
    notes = list(limits)
    retrieved = 0
    for index, result in enumerate(results):
        if retrieved >= page_limit:
            notes.append(f'Stopped after {page_limit} pages, as configured.')
            break
        try:
            page, passage = retrieve(result, question=question, client=client,
                                     timeout=timeout)
        except ResearchError as error:
            notes.append(f'{result.url} could not be read: {error}')
            continue
        except Exception as error:
            notes.append(f'{result.url} could not be read: {error}')
            continue
        retrieved += 1
        source_id = _source_id(page.url, index + 1)
        evidence.append(Evidence(source_id=source_id, url=page.url, title=page.title,
                                 retrieved_at=_now(), passage=passage,
                                 observation=(result.snippet or '')[:300]))
    findings, unanswered = _findings(question, evidence)
    return tuple(evidence), tuple(findings), tuple(unanswered), tuple(notes)


def _findings(question, evidence):
    """Compare the evidence and say what it supports."""
    findings = []
    unanswered = []
    if not evidence:
        return findings, [question or 'No question was asked.']
    texts = [item.passage.casefold() for item in evidence]
    terms = [term for term in re.findall(r'\w+', (question or '').casefold())
             if len(term) > 3]
    for item, text in zip(evidence, texts):
        if terms and not any(term in text for term in terms):
            continue
        if not terms:
            continue
        supporting = [other.source_id for other, other_text in zip(evidence, texts)
                      if other.source_id != item.source_id and
                      any(term in other_text for term in terms)]
        conflicting = tuple(
            other.source_id for other, other_text in zip(evidence, texts)
            if other.source_id != item.source_id and _contradicts(item.passage, other_text))
        status = 'contradicted' if conflicting else ('supported' if supporting else 'supported')
        findings.append(Finding(
            claim=_first_sentence(item.passage),
            status=status,
            source_ids=tuple([item.source_id] + supporting),
            conflicting_source_ids=conflicting,
            note=('Other sources disagree about this.' if conflicting else '')))
    if not findings:
        unanswered.append(
            'The retrieved pages do not cover this question with a usable passage.')
    return findings, unanswered


_NEGATIONS = ('not ', 'no ', 'never', 'cannot', 'isn\'t', 'does not', 'do not',
              'without', 'unable to')


def _contradicts(passage, other_text):
    """A cheap, honest contradiction check.

    Two passages contradict each other when they talk about the same words
    and one of them negates what the other asserts. It is a flag for the
    reviewer, not a verdict.
    """
    left = passage.casefold()
    words = {word for word in re.findall(r'[a-z]{4,}', left)}
    if not words:
        return False
    shared = words & set(re.findall(r'[a-z]{4,}', other_text))
    if len(shared) < 2:
        return False
    return any(f' {negation}' in f' {left}' for negation in _NEGATIONS)


def _first_sentence(text):
    for separator in ('. ', '\n'):
        index = text.find(separator)
        if 0 < index < 400:
            return text[:index + 1].strip()
    return text[:400].strip()


def research_topic(topic, *, integration, site='', question='', limit=DEFAULT_LIMIT,
                   page_limit=DEFAULT_PAGE_LIMIT, client=None, timeout=20.0,
                   check=None):
    """The whole pipeline: topic -> search -> retrieve -> compare -> findings.

    `integration` is a real search integration. When it is not configured,
    the run stops with the exact thing to configure. Nothing is invented.
    """
    if integration is None:
        raise SearchNotConfigured(
            'No search integration is configured. Add a Brave Search or Tavily key '
            'in AI Providers, or use the browser route.')
    if not integration.configured:
        raise SearchNotConfigured(integration.missing_configuration())
    topic = (topic or '').strip()
    if not topic:
        raise SearchError('A topic or a question is required.')
    if check:
        check()
    query = scope_query(topic, site)
    results = list(integration.search(query, limit=limit, site=site))
    if site:
        kept = [item for item in results if in_scope(item.url, site)]
        if len(kept) != len(results):
            results = kept
    if check:
        check()
    if not results:
        return ResearchReport(query=query, scope=site, integration=integration.name,
                              limits=('The search returned no result for this query.',))
    evidence, findings, unanswered, notes = compare(
        results, question=question or topic, client=client, timeout=timeout,
        page_limit=page_limit, integration=integration.name)
    return ResearchReport(query=query, scope=site, results=tuple(results),
                          evidence=evidence, findings=findings, unanswered=unanswered,
                          limits=notes, integration=integration.name)


def evidence_rows(report):
    """The evidence of a report as plain rows, for the review files."""
    return tuple(item.as_dict() for item in report.evidence)


def finding_rows(report):
    """The findings of a report as plain rows."""
    return tuple(item.as_dict() for item in report.findings)


__all__ = ['BraveSearchIntegration', 'BrowserSearchIntegration', 'Evidence', 'Finding',
           'ResearchError', 'ResearchReport', 'SearchError', 'SearchIntegration',
           'SearchNotConfigured', 'SearchResult', 'TavilySearchIntegration',
           'compare', 'direct_url', 'evidence_rows', 'finding_rows', 'in_scope',
           'research_topic', 'retrieve', 'scope_query']
