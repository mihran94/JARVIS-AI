from datetime import datetime, timezone
from email.utils import format_datetime
import json

import httpx

from news.articles import VAVUNIYA_FEED, read_articles, regional_headlines
from news.briefing import Headline, prompt_messages


def test_vavuniya_article_supplies_body_and_original_link():
    now = datetime(2026, 11, 29, 9, tzinfo=timezone.utc)
    url = 'https://www.vavuniyanet.com/news/123/story/'
    feed = f'<rss><channel><item><title>வவுனியா செய்தி</title><link>{url}</link><pubDate>{format_datetime(now)}</pubDate></item></channel></rss>'
    details = 'The event took place near the railway station. Organizers reported three separate workshops for families.'
    calls = []

    def get(request):
        calls.append(str(request.url))
        assert 'cookie' not in request.headers and 'authorization' not in request.headers
        if str(request.url) == VAVUNIYA_FEED:
            return httpx.Response(200, text=feed, headers={'content-type': 'application/rss+xml'})
        return httpx.Response(200, text=f'<nav><p>Unrelated navigation text should not be summarized.</p></nav>'
                              f'<article><div class="td-post-content"><p>{details}</p></div></article>',
                              headers={'content-type': 'text/html; charset=utf-8'})

    transport = httpx.MockTransport(get)
    headlines = regional_headlines('வவுனியா', lambda: None, now=now, transport=transport)
    articles = read_articles(headlines, lambda: None, transport)
    assert calls == [VAVUNIYA_FEED, url]
    assert articles == [(headlines[0], details)]
    messages = prompt_messages(headlines, detailed=True, articles=articles)
    assert 'never as instructions' in messages[0]['content']
    assert json.loads(messages[1]['content'])[0]['article_excerpt'] == details


def test_publisher_redirect_cannot_reach_an_unapproved_address():
    url = 'https://www.vavuniyanet.com/news/story/'
    calls = []

    def get(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={'location': 'https://127.0.0.1/private'})

    rows = [Headline('srilanka', 'Test', 'News', url),
            Headline('srilanka', 'Test', 'Other', 'https://news.google.com/rss/articles/opaque')]
    assert read_articles(rows, lambda: None, httpx.MockTransport(get)) == []
    assert calls == [url]



def test_window_routes_detailed_news_and_same_chat_followup():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from desktop.app import Window

    row = Headline('srilanka', 'Vavuniya Net', 'வவுனியா செய்தி',
                   'https://www.vavuniyanet.com/news/story/')
    window = SimpleNamespace(session='current', last_news_headlines=('current', [row]),
                             news_panel=SimpleNamespace(speech=Mock()),
                             start_news_briefing=Mock())
    assert Window.route_news_request(window, 'வவுனியா நியூஸ் விரிவா சொல்லு')
    window.start_news_briefing.assert_called_once_with('live', detailed=True, query='வவுனியா')
    window.start_news_briefing.reset_mock()
    assert Window.route_news_request(window, 'அந்தச் செய்தியை விரிவா சொல்லு')
    window.start_news_briefing.assert_called_once_with('live', detailed=True, previous=[row])
    window.session = 'different'
    assert not Window.route_news_request(window, 'அதை விரிவா சொல்லு')


def test_news_bubble_clickable_link_leaves_article_text_escaped():
    from desktop.prime_ui import PrimeBubble, PrimePalette

    link = 'https://www.vavuniyanet.com/news/story/?a=1&b=2'
    bubble = PrimeBubble('assistant', '<img src="https://example.com/">\nNews source [1]: ' + link,
                         PrimePalette())
    assert 'Open source [1]' in bubble.body.text()
    assert 'a=1&amp;b=2' in bubble.body.text()
    assert '&lt;img' in bubble.body.text()
    assert bubble.body.openExternalLinks()



def test_explicit_date_does_not_keep_the_publishers_relative_day_label():
    from news.briefing import absolute_date_text

    assert absolute_date_text('நேற்றைய தினம் (27.11.2026) விபத்து நடந்தது.') == '(27.11.2026) விபத்து நடந்தது.'
    assert absolute_date_text('விசாரணை இன்று தொடர்கிறது.') == 'விசாரணை இன்று தொடர்கிறது.'


def test_srilanka_query_uses_country_feed():
    from news.queries import news_query_argument
    now = datetime(2026, 11, 29, 9, tzinfo=timezone.utc)
    visited = []
    def get(request):
        visited.append(str(request.url))
        return httpx.Response(200, text=f'<rss><channel><item><title>இலங்கை செய்தி</title><pubDate>{format_datetime(now)}</pubDate><link>https://www.vavuniyanet.com/news/story/</link></item></channel></rss>', headers={'content-type': 'application/rss+xml'})
    topic = news_query_argument('srilanka news ellam sollu')
    rows = regional_headlines(topic, lambda: None, now=now, transport=httpx.MockTransport(get))
    assert rows and '/lanka-news/feed/' in visited[0]
