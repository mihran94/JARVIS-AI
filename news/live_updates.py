"""Bounded public-feed checks and deduplication for important news updates."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
from time import monotonic
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

import httpx

from news.briefing import FEEDS, MAX_FEED_BYTES, parse_feed

LIVE_FEEDS = {
    'srilanka': FEEDS['srilanka'],
    'tamil': ('BBC Tamil', 'https://feeds.bbci.co.uk/tamil/rss.xml'),
    'economy': ('BBC Business', 'https://feeds.bbci.co.uk/news/business/rss.xml'),
    'forex': ('FXStreet', 'https://www.fxstreet.com/rss/news'),
}
MARKET_WORDS = ('gold', 'xau', 'dollar', 'usd', 'eur', 'gbp', 'yen', 'jpy', 'aud', 'cad',
                'chf', 'nzd', 'federal reserve', 'fed ', 'inflation', 'interest rate',
                'central bank', 'oil', 'tariff', 'economy', 'economic', 'recession')
ECONOMY_WORDS = MARKET_WORDS + ('budget', 'tax', 'trade', 'jobs', 'unemployment', 'gdp')


def important(item):
    title = item.title.casefold()
    if item.region == 'srilanka':
        return True  # Top regional headlines; the feed is already bounded.
    if item.region == 'tamil':
        return any(word in title for word in ('இலங்கை', 'ஈழ', 'sri lanka'))
    words = MARKET_WORDS if item.region == 'forex' else ECONOMY_WORDS
    return any(word in title for word in words)


def fresh(item, now):
    try:
        published = parsedate_to_datetime(item.published)
        if published.tzinfo is None:
            return False
        return timedelta(minutes=-5) <= now - published <= timedelta(hours=48)
    except (TypeError, ValueError, OverflowError):
        return False


def fingerprint(item):
    value = item.url or (item.publisher + '\n' + item.title)
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def changed_headlines(items, seen):
    seen = [value for value in seen[-200:] if isinstance(value, str)] if isinstance(seen, list) else []
    known = set(seen)
    groups = {}
    candidates = set()
    for item in items:
        ident = fingerprint(item)
        if important(item) and ident not in known and ident not in candidates:
            groups.setdefault(item.region, []).append(item)
            candidates.add(ident)
    selected = []
    while any(groups.values()) and len(selected) < 6:
        for rows in groups.values():
            if rows and len(selected) < 6:
                selected.append(rows.pop(0))
    # Unannounced rows must remain eligible next time; one busy regional feed
    # must not crowd out Forex or silently consume all of its fingerprints.
    remembered = list(dict.fromkeys(seen + [fingerprint(item) for item in selected]))[-200:]
    return selected, remembered


def fetch_updates(region, check, transport=None, *, now=None):
    now = now or datetime.now(timezone.utc)
    requested = tuple(LIVE_FEEDS) if region == 'live' else (region,)
    found, missing = [], []
    with httpx.Client(timeout=httpx.Timeout(6, connect=4), follow_redirects=False,
                      trust_env=False, transport=transport) as client:
        for topic in requested:
            check()
            publisher, url = LIVE_FEEDS[topic]
            try:
                deadline = monotonic() + 8
                with client.stream('GET', url, headers={'User-Agent': 'JARVIS AI News Briefing'}) as response:
                    response.raise_for_status()
                    body = bytearray()
                    for block in response.iter_bytes():
                        check()
                        body.extend(block)
                        if len(body) > MAX_FEED_BYTES or monotonic() > deadline:
                            raise ValueError('Feed exceeds its download budget.')
                rows = parse_feed(bytes(body), topic, publisher, limit=30)
                current = [item for item in rows if fresh(item, now)]
                if not current:
                    missing.append(topic)
                found.extend([item for item in current if important(item)][:3])
            except (httpx.HTTPError, ValueError, ET.ParseError):
                missing.append(topic)
    check()
    return found, missing


def search_headlines(query, check, transport=None, *, now=None):
    """Public Tamil news RSS search; no key, files, history or private context."""
    query = ' '.join(query.split())[:160]
    if not query:
        return fetch_updates('live', check, transport, now=now)
    url = 'https://news.google.com/rss/search?' + urlencode({
        'q': query + ' when:2d', 'hl': 'ta', 'gl': 'IN', 'ceid': 'IN:ta'})
    now = now or datetime.now(timezone.utc)
    check()
    try:
        with httpx.Client(timeout=httpx.Timeout(6, connect=4), follow_redirects=False,
                          trust_env=False, transport=transport) as client:
            deadline = monotonic() + 8
            with client.stream('GET', url, headers={'User-Agent': 'JARVIS AI News Briefing'}) as response:
                response.raise_for_status()
                body = bytearray()
                for block in response.iter_bytes():
                    check()
                    body.extend(block)
                    if len(body) > MAX_FEED_BYTES or monotonic() > deadline:
                        raise ValueError('Feed exceeds its download budget.')
        rows = parse_feed(bytes(body), 'srilanka', 'Google News', limit=30)
        check()
        return [item for item in rows if fresh(item, now)][:5], []
    except (httpx.HTTPError, ValueError, ET.ParseError):
        return [], ['srilanka']
