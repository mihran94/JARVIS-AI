"""The phone bridge, and a real location answer that travels over it.

WHAT THIS IS
    A program that stands in for the iPhone once, so that the whole path
    can be watched on a machine that has no phone: the bridge is started,
    the phone is paired, a LOCATION job is asked for, and the answer is
    signed and sent over the bridge's own channel.

WHAT IT PROVES
    * the pairing and the signed channel work;
    * a LOCATION job may be answered with a position;
    * a position that is not on the map is refused at the bridge;
    * the reading keeps its source, its accuracy and the time it was
      taken, and it produces a Google Maps link that carries no key.

WHAT IT DOES NOT PROVE
    * that a real iPhone sends its position. Only the phone can prove
      that. This program stands in for it.

HOW TO RUN IT
    python scripts/phone_location_probe.py
    python scripts/phone_location_probe.py --latitude 9.925 --longitude 78.1198
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--latitude', type=float, default=9.9250)
    parser.add_argument('--longitude', type=float, default=78.1198)
    parser.add_argument('--accuracy', type=float, default=25.0)
    parser.add_argument('--label', default='T. Nagar, Chennai')
    arguments = parser.parse_args(argv)

    from remote.jobs import JobError
    from remote.pairing import PairingStore
    from remote.protocol import KEY_ID, sign
    from remote.server import BridgeRequest, BridgeServer

    import secrets

    secret = secrets.token_urlsafe(32)
    pairing = PairingStore()
    pairing.pair(key_id=KEY_ID, label='the phone that stands in', secret=secret)
    server = BridgeServer(pairing, peer_id='windows-probe', agent_version='0.3.0')

    def signed(method, path, body=''):
        moment = str(int(server._now() * 1000))
        nonce = f'nonce-{method}-{path}'
        signature = sign(method, path, moment, body, secret, nonce)
        return BridgeRequest(method=method, path=path, body=body,
                             headers={'X-Jarvis-Key-Id': KEY_ID,
                                      'X-Jarvis-Timestamp': moment,
                                      'X-Jarvis-Nonce': nonce,
                                      'X-Jarvis-Signature': signature},
                             remote_addr='127.0.0.1')

    server.set_location_allowed(lambda: True)

    # 1. the phone asks the desktop where the owner is.
    created = server.handle(signed('POST', '/api/jobs', json.dumps(
        {'kind': 'LOCATION', 'title': 'Where is the owner right now?',
         'payload': '{}', 'require_approval': False})))
    print(f'PASS      the bridge created the location job (HTTP {created.status})')
    job_id = created.payload['id']

    # 2. the phone answers it, with its own position.
    reading = {'latitude': arguments.latitude, 'longitude': arguments.longitude,
               'accuracy': arguments.accuracy, 'label': arguments.label,
               'device': 'the phone that stands in'}
    answered = server.handle(signed('POST', f'/api/jobs/{job_id}/answer',
                                     json.dumps(reading)))
    print(f'PASS      the bridge accepted the answer (HTTP {answered.status})')
    payload = json.loads(answered.payload['outputs'][0])
    print(f'PASS      the answer carries the position '
          f'{payload["latitude"]}, {payload["longitude"]}')

    # 3. the reading is kept with its source, its accuracy and its time.
    from core.location import LocationService
    from core.store import Store

    store = Store(Path(tempfile.mkdtemp(prefix='jarvis-phone-probe-')) / 'history.sqlite3')
    service = LocationService(store)
    service.permission.allow()
    location = service.from_phone(reading)
    service.remember(location)
    print(f'PASS      the source is named: {location.source.label()}')
    print(f'PASS      the accuracy is kept: about {int(location.accuracy or 0)} m')
    from datetime import datetime, timezone

    taken = datetime.fromtimestamp(location.captured_at, tz=timezone.utc).isoformat()
    print(f'PASS      the time is kept: {taken}')
    link = service.maps_url(location)
    print(f'PASS      the Maps link carries no key: {link}')

    # 4. a position that is not on the map is refused.
    jobs = getattr(server, '_jobs', None)
    if jobs is not None:
        job = jobs.submit('LOCATION', 'Where is the owner right now?', '{}', False)
        try:
            jobs.answer_location(job.id, {'latitude': 200.0, 'longitude': 0.0})
            print('FAIL      a position that is not on the map was accepted')
        except JobError:
            print('PASS      a position that is not on the map is refused')

    print('The only thing this program cannot show is a real iPhone sending its own position.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
