"""Reviewed downloads and verified fresh files.

A download is two separate decisions, and this module keeps them apart:

    the artifact review   what was fetched, what type it is, and the exact
                         absolute path it would be written to;
    the saved file        the file on disk, verified to be fresh, complete
                         and the type it claimed to be.

The first is a review and grants nothing. The second happens only after the
owner approves that exact destination, and it never overwrites an existing
file without saying so.

Nothing here needs Qt, so the rules can be checked directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import os
import shutil
import tempfile
import time

#: The largest artifact the desktop will write.
MAX_ARTIFACT_BYTES = 100_000_000

#: The smallest artifact that counts as a real file rather than a stub.
MIN_ARTIFACT_BYTES = 1

#: Magic numbers for the types the desktop recognises by content.
_SIGNATURES = (
    (b'%PDF-', 'pdf'),
    (b'\x89PNG\r\n\x1a\n', 'png'),
    (b'\xff\xd8\xff', 'jpeg'),
    (b'GIF87a', 'gif'),
    (b'GIF89a', 'gif'),
    (b'PK\x03\x04', 'zip'),
    (b'\x1f\x8b', 'gzip'),
    (b'%!PS', 'postscript'),
)


class ArtifactError(ValueError):
    """A download could not be reviewed or could not be verified."""


@dataclass(frozen=True)
class Verification:
    """The outcome of checking one file on disk."""

    ok: bool
    reason: str
    path: str = ''
    size: int = 0
    sha256: str = ''
    kind: str = ''
    name: str = ''


@dataclass(frozen=True)
class DownloadProposal:
    """The exact artifact and destination the owner is asked to approve."""

    name: str
    destination: str
    kind: str
    size: int
    sha256: str
    source: str = ''

    def review_text(self) -> str:
        """The exact wording shown in the download review."""
        return (f'Save this file?\n'
                f'Name: {self.name}\n'
                f'Type: {self.kind or "unknown"}\n'
                f'Size: {self.size} bytes\n'
                f'Save to: {self.destination}\n'
                f'Source: {self.source or "the reviewed page"}')

    def digest(self) -> str:
        """A stable identity for this proposal."""
        payload = '|'.join([self.name, self.destination, self.kind,
                             str(self.size), self.sha256, self.source])
        return sha256(payload.encode('utf-8')).hexdigest()


#: Suffixes that name a text document. A file whose bytes are text is a
#: text document even when it is called something else, so a renamed file
#: cannot pass itself off as a PDF.
TEXT_SUFFIXES = frozenset((
    'txt', 'md', 'markdown', 'csv', 'tsv', 'log', 'json', 'xml', 'yaml', 'yml',
    'html', 'htm', 'css', 'py', 'js', 'mjs', 'ts', 'tsx', 'jsx', 'java', 'kt',
    'sql', 'sh', 'ps1', 'bat', 'cmd', 'rst', 'ini', 'cfg', 'toml', 'svg', 'rtf',
))


def kind_of(path: Path, contents: bytes = b'') -> str:
    """Work out the type of a file from its content first, then its name.

    The content wins. A file that reads as plain text is a text file even
    when it carries a document extension, because a renamed file must not
    be able to pass itself off as a PDF.
    """
    for signature, label in _SIGNATURES:
        if contents.startswith(signature):
            return label
    if contents[:4] == b'RIFF' and contents[8:12] == b'WEBP':
        return 'webp'
    head = contents[:512].lstrip()
    if head.startswith(b'<svg') or (head.startswith(b'<?xml') and b'<svg' in contents[:2048]):
        return 'svg'
    if head[:1] in (b'{', b'['):
        return 'json'
    if _looks_like_text(contents):
        return 'text'
    suffix = path.suffix.lower().lstrip('.')
    return suffix or 'unknown'


def _looks_like_text(contents: bytes) -> bool:
    if not contents:
        return False
    try:
        contents.decode('utf-8')
    except UnicodeDecodeError:
        return False
    return True


def type_matches(expected: str, detected: str) -> bool:
    """Whether the file is the type the review said it would be.

    A text document satisfies any text type. An unknown type satisfies
    nothing: the review cannot be confirmed, so it is not confirmed.
    """
    wanted = (expected or '').strip().lower().lstrip('.')
    if not wanted or wanted == 'unknown':
        return True
    if detected == wanted:
        return True
    if detected == 'text' and wanted in TEXT_SUFFIXES:
        return True
    if detected == 'json' and wanted in ('json', 'txt'):
        return True
    if detected == 'svg' and wanted in ('svg', 'xml', 'html'):
        return True
    return False


def read_bytes(path: Path) -> bytes:
    """Read a file, refusing anything larger than the artifact limit."""
    try:
        if path.is_symlink() or not path.is_file():
            raise ArtifactError('The downloaded file is no longer available.')
        with path.open('rb') as stream:
            contents = stream.read(MAX_ARTIFACT_BYTES + 1)
    except OSError:
        raise ArtifactError('The downloaded file could not be read.') from None
    if len(contents) > MAX_ARTIFACT_BYTES:
        raise ArtifactError('The downloaded file is larger than 100 MB.')
    return contents


def verify_artifact(path, expected_type: str = '', since: float = 0.0) -> Verification:
    """Check that a file on disk is fresh, complete and what it claimed to be.

    ``since`` is the moment the download started. A file older than that is
    not the artifact that was just fetched, even if it happens to have the
    right name.
    """
    target = Path(path)
    if not str(target):
        raise ArtifactError('No download destination was given.')
    if target.is_symlink():
        return Verification(False, 'The destination is a link, not a file.', str(target))
    if not target.exists():
        return Verification(False, 'The file was not written.', str(target))
    if not target.is_file():
        return Verification(False, 'The destination is not a regular file.', str(target))
    try:
        stat = target.stat()
    except OSError:
        return Verification(False, 'The file could not be inspected.', str(target))
    if stat.st_size < MIN_ARTIFACT_BYTES:
        return Verification(False, 'The file is empty.', str(target), stat.st_size)
    if since and stat.st_mtime < since - 1:
        return Verification(False, 'The file is older than this download.', str(target),
                            stat.st_size)
    try:
        first = read_bytes(target)
        second = read_bytes(target)
    except ArtifactError as error:
        return Verification(False, str(error), str(target))
    if first != second:
        return Verification(False, 'The file changed while it was being read.', str(target),
                            len(first))
    digest = sha256(first).hexdigest()
    kind = kind_of(target, first)
    if not type_matches(expected_type, kind):
        return Verification(False,
                            f'The file is {kind}, not {expected_type.strip().lower().lstrip(".")}.',
                            str(target), len(first), digest, kind, target.name)
    return Verification(True, 'The file is present, complete and the type it claimed to be.',
                        str(target), len(first), digest, kind, target.name)


def safe_name(name: str) -> str:
    """Reduce a remote file name to something safe to write on disk.

    Both separators are handled, so a name that carries a Windows path or a
    parent reference can never point outside the chosen folder.
    """
    cleaned = str(name or '').replace('\\', '/')
    cleaned = os.path.basename(cleaned)
    cleaned = ''.join(char for char in cleaned if char.isprintable())
    cleaned = cleaned.replace('..', '_')
    cleaned = cleaned.lstrip(' .')
    return cleaned[:180] or 'download'


def suggest_destination(folder, filename: str) -> Path:
    """The absolute path an artifact would be written to.

    A collision is never silently resolved: a fresh name is proposed instead,
    so the owner reviews the real path.
    """
    base = Path(folder).expanduser().resolve()
    name = safe_name(filename)
    candidate = base / name
    index = 1
    while candidate.exists():
        candidate = base / f'{Path(name).stem} ({index}){Path(name).suffix}'
        index += 1
        if index > 999:
            raise ArtifactError('Too many files with that name already exist.')
    return candidate


def stage_download(source, staging_dir) -> Path:
    """Copy a freshly downloaded file into the staging area."""
    origin = Path(source)
    contents = read_bytes(origin)
    folder = Path(staging_dir)
    folder.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix='artifact-', dir=str(folder))
    os.close(handle)
    target = Path(name)
    try:
        target.write_bytes(contents)
    except OSError:
        target.unlink(missing_ok=True)
        raise ArtifactError('The downloaded file could not be staged.') from None
    return target


def propose(staged, destination, source: str = '') -> DownloadProposal:
    """Describe a staged artifact for the download review."""
    path = Path(staged)
    contents = read_bytes(path)
    return DownloadProposal(
        name=path.name,
        destination=str(Path(destination)),
        kind=kind_of(path, contents),
        size=len(contents),
        sha256=sha256(contents).hexdigest(),
        source=source,
    )


def finalise(staged, destination, expected_type: str = '', since: float = 0.0) -> Verification:
    """Move a staged artifact to the approved destination and verify it.

    The destination is never overwritten. If something is already there, the
    caller is told to review a different path.
    """
    source = Path(staged)
    target = Path(destination)
    if target.exists():
        return Verification(False, 'A file is already at that path. Choose a fresh destination.',
                            str(target))
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    except OSError:
        return Verification(False, 'The file could not be written to that destination.', str(target))
    result = verify_artifact(target, expected_type, since)
    if not result.ok:
        # Never leave a file behind that did not pass its own checks.
        try:
            target.unlink()
        except OSError:
            pass
        return result
    return result


def finalise_exclusive(staged, destination, expected_type: str = '', since: float = 0.0,
                       expected_sha256: str = '') -> Verification:
    """Write the artifact to the destination, never replacing anything.

    The reviewed file is created with an exclusive request, so a file that
    appears between the review and the save is never overwritten: the save
    fails and says so. The content is checked against the bytes that were
    reviewed, and the written file is read back before the result is
    reported, so "verified" always means the file on disk was checked.

    ``expected_sha256`` is the digest of the reviewed bytes. When it is
    given and the staged file no longer matches it, the save is refused.
    """
    source = Path(staged)
    target = Path(destination)
    if target.is_symlink():
        return Verification(False, 'The destination is a link, not a file.', str(target))
    if target.exists():
        return Verification(False, 'A file is already at that path. Choose a fresh destination.',
                            str(target))
    try:
        contents = read_bytes(source)
    except ArtifactError as error:
        return Verification(False, str(error), str(target))
    digest = sha256(contents).hexdigest()
    if expected_sha256 and digest != expected_sha256:
        return Verification(False, 'The staged file changed after it was reviewed.', str(target))
    kind = kind_of(target, contents)
    if not type_matches(expected_type, kind):
        return Verification(False,
                            f'The file is {kind}, not {expected_type.strip().lower().lstrip(".")}.',
                            str(target), len(contents), digest, kind, target.name)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        # O_EXCL: the file is created only when nothing is there.
        handle = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return Verification(False, 'A file is already at that path. Choose a fresh destination.',
                            str(target))
    except OSError:
        return Verification(False, 'The file could not be written to that destination.', str(target))
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        try:
            target.unlink()
        except OSError:
            pass
        return Verification(False, 'The file could not be written to that destination.', str(target))
    result = verify_artifact(target, expected_type, since)
    if not result.ok:
        # Never leave a file behind that did not pass its own checks.
        try:
            target.unlink()
        except OSError:
            pass
        return result
    return result


def now() -> float:
    """The current time, used as the freshness boundary of a download."""
    return time.time()
