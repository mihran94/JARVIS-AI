"""Explicitly download the optional official Vosk wake model; never captures audio."""
from pathlib import Path
import sys
import tempfile
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from voice.local_wake import model_path

URL = 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip'


def main():
    destination = model_path().resolve()
    if (destination / 'am' / 'final.mdl').is_file():
        print('Local wake model is already present.')
        return 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile() as downloaded:
        request = Request(URL, headers={'User-Agent': 'Mozilla/5.0 JARVIS-M wake setup'})
        with urlopen(request, timeout=45) as response:
            total = 0
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > 100 * 1024 * 1024:
                    raise ValueError('Wake archive exceeds the expected size limit.')
                downloaded.write(chunk)
        downloaded.seek(0)
        with zipfile.ZipFile(downloaded) as archive:
            members = archive.infolist()
            if sum(item.file_size for item in members) > 256 * 1024 * 1024:
                raise ValueError('Wake model exceeds the expected extraction limit.')
            for item in members:
                target = (destination.parent / item.filename).resolve()
                if destination not in target.parents and target != destination:
                    raise ValueError('Unexpected wake archive member.')
            archive.extractall(destination.parent)
    print('Local wake model ready. No audio was recorded or sent.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
