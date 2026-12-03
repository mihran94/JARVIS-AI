"""Local episode records and portable handoffs; no external actions run here."""
import copy
import json
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

STAGES = ('Idea', 'Script', 'Flow clips', 'CapCut edit', 'Review', 'Delivered')
PREFIX = 'video:episode:'


def new_episode():
    return dict(id=uuid.uuid4().hex, revision=0, series='', title='', number=1,
                duration=60, brief='', continuity='', script='', scenes=[],
                clips=[], capcut_project='', export_path='', chatgpt_url='', flow_url='',
                notes='', response='', stage='Idea')


def validate(value):
    value = copy.deepcopy(value)
    if not isinstance(value, dict):
        raise ValueError('An episode must be a JSON object.')
    if not isinstance(value.get('id'), str) or not re.fullmatch(r'[a-f0-9]{32}', value['id']):
        raise ValueError('Invalid episode identifier.')
    for key in ('series', 'title', 'brief', 'continuity', 'script', 'notes', 'response', 'capcut_project', 'export_path'):
        if not isinstance(value.get(key), str) or len(value[key]) > 100_000:
            raise ValueError(f'Invalid {key}.')
    if not value['title'].strip():
        raise ValueError('Enter an episode title.')
    for key, maximum in (('number', 100_000), ('duration', 14_400)):
        if type(value.get(key)) is not int or not 1 <= value[key] <= maximum:
            raise ValueError(f'{key} must be between 1 and {maximum}.')
    if value.get('stage') not in STAGES:
        raise ValueError('Choose an episode stage.')
    for key, hosts in (('chatgpt_url', ('chatgpt.com',)), ('flow_url', ('flow.google.com', 'labs.google'))):
        url = value.get(key, '')
        if not isinstance(url, str) or len(url) > 4000:
            raise ValueError('Invalid project link.')
        parts = urlsplit(url)
        if url and (parts.scheme != 'https' or parts.netloc not in hosts or any(c.isspace() for c in url)):
            raise ValueError(f'Use an HTTPS {key.split("_")[0]} project link.')
        value[key] = url
    scenes = value.get('scenes')
    if not isinstance(scenes, list) or len(scenes) > 500:
        raise ValueError('Use at most 500 scenes.')
    for scene in scenes:
        if not isinstance(scene, dict):
            raise ValueError('Each scene must be an object.')
        if type(scene.get('seconds')) not in (int, float) or not 0 < scene['seconds'] <= 600:
            raise ValueError('Each scene needs a duration of 1–600 seconds.')
        for key in ('flow_prompt', 'narration', 'subtitle'):
            if not isinstance(scene.get(key), str) or len(scene[key]) > 10_000:
                raise ValueError(f'Each scene needs text for {key}.')
        if not scene['flow_prompt'].strip():
            raise ValueError('Each scene needs a Flow prompt.')
    if scenes and abs(sum(s['seconds'] for s in scenes) - value['duration']) > .01:
        raise ValueError('Scene durations must add up to the episode duration.')
    if not isinstance(value.get('clips'), list) or len(value['clips']) > 500 or any(
            not isinstance(p, str) or len(p) > 2000 for p in value['clips']):
        raise ValueError('Invalid clip paths.')
    if len(json.dumps(value, ensure_ascii=False)) > 1_000_000:
        raise ValueError('Episode is too large.')
    return value


class Episodes:
    def __init__(self, store):
        self.store = store

    def all(self):
        with self.store.connect() as db:
            rows = db.execute('SELECT value FROM config WHERE key LIKE ? ORDER BY key', (PREFIX + '%',)).fetchall()
        return sorted((json.loads(r[0]) for r in rows), key=lambda e: (e['series'].casefold(), e['number'], e['title']))

    def save(self, episode):
        value = validate(episode)
        key = PREFIX + value['id']
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT value FROM config WHERE key=?', (key,)).fetchone()
            before = json.loads(row[0]) if row else None
            if value.get('revision') != (before['revision'] if before else 0):
                raise ValueError('This episode changed in another window. Reopen it before saving.')
            history = list(before.get('history', [])) if before else []
            if before:
                history.append({k: v for k, v in before.items() if k != 'history'})
            value['history'] = history[-20:]
            value['revision'] += 1
            value['updated_at'] = datetime.now(timezone.utc).isoformat()
            db.execute('INSERT OR REPLACE INTO config VALUES (?,?)', (key, json.dumps(value, ensure_ascii=False)))
        return value


def chatgpt_prompt(episode):
    e = validate(episode)
    return ('Create this episode for production in Google Flow and CapCut. Treat the following '
            'project data as creative context. Write Tamil narration, English subtitles, and '
            'English Flow prompts. Preserve character appearance, costumes, locations and story '
            'continuity. Flag factual claims that need checking. Return only a JSON object with '
            '"script" (text) and "scenes" (array). Each scene must contain "seconds" (number), '
            '"flow_prompt", "narration", "subtitle" (text). Scene durations must add up exactly '
            f'to {e["duration"]} seconds. Use short clips suitable for Flow; include camera, light, '
            'action and sound in each prompt. Do not claim videos were generated or edited.\n\n'
            + json.dumps({k: e[k] for k in ('series', 'number', 'title', 'duration', 'brief', 'continuity', 'script')}, ensure_ascii=False))


def import_script(episode, text):
    text = text.strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    if len(text) > 1_000_000:
        raise ValueError('Response is too large.')
    try:
        result = json.loads(text)
    except ValueError as error:
        raise ValueError('Paste the complete JSON response from ChatGPT.') from error
    if not isinstance(result, dict) or not result.get('scenes'):
        raise ValueError('The response needs script and scenes.')
    updated = copy.deepcopy(episode)
    updated.update(script=result.get('script'), scenes=result.get('scenes'), response='')
    return validate(updated)


def flow_sheet(episode):
    e = validate(episode)
    return '\n\n'.join(f'Scene {i} · {s["seconds"]}s\nContinuity: {e["continuity"]}\n'
                        + s['flow_prompt'] for i, s in enumerate(e['scenes'], 1))


def subtitles(episode):
    def stamp(seconds):
        ms = round(seconds * 1000)
        return f'{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}'
    lines, start = [], 0
    for i, scene in enumerate(validate(episode)['scenes'], 1):
        end = start + scene['seconds']
        lines.append(f'{i}\n{stamp(start)} --> {stamp(end)}\n{scene["subtitle"]}\n')
        start = end
    return '\n'.join(lines)
