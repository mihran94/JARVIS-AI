"""Import the supplied KAAVALAN pack as data, without executing its instructions."""
import hashlib
import json
from pathlib import Path
import uuid
from zipfile import ZipFile

from video_studio.episodes import new_episode, validate


def read_season_pack(path):
    path = Path(path).resolve(strict=True)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with ZipFile(path) as archive:
        names = archive.namelist()
        def read(suffix, limit):
            matches = [name for name in names if name.endswith('/' + suffix)]
            if len(matches) != 1 or archive.getinfo(matches[0]).file_size > limit:
                raise ValueError('The season pack has a missing, duplicate or oversized source file.')
            return archive.read(matches[0]).decode('utf-8-sig')
        data = json.loads(read('SEASON_1_STRUCTURED_SCENE_DATA.json', 1_000_000))
        continuity = read('CHARACTER_AND_COSTUME_CONTINUITY_LOCK.txt', 100_000)
        scenes = sorted(data['scenes'], key=lambda s: (s['episode'], s['scene']))
        if len(data['episodes']) != 7 or len(scenes) != 42:
            raise ValueError('Expected the supplied seven-episode, 42-scene pack.')
        value = new_episode()
        value.update(id=uuid.uuid5(uuid.NAMESPACE_URL, digest + ':combined').hex,
                     series=data['series'], title='Season 1 · Complete story (Episodes 1–7)',
                     duration=round(sum(s['duration'] for s in scenes)), continuity=continuity,
                     brief='Combine the seven supplied episodes in their original order. Preserve the story, '
                           'dialogue and the armor activation at Episode 5 Scene 3.',
                     stage='Script',
                     script='\n\n'.join(f'EP{s["episode"]:02} Scene {s["scene"]}: {s["scene_title"]}\n{s["tamil_voice"]}' for s in scenes),
                     scenes=[dict(seconds=s['duration'], flow_prompt=s['video_prompt'],
                                  narration=s['tamil_voice'], subtitle=s['english_captions'].replace(' / ', '\n'),
                                  source_episode=s['episode'], source_scene=s['scene'], sound=s['bgm_sfx']) for s in scenes],
                     source_pack=dict(path=str(path), sha256=digest),
                     reference_members=[name for name in names if name.endswith((
                         '/Original_Hero_Face_Reference.jpg', '/KAAVALAN_AI_Final_Equal_Hero_Assistant_Design.png'))],
                     notes='Combined source length is 315 seconds (5:15). No finished video clips are in the pack. '
                           'Reference portrait upload to Google Flow must be included in the production review. '
                           'Tamil narration is a script; an actual narration track is still required for final delivery.')
    return validate(value)
