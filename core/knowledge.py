"""Project knowledge: what the project is, and what its sources say.

Two things are kept apart on purpose:

* a **project profile** — the facts about a project: its brand, its
  services, its audience, its website, the folders that hold its sources,
  its terminology, its style preferences, its delivery formats and its
  approved examples;
* **personal preferences** — how the owner likes to be spoken to and how
  work should be shaped.

A preference is never promoted to a fact, and a fact is never treated as a
preference. The owner can correct or forget either one.

Retrieval is cross-language. A question asked in Tamil, in Tanglish or in
English reaches the same sources, because every query and every source
chunk is reduced to the same tokens before it is compared.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import re
import unicodedata
from pathlib import Path

from voice.tanglish import ENGLISH_WORDS, TANGLISH_ENDINGS, tamil_root

#: The smallest piece of a source that is retrieved.
CHUNK_SIZE = 1200

#: The overlap between two neighbouring chunks, so a sentence that sits on
#: the boundary is still found whole.
CHUNK_OVERLAP = 180

#: Words that carry no meaning when they are compared.
STOP_WORDS = frozenset('''
the a an and or but if then than that this these those of in on at to for from by with
is are was were be been being do does did done have has had having it its as not no nor
so such can could may might will would shall should must i you he she we they me him her
them my your our their there here when where which who whom what why how all any both each
few more most other some only own same too very just about into over under again further
one two
'''.split())

#: The suffix endings that mark a Tanglish word.
_TANGLISH_ENDINGS = ('unga', 'ngal', 'kkam', 'kkum', 'ppu', 'nni', 'nna', 'la', 'va',
                     'na', 'dha', 'thu', 'nu', 'ku', 'mu', 'yi', 'lta', 'ltaa')


@dataclass(frozen=True)
class ProjectProfile:
    """The approved facts about one project."""

    name: str
    brand: str = ''
    services: tuple = ()
    audience: str = ''
    website: str = ''
    source_folders: tuple = ()
    terminology: tuple = ()
    style_preferences: tuple = ()
    delivery_formats: tuple = ()
    approved_examples: tuple = ()

    def to_json(self) -> dict:
        return {
            'name': self.name,
            'brand': self.brand,
            'services': list(self.services),
            'audience': self.audience,
            'website': self.website,
            'source_folders': list(self.source_folders),
            'terminology': {term: meaning for term, meaning in self.terminology},
            'style_preferences': list(self.style_preferences),
            'delivery_formats': list(self.delivery_formats),
            'approved_examples': list(self.approved_examples),
        }

    def digest(self) -> str:
        payload = repr(sorted(self.to_json().items()))
        return sha256(payload.encode('utf-8')).hexdigest()


@dataclass(frozen=True)
class KnowledgeChunk:
    """One retrievable piece of a source."""

    id: str
    source: str
    path: str
    text: str
    position: int = 0

    def to_json(self) -> dict:
        return {
            'id': self.id,
            'source': self.source,
            'path': self.path,
            'text': self.text,
            'position': self.position,
        }


@dataclass(frozen=True)
class SearchHit:
    """One match, with the source it came from."""

    chunk: KnowledgeChunk
    score: float

    def to_json(self) -> dict:
        return {'chunk': self.chunk.to_json(), 'score': round(self.score, 4)}


def normalise(text: str) -> str:
    """Reduce text to a comparable form."""
    return unicodedata.normalize('NFC', str(text or '')).casefold()


#: A word, in Latin or in Tamil.
#:
#: The Tamil block is taken whole, because the vowel signs and the pulli
#: are combining marks that ``\w`` does not match. Without this a Tamil
#: word would be cut in two at every pulli, and "வணக்கம்" would be read
#: as two unrelated words.
_WORD = re.compile(r'[0-9A-Za-z_À-ɏ]+|[\u0b80-\u0bff]+')


def tokens(text: str) -> list:
    """Reduce text to the tokens that are compared.

    A word is indexed under more than one form when that is honest to do.
    A Tamil word and the Tanglish spelling of the same word are reduced to
    one Tamil root, so both reach the same source:

        துனைப்படம்  and  thunaipadam  ->  துனைபடம

    The original spelling is always kept as well, so an English source and
    an English question still match on the words themselves.

    It is not a translation. A Tamil word that is a cognate of an English
    word — "delivery" and "விநாடம்" — shares no letters, and no amount
    of transliteration connects them. That would need a multilingual
    semantic index with its own model dependency, which this project does
    not carry.
    """
    value = normalise(text)
    words = _WORD.findall(value)
    result = []
    for word in words:
        if word in STOP_WORDS or len(word) < 2:
            continue
        result.append(word)
        if _is_tamil_or_tanglish(word):
            try:
                root = tamil_root(word)
            except Exception:
                root = ''
            if root and root != word and root not in STOP_WORDS:
                result.append(root)
    return result


def _is_tamil_or_tanglish(word: str) -> bool:
    """Whether a word is Tamil, in either script.

    A word is treated as Tanglish when it carries a mark that only Tamil
    spelling has: a doubled consonant, one of the Tamil digraphs, a long
    vowel pair, or one of the word endings Tanglish uses. An ordinary
    English word is left alone.
    """
    if any('\u0b80' <= char <= '\u0bff' for char in word):
        return True
    if not word.isascii():
        return False
    lowered = word.casefold()
    if lowered in ENGLISH_WORDS:
        return False
    if any(marker in lowered for marker in ('ng', 'nj', 'ch', 'sh', 'th', 'dh',
                                            'kh', 'zh', 'ny', 'ph', 'gh')):
        return True
    if any(pair in lowered for pair in ('pp', 'kk', 'mm', 'nn', 'll', 'tt', 'dd',
                                        'aa', 'ii', 'uu')):
        return True
    return lowered.endswith(TANGLISH_ENDINGS)


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list:
    """Split a document into overlapping pieces."""
    clean = str(text or '').strip()
    if not clean:
        return []
    if len(clean) <= size:
        return [clean]
    step = max(1, size - overlap)
    pieces = []
    start = 0
    while start < len(clean):
        pieces.append(clean[start:start + size])
        if start + size >= len(clean):
            break
        start += step
    return pieces


class ProjectIndex:
    """A searchable index of the sources a project registered."""

    def __init__(self, profile: ProjectProfile | None = None):
        self.profile = profile
        self._chunks: list[KnowledgeChunk] = []
        self._tokens: list[list] = []
        self._documents: dict[str, int] = {}

    # -- filling the index -------------------------------------------------

    def add_text(self, text: str, source: str, path: str = '') -> int:
        """Add one document and return how many pieces it produced."""
        pieces = chunk_text(text)
        added = 0
        for position, piece in enumerate(pieces):
            chunk = KnowledgeChunk(
                id=sha256(f'{source}|{path}|{position}|{piece}'.encode()).hexdigest()[:16],
                source=source,
                path=path,
                text=piece,
                position=position,
            )
            self._chunks.append(chunk)
            self._tokens.append(tokens(piece))
            self._documents[chunk.id] = len(self._chunks) - 1
            added += 1
        return added

    def add_file(self, path) -> int:
        """Add one readable file. A file it cannot read is skipped, not guessed."""
        target = Path(path)
        try:
            if target.is_symlink() or not target.is_file():
                return 0
            if target.suffix.lower() not in ('.txt', '.md', '.markdown', '.csv', '.json',
                                             '.html', '.htm', '.rst', '.py', '.js',
                                             '.ts', '.tsx', '.jsx', '.css', '.yml', '.yaml'):
                return 0
            if target.stat().st_size > 2_000_000:
                return 0
            text = target.read_text(encoding='utf-8', errors='replace')
        except OSError:
            return 0
        return self.add_text(text, target.parent.name or 'project', str(target))

    def add_folder(self, folder, *, limit: int = 400) -> int:
        """Add every readable file under a folder, up to the limit."""
        root = Path(folder)
        if not root.is_dir():
            return 0
        added = 0
        for path in sorted(root.rglob('*')):
            if added >= limit:
                break
            if not path.is_file():
                continue
            added += self.add_file(path)
        return added

    def index_registered_sources(self, profile: ProjectProfile | None = None) -> int:
        """Index every folder the project registered."""
        target = profile or self.profile
        if target is None:
            return 0
        total = 0
        for folder in target.source_folders:
            total += self.add_folder(folder)
        return total

    # -- reading the index -------------------------------------------------

    def size(self) -> int:
        return len(self._chunks)

    def chunks(self) -> tuple:
        return tuple(self._chunks)

    def clear(self):
        self._chunks.clear()
        self._tokens.clear()
        self._documents.clear()

    def search(self, query: str, limit: int = 5) -> tuple:
        """Find the pieces that best answer a question.

        The query is reduced to the same tokens as the sources, so the
        question may be in Tamil, in Tanglish or in English while the
        sources are in any of them.
        """
        wanted = tokens(query)
        if not wanted or not self._chunks:
            return ()
        total = len(self._chunks)
        average = sum(len(entry) for entry in self._tokens) / total or 1.0
        frequencies: dict[str, int] = {}
        for entry in self._tokens:
            for term in set(entry):
                frequencies[term] = frequencies.get(term, 0) + 1
        hits = []
        for index, entry in enumerate(self._tokens):
            if not entry:
                continue
            score = 0.0
            for term in wanted:
                count = entry.count(term)
                if not count:
                    continue
                rarity = (total - frequencies.get(term, 0) + 0.5) / (frequencies.get(term, 0) + 0.5)
                saturation = (count * 2.2) / (count + 1.2 * (0.25 + 0.75 * len(entry) / average))
                score += rarity * saturation
            if score > 0:
                hits.append(SearchHit(self._chunks[index], score))
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.source, hit.chunk.position))
        return tuple(hits[:max(0, int(limit))])

    def answer_context(self, query: str, limit: int = 5, budget: int = 2400) -> str:
        """The source text that best answers a question, as one passage."""
        hits = self.search(query, limit)
        if not hits:
            return ''
        parts = []
        used = 0
        for hit in hits:
            piece = f'[{hit.chunk.source}] {hit.chunk.text.strip()}'
            if used and used + len(piece) > budget:
                break
            parts.append(piece)
            used += len(piece)
        return '\n\n'.join(parts)


class PersonalPreferences:
    """How the owner likes to be spoken to and how work should be shaped.

    These are kept apart from the project facts on purpose, so a
    preference can be corrected or forgotten without touching the record
    of what the project is.
    """

    def __init__(self, initial=None):
        self._values: dict[str, str] = {}
        for key, value in (initial or {}).items():
            self.set(key, value)

    def set(self, key: str, value: str):
        if not isinstance(key, str) or not key.strip():
            raise ValueError('A preference needs a name.')
        if not isinstance(value, str):
            raise ValueError('A preference value must be text.')
        self._values[key.strip().casefold()] = value.strip()

    def get(self, key: str, default: str = '') -> str:
        return self._values.get(str(key or '').strip().casefold(), default)

    def all(self) -> dict:
        return dict(self._values)

    def forget(self, key: str) -> bool:
        return self._values.pop(str(key or '').strip().casefold(), None) is not None

    def as_context(self, budget: int = 600) -> str:
        """The preferences, as a short passage for a prompt."""
        if not self._values:
            return ''
        parts = [f'{key}: {value}' for key, value in sorted(self._values.items())]
        return '\n'.join(parts)[:budget]


def disambiguate(names, spoken: str, *, limit: int = 5) -> tuple:
    """Find the names a spoken phrase could mean.

    When more than one name still fits, every candidate is returned so the
    caller can ask which one was meant. It never picks one on its own.
    """
    candidates = [str(name) for name in names if str(name).strip()]
    if not candidates:
        return ()
    wanted = tokens(spoken)
    if not wanted:
        return tuple(candidates[:limit])
    scored = []
    for name in candidates:
        name_tokens = tokens(name)
        if not name_tokens:
            continue
        overlap = sum(1 for term in wanted if term in name_tokens)
        if overlap:
            scored.append((overlap, len(name_tokens), name))
    if not scored:
        return ()
    scored.sort(key=lambda entry: (-entry[0], entry[1], entry[2]))
    best = scored[0][0]
    tied = [name for overlap, _, name in scored if overlap == best]
    return tuple(tied[:limit])


def needs_disambiguation(candidates) -> bool:
    """Whether more than one name still fits the phrase."""
    return len(candidates) > 1
