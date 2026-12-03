"""Transactional job receipts. A claimed external action is never replayed."""
import copy
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

PREFIX = 'video:automation:'


class ReconciliationRequired(ValueError):
    pass


def file_receipt(path, check=lambda: None):
    path = Path(path).resolve(strict=True)
    before = path.stat()
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            check()
            digest.update(block)
    check()
    after = path.stat()
    identity = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    if identity(before) != identity(after) or not after.st_size:
        raise ValueError('The output changed while it was being verified.')
    return dict(path=str(path), sha256=digest.hexdigest(), bytes=after.st_size)


def verify_receipt(receipt, check=lambda: None):
    actual = file_receipt(receipt['path'], check)
    if actual != {key: receipt[key] for key in ('path', 'sha256', 'bytes')}:
        raise ReconciliationRequired('A saved output changed. Review it before continuing.')
    return actual['path']


class EpisodeRuns:
    def __init__(self, store):
        self.store = store

    def all(self, episode_id):
        with self.store.connect() as db:
            rows = db.execute('SELECT value FROM config WHERE key LIKE ?', (PREFIX + '%',)).fetchall()
        return sorted((json.loads(r[0]) for r in rows if json.loads(r[0])['episode']['id'] == episode_id),
                      key=lambda r: r['created'], reverse=True)

    def get(self, ident):
        value = self.store.get(PREFIX + ident)
        if value is None:
            raise ValueError('This episode job does not exist.')
        return value

    def create(self, episode, folder, credits, aspect, resolution):
        if type(credits) is not int or credits < 0 or credits > 10000:
            raise ValueError('Set a credit limit between 0 and 10000.')
        if aspect not in ('9:16', '16:9') or resolution not in ('360p', '720p'):
            raise ValueError('Choose a supported video format.')
        folder = Path(folder).resolve(strict=True)
        if not folder.is_dir():
            raise ValueError('Choose an existing output folder.')
        ident = uuid.uuid4().hex
        value = dict(id=ident, episode=copy.deepcopy(episode), status='ready',
                     folder=str(folder / ('JARVIS-episode-' + ident)), credits=credits,
                     reserved=0, aspect=aspect, resolution=resolution, steps={},
                     created=datetime.now(timezone.utc).isoformat())
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute('SELECT value FROM config WHERE key LIKE ?', (PREFIX + '%',)).fetchall()
            for row in rows:
                prior = json.loads(row[0])
                if prior['episode']['id'] == episode['id'] and prior['status'] not in ('completed', 'cancelled'):
                    raise ReconciliationRequired('This episode already has an unfinished job. Resume that job.')
            db.execute('INSERT INTO config VALUES (?,?)', (PREFIX + ident, json.dumps(value, ensure_ascii=False)))
        return value

    def change(self, ident, mutate):
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT value FROM config WHERE key=?', (PREFIX + ident,)).fetchone()
            if row is None:
                raise ValueError('Episode job is missing.')
            value = json.loads(row[0])
            mutate(value)
            db.execute('UPDATE config SET value=? WHERE key=?', (json.dumps(value, ensure_ascii=False), PREFIX + ident))
        return value

    def claim(self, ident, key, *, credits=0, detail=''):
        if type(credits) is not int or credits < 0:
            raise ValueError('Generation cost must be a nonnegative integer.')
        def mutate(value):
            if key in value['steps']:
                raise ReconciliationRequired(f'{key} was already dispatched. It will not be sent again.')
            if value['reserved'] + credits > value['credits']:
                raise ValueError('Flow credit limit reached. No new generation was sent.')
            value['reserved'] += credits
            value['steps'][key] = dict(status='claimed', credits=credits, detail=detail)
        return self.change(ident, mutate)

    def complete(self, ident, key, receipt):
        def mutate(value):
            if value['steps'].get(key, {}).get('status') != 'claimed':
                raise ReconciliationRequired('Only the dispatched step can record its result.')
            value['steps'][key].update(status='completed', receipt=copy.deepcopy(receipt))
        return self.change(ident, mutate)

    def status(self, ident, status, detail=''):
        return self.change(ident, lambda value: value.update(status=status, detail=detail))

    def step(self, ident, key):
        step = self.get(ident)['steps'].get(key)
        if step and step['status'] != 'completed':
            raise ReconciliationRequired(f'{key} has an uncertain result. Inspect the provider or CapCut; automatic retry is disabled.')
        return step.get('receipt') if step else None
