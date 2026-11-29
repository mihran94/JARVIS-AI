"""Read public publisher pages for explicitly requested news details."""
from dataclasses import replace
from html.parser import HTMLParser
from time import monotonic
from urllib.parse import urljoin, urlsplit

import httpx

from news.briefing import MAX_FEED_BYTES, parse_feed, safe_link
from news.live_updates import fresh

VAVUNIYA_FEED = 'https://www.vavuniyanet.com/news/category/news/vavuniya-news/feed/'
PUBLISHERS = {
    'athirady.com', 'bbci.co.uk', 'bbc.co.uk', 'bbc.com', 'economynext.com',
    'franceinfo.fr', 'fxstreet.com', 'pathivu.com', 'tamilwin.com',
    'vavuniyanet.com', 'virakesari.lk', 'yarl.com',
}
VOID_TAGS = set('area base br col embed hr img input link meta param source track wbr'.split())
SKIP_TAGS = {'aside', 'footer', 'header', 'nav', 'script', 'style', 'noscript', 'form', 'template'}
BODY_CLASSES = {'entry-content', 'td-post-content', 'article-body', 'post-content', 'story-body'}


def publisher_url(url):
    if not safe_link(url) or '\\' in url or any(ord(char) < 32 for char in url):
        return False
    parts = urlsplit(url)
    return (parts.netloc.lower() in PUBLISHERS | {'www.' + host for host in PUBLISHERS}
            and parts.path not in ('', '/'))


def public_fetch(url, check, transport, *, media, limit):
    deadline = monotonic() + 8
    with httpx.Client(timeout=httpx.Timeout(5, connect=3), follow_redirects=False,
                      trust_env=False, transport=transport) as client:
        for _ in range(3):
            check()
            if not publisher_url(url) or monotonic() > deadline:
                break
            client.cookies.clear()
            with client.stream('GET', url, headers={'User-Agent': 'JARVIS M News Reader',
                                                    'Accept': media}) as response:
                if response.is_redirect and response.headers.get('location'):
                    target = urljoin(url, response.headers['location'])
                    if (not publisher_url(target) or urlsplit(target).hostname.removeprefix('www.')
                            != urlsplit(url).hostname.removeprefix('www.')):
                        break
                    url = target
                    continue
                response.raise_for_status()
                content_type = response.headers.get('content-type', '').split(';', 1)[0].lower()
                if content_type not in media.split(', '):
                    break
                body = bytearray()
                for block in response.iter_bytes(chunk_size=16384):
                    check()
                    body.extend(block)
                    if len(body) > limit or monotonic() > deadline:
                        raise ValueError('News source exceeded its download budget.')
                return url, bytes(body), response.encoding
    raise ValueError('Publisher page unavailable.')


class ArticleParagraphs(HTMLParser):
    """Collect paragraphs from semantic article or named story-body containers."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.parts = []
        self.paragraphs = []
        self.preferred = []

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            if tag == 'br' and self.parts:
                self.parts.append(' ')
            return
        if len(self.stack) >= 128:
            raise ValueError('Publisher HTML is too deeply nested.')
        attrs = dict(attrs)
        body = (attrs.get('itemprop') == 'articleBody'
                or bool(BODY_CLASSES.intersection((attrs.get('class') or '').split())))
        self.stack.append((tag, body, tag in SKIP_TAGS or 'hidden' in attrs))
        if tag == 'p':
            self.parts = []

    def handle_startendtag(self, tag, attrs):
        if tag in VOID_TAGS:
            self.handle_starttag(tag, attrs)

    def handle_data(self, data):
        if any(tag == 'p' for tag, _, _ in self.stack) and not any(hidden for _, _, hidden in self.stack):
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == 'p' and any(name == 'p' for name, _, _ in self.stack):
            line = ' '.join(''.join(self.parts).split())
            if len(line) >= 30 and not any(hidden for _, _, hidden in self.stack):
                if any(body for _, body, _ in self.stack):
                    self.preferred.append(line)
                elif any(name == 'article' for name, _, _ in self.stack):
                    self.paragraphs.append(line)
            self.parts = []
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def text(self):
        paragraphs = list(dict.fromkeys(self.preferred or self.paragraphs))
        text = '\n\n'.join(paragraphs)
        return text[:4800] if len(text) >= 100 else ''


def regional_headlines(query, check, *, now, transport=None):
    topic = query.casefold().strip()
    if topic in {'இலங்கை', 'sri lanka', 'srilanka', 'sri lanka tamil', 'இலங்கை தமிழ்'}:
        feed = 'https://www.vavuniyanet.com/news/category/news/lanka-news/feed/'
    elif topic in {'வவுனியா', 'வவுனியாவில்', 'vavuniya'}:
        feed = VAVUNIYA_FEED
    else:
        return []
    try:
        _, body, _ = public_fetch(feed, check, transport,
                                  media='application/rss+xml, application/xml, text/xml',
                                  limit=MAX_FEED_BYTES)
        return [row for row in parse_feed(body, 'srilanka', 'Vavuniya Net', limit=12)
                if fresh(row, now) and publisher_url(row.url)][:3]
    except (httpx.HTTPError, ValueError, SyntaxError):
        return []


def read_articles(headlines, check, transport=None):
    """Read the first usable publisher page, trying at most two candidates."""
    articles = []
    attempted = set()
    for row in headlines:
        if len(attempted) == 2:
            break
        if not publisher_url(row.url) or row.url in attempted:
            continue
        attempted.add(row.url)
        try:
            url, body, encoding = public_fetch(row.url, check, transport,
                                               media='text/html, application/xhtml+xml',
                                               limit=1_500_000)
            parser = ArticleParagraphs()
            parser.feed(body.decode(encoding or 'utf-8', errors='replace'))
            parser.close()
            excerpt = parser.text()
            if excerpt:
                articles.append((replace(row, url=url), excerpt))
                break
        except (httpx.HTTPError, ValueError, LookupError):
            continue
    check()
    return articles
