"""Approximate current city from the public network address."""
import json
import math
from time import monotonic
import httpx

LOCATION_URL = 'https://ipwho.is/?fields=success,city,country,latitude,longitude'


def parse_location(payload):
    data = json.loads(payload)
    if data.get('success') is not True:
        raise ValueError('Location unavailable')
    city, country = data.get('city'), data.get('country')
    lat, lon = data.get('latitude'), data.get('longitude')
    if (not isinstance(city, str) or not city.strip() or not isinstance(country, str)
            or type(lat) not in (int, float) or type(lon) not in (int, float)
            or not math.isfinite(lat) or not math.isfinite(lon)
            or not -90 <= lat <= 90 or not -180 <= lon <= 180):
        raise ValueError('Invalid location')
    return (city.strip()[:60] + ', ' + country.strip()[:60], lat, lon)


def current_location(check, transport=None):
    deadline = monotonic() + 7
    with httpx.Client(timeout=5, trust_env=False, transport=transport) as client:
        with client.stream('GET', LOCATION_URL) as response:
            response.raise_for_status()
            body = bytearray()
            for block in response.iter_bytes(chunk_size=8192):
                check()
                body.extend(block)
                if len(body) > 16000 or monotonic() > deadline:
                    raise ValueError('Location budget exceeded')
    check()
    return parse_location(body)
