import json
import httpx
import pytest
from news.location import current_location, parse_location
from news.periodic import time_weather_briefing


def test_automatic_city_is_used_in_weather_request():
    seen = []
    def respond(request):
        seen.append(request.url)
        if request.url.host == 'ipwho.is':
            return httpx.Response(200, json={'success': True, 'city': 'Colombo', 'country': 'Sri Lanka', 'latitude': 6.9, 'longitude': 79.8})
        assert request.url.params['latitude'] == '6.9'
        return httpx.Response(200, json={'current': {'temperature_2m': 29, 'weather_code': 0}, 'current_units': {'temperature_2m': '°C'}})
    text = time_weather_briefing(('Paris', 48, 2, True), lambda: None, httpx.MockTransport(respond))
    assert 'Colombo' in text and '29 டிகிரி' in text and len(seen) == 2


def test_invalid_or_unavailable_location_never_becomes_current_weather():
    with pytest.raises(ValueError):
        parse_location(json.dumps({'success': True, 'city': 'Test', 'country': 'Test', 'latitude': 999, 'longitude': 2}))
    text = time_weather_briefing(('Paris', 48, 2, True), lambda: None,
        httpx.MockTransport(lambda _: httpx.Response(503)))
    assert 'கிடைக்கவில்லை' in text and 'Paris' not in text
