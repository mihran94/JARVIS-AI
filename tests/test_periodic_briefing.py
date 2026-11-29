import httpx
from news.periodic import time_weather_briefing

def test_weather_briefing_reports_current_values_and_failure():
    response = {'current': {'temperature_2m': 8, 'weather_code': 3}, 'current_units': {'temperature_2m': '°C'}}
    text = time_weather_briefing(('Paris, France', 48.8566, 2.3522), lambda: None,
                               httpx.MockTransport(lambda _: httpx.Response(200, json=response)))
    assert '8 டிகிரி' in text and 'மேகமூட்டம்' in text and 'இப்போது நேரம்' in text
    text = time_weather_briefing(('Paris', 48, 2), lambda: None,
                               httpx.MockTransport(lambda _: httpx.Response(503)))
    assert 'கிடைக்கவில்லை' in text


def test_scheduled_worker_speaks_time_weather_even_without_new_news(monkeypatch):
    from types import SimpleNamespace
    from desktop.app import ChatWorker
    import desktop.app as application
    import news.periodic
    monkeypatch.setattr(application, 'fetch_headlines', lambda *args: ([], []))
    monkeypatch.setattr(news.periodic, 'time_weather_briefing', lambda *args: 'இப்போது நேரம் 14:30. Paris 8 டிகிரி.')
    policy = SimpleNamespace(check=lambda ticket: None)
    worker = ChatWorker(None, 'Gemini', 'test', '', [], policy, None,
                        news_region='live', news_seen=[], briefing_location=('Paris', 48, 2))
    results = []
    worker.result.connect(lambda status, text, metrics: results.append((status, text, metrics)))
    worker.run()
    status, text, metrics = results[0]
    assert status == 'completed' and text.count('இப்போது நேரம்') == 1
    assert metrics['news_tamil'] and not metrics.get('news_silent')
