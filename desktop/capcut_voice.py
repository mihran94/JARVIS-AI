"""Bounded CapCut requests; parsing and path review never execute an action.

Export forms (folder defaults to Videos):
    export current capcut project as Sunday clip.mp4 [in videos|in documents]
    save open capcut export as Sunday clip dot mp4 [in videos|in documents]
    capcut-la current project-a Sunday clip.mp4-nu export pannu [videos-la|documents-la]

Visual forms retain /capcut, capcut visual and capcut-la followed by one
editing goal. File/export operations use the separate reviewed export route.
"""
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
import re
import stat
import unicodedata
from typing import Literal

from automation.capcut_export import new_mp4


@dataclass(frozen=True)
class CapCutVoiceCommand:
    kind: Literal['visual', 'export']
    goal: str = ''
    filename: str = ''
    folder: Literal['videos', 'documents'] = 'videos'


EXPORT_HELP = ('Say "export current capcut project as Sample.mp4 in videos" '
               '(or "in documents"). Use one fresh MP4 filename, without a path '
               'or another command.')
VISUAL_HELP = ('Say "capcut visual trim this test clip to five seconds". '
               'Use the separate export command to save an MP4.')

_ADDRESS = re.compile(
    r'^(?:(?:hey\s+)?jarvis(?:\s+m)?|ஜார்விஸ்(?:\s+எம்)?)'
    r'(?:\s*[,!:]\s*|\s+)', re.IGNORECASE)
_VISUAL = re.compile(r'^(?:/capcut|capcut\s+visual|capcut-la)(?:\s+(.*))?$',
                     re.IGNORECASE | re.DOTALL)
_EXPORT = re.compile(
    r'^(?:export\s+current\s+capcut\s+project|save\s+open\s+capcut\s+export)'
    r'\s+as\s+(?P<filename>.+?)(?:\s+in\s+(?P<folder>videos|documents))?$',
    re.IGNORECASE | re.DOTALL)
_TANGLISH_EXPORT = re.compile(
    r'^capcut-la\s+current\s+project-a\s+(?P<filename>.+?)-nu\s+export\s+pannu'
    r'(?:\s+(?P<folder>videos|documents)-la)?$', re.IGNORECASE | re.DOTALL)
_EXPORT_ATTEMPT = re.compile(
    r'^(?:export\s+(?:current\s+)?capcut(?:\b|$)|'
    r'save\s+(?:open\s+)?capcut\s+export(?:\b|$)|capcut\s+export(?:\b|$))',
    re.IGNORECASE)
_SPOKEN_EXTENSION = re.compile(r'\s+dot\s+mp4$', re.IGNORECASE)
_COMPOUND_EXPORT = re.compile(
    r'\b(?:then|afterwards?|after\s+that|and\s+then)\b|'
    r'\b(?:and|also)\s+(?:open|close|run|start|delete|remove|overwrite|import|export|'
    r'save|upload|publish|send|copy|move|launch|approve|decline)\b|'
    r'\.mp4\s+(?:and|also|in)\b|\bdot\s+mp4\b', re.IGNORECASE)
_VISUAL_FILE_OPERATION = re.compile(
    r'\b(?:(?:import|export|upload|download)(?:s|ing|ed)?|overwrit(?:e|ing)|'
    r'sav(?:e|ing)|publish(?:ing|ed)?)\b|'
    r'\b(?:open|read|write|create|delete|remove|rename|copy|move)\b.*'
    r'(?:\b(?:files?|folders?|directories|directory|projects?)\b|'
    r'\b[^\s]+\.[a-z0-9]{1,8}\b)|'
    r'\b(?:powershell|pwsh|cmd(?:\.exe)?|bash|shell|terminal)\b|'
    r'\b(?:run|execute)\s+(?:a\s+)?(?:script|batch|python|javascript|code|command|program)\b|'
    r'\blaunch\b|\b(?:open|start|run|switch\s+to)\s+(?:(?:the|an?)\s+)?'
    r'(?:calculator|notepad|chrome|edge|firefox|explorer|browser|another\s+app|application)\b',
    re.IGNORECASE)
_NEGATED_VISUAL = re.compile(
    r"^(?:do\s+not|don't|dont|never|please\s+(?:don't|do\s+not))\b|"
    r'\b(?:vendam|pannatha|pannathe|pannadha|pannadhe)\b|வேண்டாம்|செய்யாதே',
    re.IGNORECASE)
_QUESTION_VISUAL = re.compile(
    r'^(?:can|could|would|should|will|did|does|is|are|was|were|what|when|where|why|how)\b',
    re.IGNORECASE)
_DRIVE_PATH = re.compile(r'(?<!\w)[a-z]:', re.IGNORECASE)


def _filename(value):
    """Preserve the literal basename, except one terminal spoken extension."""
    if not isinstance(value, str):
        raise ValueError('Choose a safe MP4 filename. ' + EXPORT_HELP)
    name = _SPOKEN_EXTENSION.sub('.mp4', value)
    try:
        units = len(name.encode('utf-16-le')) // 2
    except UnicodeEncodeError as error:
        raise ValueError('Choose a safe MP4 filename. ' + EXPORT_HELP) from error
    if (not name or name.startswith('.') or value != value.strip() or units > 240
            or not name.casefold().endswith('.mp4')
            or PureWindowsPath(name).is_reserved()
            or PureWindowsPath(name).name != name
            or any(not (char in ' ._-' or unicodedata.category(char)[0] in 'LMN')
                   for char in name)
            or name[:-4].endswith((' ', '.'))
            or _COMPOUND_EXPORT.search(name)):
        raise ValueError('Use a fresh MP4 basename with letters, numbers, spaces, dots, '
                         'underscores or hyphens; no reserved name or extra command. ' + EXPORT_HELP)
    return name


def parse_capcut_voice(text):
    """Parse a whole explicit request, without extracting embedded commands.

    Unrelated speech returns None. A malformed explicit CapCut request raises
    ValueError so the caller can show the exact supported phrase locally.
    This does not establish microphone provenance or grant approval.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    value = _ADDRESS.sub('', text.strip(), count=1)
    # A recognizer's single sentence-ending stop is not part of the filename.
    # Questions and quotations are deliberately not stripped into commands.
    if value.endswith(('.', '!')):
        value = value[:-1].rstrip()
    visual = _VISUAL.fullmatch(value)
    export = _EXPORT.fullmatch(value) or _TANGLISH_EXPORT.fullmatch(value)
    explicit_export = _EXPORT_ATTEMPT.match(value)
    if visual is None and export is None and explicit_export is None:
        return None
    if len(text) > 1700 or any(not char.isprintable() for char in text):
        raise ValueError('Use one short, single-line CapCut request. ' + EXPORT_HELP)
    if '?' in value:
        raise ValueError('State the intended CapCut action as a request. ' + EXPORT_HELP)
    if export is not None:
        return CapCutVoiceCommand(
            'export', filename=_filename(export['filename']),
            folder=(export['folder'] or 'videos').casefold())
    if explicit_export is not None:
        raise ValueError('The export needs an explicit MP4 filename and a supported folder. ' + EXPORT_HELP)

    goal = (visual[1] or '').strip()
    if not goal or len(goal) > 1500:
        raise ValueError('Describe one CapCut editing goal in up to 1500 characters. ' + VISUAL_HELP)
    if (goal[0] in '\"\'“”‘’' or _NEGATED_VISUAL.search(goal) or _QUESTION_VISUAL.search(goal)
            or any(token in goal for token in (';', '&&', '||', '`', '$(', '|', '>', '<', '\\', '/'))
            or _VISUAL_FILE_OPERATION.search(goal) or _DRIVE_PATH.search(goal)):
        raise ValueError('Use a direct CapCut editing goal; file, export and shell operations '
                         'are outside visual editing. ' + EXPORT_HELP)
    return CapCutVoiceCommand('visual', goal=goal)


def _folder_identity(folder):
    """Inspect every parent without following a link or creating anything."""
    identities = []
    for path in (*reversed(folder.parents), folder):
        info = path.lstat()
        is_junction = getattr(path, 'is_junction', lambda: False)
        reparse_point = (getattr(info, 'st_file_attributes', 0)
                         & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))
        if (not stat.S_ISDIR(info.st_mode) or path.is_symlink() or is_junction()
                or reparse_point):
            raise ValueError('The export folder and its parents must be regular directories, '
                             'not symbolic links or junctions.')
        identities.append((str(path), info.st_dev, info.st_ino, info.st_mode))
    return tuple(identities)


def capcut_output_identity(output):
    """Bind a canonical output's complete parent ancestry without writing.

    The destination itself is deliberately not inspected: the same identity
    remains valid before export and while CapCut writes its approved file.
    Callers retain this immutable value and compare it at later checkpoints.
    """
    if not isinstance(output, (str, Path)):
        raise ValueError('The CapCut output must be an absolute canonical file path.')
    path = Path(output)
    if not path.is_absolute() or not path.name or '..' in path.parts:
        raise ValueError('The CapCut output must be an absolute canonical file path.')
    try:
        before = _folder_identity(path.parent)
        if path.parent.resolve(strict=True) != path.parent:
            raise ValueError('The CapCut output must use its canonical export folder.')
        if _folder_identity(path.parent) != before:
            raise ValueError('The export folder changed while checking its identity. Repeat the request.')
        return before
    except (OSError, RuntimeError) as error:
        raise ValueError('The CapCut export folder is unavailable. '
                         'Choose an existing regular known folder.') from error


def resolve_capcut_output(command, *, videos, documents):
    """Review a fresh basename inside an existing trusted Windows known folder.

    No file or directory is created. The caller must resolve again immediately
    before dispatch and compare the result with the path shown for approval.
    This detects changes observed during validation, not arbitrary later races
    by another process running as the owner.
    """
    if not isinstance(command, CapCutVoiceCommand) or command.kind != 'export':
        raise ValueError('Only a CapCut export request has an output path.')
    if command.folder not in ('videos', 'documents'):
        raise ValueError('Choose Videos or Documents. ' + EXPORT_HELP)
    filename = _filename(command.filename)
    supplied = videos if command.folder == 'videos' else documents
    if not isinstance(supplied, (str, Path)) or not str(supplied).strip():
        raise ValueError(f'The Windows {command.folder.title()} folder is unavailable.')
    folder = Path(supplied)
    if not folder.is_absolute() or '..' in folder.parts:
        raise ValueError('The configured export folder must be an absolute known-folder path.')
    try:
        before = _folder_identity(folder)
        canonical = folder.resolve(strict=True)
        if _folder_identity(folder) != before:
            raise ValueError('The export folder changed while preparing its review. Repeat the request.')
        # Apply Windows filename identity even when validating on another OS.
        if any(child.name.casefold() == filename.casefold() for child in canonical.iterdir()):
            raise ValueError('Choose a new MP4 filename. Existing files will not be overwritten.')
        output = new_mp4(canonical / filename)
        if output.parent != canonical or _folder_identity(folder) != before:
            raise ValueError('The export folder changed while preparing its review. Repeat the request.')
        return output
    except OSError as error:
        raise ValueError(f'The Windows {command.folder.title()} folder is unavailable. '
                         'Choose an existing regular known folder.') from error
