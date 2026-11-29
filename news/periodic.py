"""Half-hour spoken briefing facts, retrieved without conversation data."""
from datetime import datetime
import json
from time import monotonic
import httpx


def time_weather_briefing(location, check, transport=None):
    place, latitude, longitude = location[:3]
    automatic = len(location) > 3 and location[3]
    text = 'இப்போது நேரம் ' + datetime.now().astimezone().strftime('%H:%M') + '.'
    try:
        if automatic:
            from news.location import current_location
            place, latitude, longitude = current_location(check, transport)
        deadline = monotonic() + 8
        with httpx.Client(timeout=5, trust_env=False, transport=transport) as client:
            with client.stream('GET', 'https://api.open-meteo.com/v1/forecast', params={
                    'latitude': latitude, 'longitude': longitude,
                    'current': 'temperature_2m,weather_code', 'timezone': 'auto'}) as response:
                response.raise_for_status()
                body = bytearray()
                for block in response.iter_bytes(chunk_size=8192):
                    check()
                    body.extend(block)
                    if len(body) > 64000 or monotonic() > deadline:
                        raise ValueError('Weather budget exceeded')
        data = json.loads(body)
        temperature = data['current']['temperature_2m']
        if type(temperature) not in (int, float) or data['current_units']['temperature_2m'] != '°C':
            raise ValueError('Invalid weather')
        code = data['current']['weather_code']
        if code == 0:
            condition = 'தெளிவான வானம்'
        elif code in (1, 2, 3):
            condition = 'மேகமூட்டம்'
        elif code in (45, 48):
            condition = 'மூடுபனி'
        elif code in (71, 73, 75, 77, 85, 86):
            condition = 'பனிப்பொழிவு'
        elif code in (95, 96, 99):
            condition = 'இடியுடன் மழை'
        else:
            condition = 'மழை அல்லது தூறல்'
        check()
        return text + f' {place} வானிலை {temperature:.0f} டிகிரி செல்சியஸ், {condition}. ஆதாரம் Open-Meteo.'
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return text + ' தற்போதைய வானிலை கிடைக்கவில்லை.'
