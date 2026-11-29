from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import json

import httpx

from news.briefing import Headline, prompt_messages
from news.live_updates import changed_headlines, fetch_updates, fingerprint, fresh
from news.queries import news_query_argument


def test_current_important_feeds_exclude_old_or_unrelated_stories_and_keep_source_dates():
    now = datetime(2026, 11, 29, 9, tzinfo=timezone.utc)
    date = format_datetime(now - timedelta(minutes=15))
    old = format_datetime(now - timedelta(days=5))
    body = f'''<rss><channel>
    <item><title>Gold and US Dollar react to interest rates</title><pubDate>{date}</pubDate>
      <description>Source summary &amp; uncertainty.</description><link>https://example.com/new</link></item>
    <item><title>Gold old story</title><pubDate>{old}</pubDate></item>
    <item><title>Football results</title><pubDate>{date}</pubDate></item>
    </channel></rss>'''.encode()
    visited = []
    def respond(request):
        visited.append(str(request.url))
        return httpx.Response(200, content=body)
    rows, missing = fetch_updates('forex', lambda: None, httpx.MockTransport(respond), now=now)
    assert len(visited) == 1 and not missing
    assert len(rows) == 1
    assert rows[0].publisher == 'FXStreet'
    assert rows[0].published == date
    assert rows[0].description == 'Source summary & uncertainty.'
    first, seen = changed_headlines(rows, [])
    second, remembered = changed_headlines(rows, seen)
    assert first == rows and second == [] and remembered == seen
    assert fingerprint(rows[0]) in seen
    assert len(changed_headlines(rows, [str(i) for i in range(300)])[1]) == 200
    assert not fresh(Headline('forex', 'test', 'Gold', '', ''), now)


def test_news_check_failure_is_explicit_and_detailed_prompt_cannot_invent_source_content():
    rows, missing = fetch_updates('live', lambda: None,
                                 httpx.MockTransport(lambda _: httpx.Response(503)))
    assert rows == [] and set(missing) == {'srilanka', 'tamil', 'forex', 'economy'}
    prompt = prompt_messages([Headline('forex', 'test', 'Gold headline', '', description='Known detail')],
                             detailed=True)
    assert 'never invent article content' in prompt[0]['content']
    assert 'live quote' in prompt[0]['content']
    assert json.loads(prompt[1]['content'])[0]['summary'] == 'Known detail'


def test_spoken_news_query_preserves_tamil_combining_letters_and_avoids_ui_commands():
    assert news_query_argument('வவுனியா நியூஸ் சொல்லு') == 'வவுனியா'
    assert news_query_argument('Vavuniya news sollu') == 'Vavuniya'
    assert news_query_argument('நியூஸ் சொல்லு') == ''
    assert news_query_argument('open news panel') is None
    assert news_query_argument('ஒரு quick break எடுக்கலாமா?') is None
    assert news_query_argument('update pannu add Vavuniya news search') is None
    assert news_query_argument('news வேண்டாம்') is None
    assert news_query_argument('stop news updates') is None
    assert news_query_argument('“Vavuniya news sollu”') is None
    assert news_query_argument('Sri Lanka no-confidence vote news') == 'Sri Lanka no-confidence vote'


def test_topic_search_sends_only_the_public_query_and_keeps_attribution():
    from news.live_updates import search_headlines
    now = datetime(2026, 11, 29, 9, tzinfo=timezone.utc)
    date = format_datetime(now)
    body = f'<rss><channel><item><title>Regional headline</title><pubDate>{date}</pubDate><source>Local publisher</source><link>https://example.com/story</link></item></channel></rss>'
    def respond(request):
        assert request.url.host == 'news.google.com'
        assert request.url.params['q'] == 'வவுனியா when:2d'
        assert request.method == 'GET' and not request.content
        assert 'authorization' not in request.headers
        return httpx.Response(200, content=body.encode())
    rows, missing = search_headlines('வவுனியா', lambda: None, httpx.MockTransport(respond), now=now)
    assert not missing and rows[0].publisher == 'Local publisher'


def test_bounded_alerts_include_each_topic_without_losing_unannounced_items():
    items = [Headline(region, 'source', f'Gold Sri Lanka இலங்கை {number}', f'https://example.com/{region}/{number}')
             for region in ('srilanka', 'tamil', 'economy', 'forex') for number in range(3)]
    first, seen = changed_headlines(items, [])
    assert len(first) == 6 and {item.region for item in first} == {'srilanka', 'tamil', 'economy', 'forex'}
    second, seen = changed_headlines(items, seen)
    assert len(second) == 6 and not set(first) & set(second)
    assert changed_headlines(items, seen)[0] == []


def test_tamil_headlines_are_attributed_and_bounded_without_inventing_a_summary():
    from news.briefing import tamil_headline_text
    rows = [Headline('srilanka', 'Publisher', 'வவுனியா செய்தித் தலைப்பு', '')] * 5
    text = tamil_headline_text(rows)
    assert text.count('Publisher: வவுனியா செய்தித் தலைப்பு') == 3
    assert len(text) < 600
    assert not tamil_headline_text([Headline('forex', 'source', 'English headline', '')])


def test_weekend_forex_keeps_friday_reports_but_rejects_old_weekday_news():
    friday = 'Fri, 27 Nov 2026 18:00:00 GMT'
    row = Headline('forex', 'source', 'Gold and USD', 'https://example.com', friday)
    assert fresh(row, datetime(2026, 11, 29, 22, tzinfo=timezone.utc))
    assert not fresh(row, datetime(2026, 11, 30, 22, tzinfo=timezone.utc))


def test_failed_primary_forex_uses_alternate_feed():
    now = datetime(2026, 11, 29, 22, tzinfo=timezone.utc)
    visited = []
    def respond(request):
        visited.append(request.url.host)
        if request.url.host == 'www.fxstreet.com':
            return httpx.Response(503)
        return httpx.Response(200, text='<rss><channel><item><title>Gold and USD react</title><pubDate>Fri, 27 Nov 2026 18:00:00 GMT</pubDate><link>https://investinglive.com/story/</link></item></channel></rss>')
    rows, missing = fetch_updates('forex', lambda: None, httpx.MockTransport(respond), now=now)
    assert visited == ['www.fxstreet.com', 'investinglive.com']
    assert not missing and rows[0].publisher == 'investingLive'
