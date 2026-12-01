"""Whole spoken CapCut requests choose a fresh reviewed MP4 basename."""
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest

from desktop import capcut_voice
from desktop.capcut_voice import (
    CapCutVoiceCommand, capcut_output_identity, parse_capcut_voice, resolve_capcut_output,
)


@pytest.mark.parametrize('phrase,goal', [
    ('/capcut trim to five seconds', 'trim to five seconds'),
    ('CapCut visual Trim the current clip', 'Trim the current clip'),
    ('capcut-la trim to five seconds and preview', 'trim to five seconds and preview'),
    ('Hey Jarvis, capcut visual select the clip then trim it', 'select the clip then trim it'),
    ('Jarvis /capcut remove the audio!', 'remove the audio'),
    ('capcut visual add caption "Summer Trip".', 'add caption "Summer Trip"'),
    ('capcut visual set the aspect ratio to 16:9', 'set the aspect ratio to 16:9'),
    ('capcut visual remove the selected clip and preview', 'remove the selected clip and preview'),
])
def test_visual_prefixes_preserve_one_editing_goal(phrase, goal):
    assert parse_capcut_voice(phrase) == CapCutVoiceCommand('visual', goal=goal)


@pytest.mark.parametrize('phrase,filename,folder', [
    ('export current capcut project as Sample.mp4', 'Sample.mp4', 'videos'),
    ('export current capcut project as Sunday clip.mp4 in videos', 'Sunday clip.mp4', 'videos'),
    ('export current capcut project as Sunday.clip.v2.mp4 in documents',
     'Sunday.clip.v2.mp4', 'documents'),
    ('save open capcut export as Family Trip.MP4 IN DOCUMENTS', 'Family Trip.MP4', 'documents'),
    ('save open capcut export as Sample.mp4', 'Sample.mp4', 'videos'),
    ('Hey Jarvis, export current capcut project as Sunday clip dot mp4 in videos.',
     'Sunday clip.mp4', 'videos'),
    ('Jarvis: save open capcut export as Sunday Clip DOT MP4', 'Sunday Clip.mp4', 'videos'),
    ('export current capcut project as Rock and Roll.mp4', 'Rock and Roll.mp4', 'videos'),
    ('export current capcut project as விடுமுறை காணொளி.mp4', 'விடுமுறை காணொளி.mp4', 'videos'),
    ('  export current capcut project as Test_01-Final.mp4!  ', 'Test_01-Final.mp4', 'videos'),
    ('capcut-la current project-a Sample.mp4-nu export pannu', 'Sample.mp4', 'videos'),
    ('Jarvis capcut-la current project-a Sunday clip dot mp4-nu export pannu documents-la',
     'Sunday clip.mp4', 'documents'),
    ('capcut-la current project-a Tamil Clip.MP4-nu export pannu videos-la',
     'Tamil Clip.MP4', 'videos'),
])
def test_export_forms_preserve_case_spaces_and_only_translate_spoken_extension(
        phrase, filename, folder):
    assert parse_capcut_voice(phrase) == CapCutVoiceCommand(
        'export', filename=filename, folder=folder)


@pytest.mark.parametrize('address', ['Jarvis', 'Hey Jarvis', 'Jarvis M', 'Hey Jarvis M',
                                     'ஜார்விஸ்', 'ஜார்விஸ் எம்'])
def test_english_and_tamil_wake_addresses_are_allowed_only_at_the_start(address):
    request = 'export current capcut project as Sample.mp4'
    assert parse_capcut_voice(f'{address}, {request}') == CapCutVoiceCommand(
        'export', filename='Sample.mp4')
    assert parse_capcut_voice(f'Do not say {address}, {request}') is None
    assert parse_capcut_voice(f'"{address}, {request}"') is None


@pytest.mark.parametrize('phrase', [
    '', None, 17, 'open calculator',
    'Can you export current capcut project as Sample.mp4?',
    'Do not export current capcut project as Sample.mp4',
    'Never say Hey Jarvis export current capcut project as Sample.mp4',
    'Please tell me about capcut visual trim the clip',
    'I said Jarvis, capcut visual trim the clip',
    'Jarvis Jarvis capcut visual trim the clip',
    'Jarvisness capcut visual trim the clip',
    '"export current capcut project as Sample.mp4"',
    '“Hey Jarvis capcut visual trim the clip”',
    'Jarvis "capcut visual trim the clip"',
])
def test_unrelated_quoted_negated_and_embedded_speech_is_not_extracted(phrase):
    assert parse_capcut_voice(phrase) is None


@pytest.mark.parametrize('phrase', [
    'export current capcut project',
    'export current capcut project as',
    'save open capcut export',
    'capcut export',
    'capcut-la export pannu',
    'capcut-la current project-a export pannu',
    'export current capcut project as Sample.mp4 in downloads',
    'export current capcut project as Sample.mp4 in downloads.mp4',
    'capcut-la current project-a Sample.mp4-nu export pannu desktop-la',
    'export current capcut project as Sample.mp4?',
    'Jarvis, export current capcut project as Sample.mp4 in videos?',
    'export current capcut project as Sample.mp4 then open Notepad',
    'export current capcut project as One.mp4 and Two.mp4',
    'export current capcut project as One dot mp4 and Two dot mp4',
    'export current capcut project as Sample.mp4 in videos and delete the source',
    'capcut-la current project-a Sample.mp4-nu export pannu and delete the clip',
    'export current capcut project as Sample.mp4\nopen calculator',
    'Hey\nJarvis export current capcut project as Sample.mp4',
])
def test_malformed_explicit_export_returns_the_exact_supported_phrase(phrase):
    with pytest.raises(ValueError, match='export current capcut project as Sample.mp4 in videos'):
        parse_capcut_voice(phrase)


@pytest.mark.parametrize('filename', [
    'Sample', 'Sample.mov', '.mp4', '.hidden.mp4', '../Sample.mp4', '..\\Sample.mp4',
    '/tmp/Sample.mp4', 'C:\\Videos\\Sample.mp4', 'C:Sample.mp4', '\\\\server\\share\\Sample.mp4',
    'folder/Sample.mp4', 'folder\\Sample.mp4', 'Sample:stream.mp4',
    'CON.mp4', 'con.extra.mp4', 'NUL.mp4', 'AUX.mp4', 'PRN.mp4', 'COM1.mp4', 'LPT9.mp4',
    'COM¹.mp4', 'Clip .mp4', 'Clip..mp4', 'Clip*.mp4', 'Clip|other.mp4',
    '"Clip.mp4"', 'Clip;run.mp4', 'Clip`pwd`.mp4', 'Clip$(run).mp4',
    'Clip dot mp4 dot mp4', 'Clip and delete source.mp4', 'A' * 237 + '.mp4',
    'Clip\ud800.mp4',
])
def test_export_rejects_paths_reserved_names_and_ambiguous_compound_filenames(filename):
    with pytest.raises(ValueError, match='export current capcut project as Sample.mp4 in videos'):
        parse_capcut_voice('export current capcut project as ' + filename)


@pytest.mark.parametrize('phrase', [
    '/capcut', 'capcut visual', 'capcut-la',
    'capcut visual "trim the clip"',
    "capcut-la don't trim the clip",
    'capcut visual please do not trim the clip',
    'capcut visual trim pannu vendam',
    'capcut-la clip trim செய்யாதே',
    'capcut visual can you trim the clip',
    'capcut visual trim the clip? then preview',
    'capcut visual trim and export Sample.mp4',
    'capcut visual trim then begin exporting',
    'capcut-la import this video',
    'capcut visual save the project',
    'capcut visual remove all files',
    'capcut visual trim then delete Sample.mp4',
    'capcut visual open a new project',
    'capcut visual run powershell',
    'capcut visual run a script',
    'capcut visual trim then run a batch',
    'capcut visual trim then open Notepad',
    'capcut visual launch Chrome',
    'capcut visual trim; open calculator',
    'capcut visual trim && open calculator',
    'capcut visual trim | send somewhere',
    'capcut visual edit C:clip.mp4',
    'capcut visual trim /tmp/clip.mp4',
    'capcut visual trim C:\\clip.mp4',
    'capcut visual trim\nthen preview',
    'capcut visual ' + 'x' * 1501,
])
def test_visual_goal_cannot_be_quoted_negated_or_used_as_a_file_shell_route(phrase):
    with pytest.raises(ValueError, match='capcut'):
        parse_capcut_voice(phrase)


def test_command_cannot_change_after_it_is_reviewed():
    command = parse_capcut_voice('export current capcut project as Sample.mp4')
    with pytest.raises(FrozenInstanceError):
        command.filename = 'Different.mp4'


@pytest.fixture
def folders(tmp_path):
    videos, documents = tmp_path / 'Videos', tmp_path / 'Documents'
    videos.mkdir()
    documents.mkdir()
    return {'videos': videos, 'documents': documents}


@pytest.mark.parametrize('folder', ['videos', 'documents'])
def test_resolution_uses_only_the_selected_existing_known_folder_without_writes(folders, folder):
    command = parse_capcut_voice(
        f'export current capcut project as Sunday clip dot mp4 in {folder}')
    output = resolve_capcut_output(command, **folders)
    assert output == folders[folder] / 'Sunday clip.mp4'
    assert not output.exists()
    assert list(folders['videos'].iterdir()) == list(folders['documents'].iterdir()) == []


@pytest.mark.parametrize('kind', ['file', 'directory'])
@pytest.mark.parametrize('existing_name', ['Sample.mp4', 'sAMPLE.MP4'])
def test_existing_destinations_are_not_overwritten_even_on_case_sensitive_hosts(
        folders, kind, existing_name):
    existing = folders['videos'] / existing_name
    if kind == 'directory':
        existing.mkdir()
    else:
        existing.write_bytes(b'keep me')
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    with pytest.raises(ValueError, match='Existing files will not be overwritten'):
        resolve_capcut_output(command, **folders)
    assert existing.is_dir() if kind == 'directory' else existing.read_bytes() == b'keep me'


@pytest.mark.parametrize('command', [
    None,
    CapCutVoiceCommand('visual', goal='trim'),
    CapCutVoiceCommand('export', filename='Sample.mp4', folder='downloads'),
    CapCutVoiceCommand('export', filename='../Sample.mp4'),
    CapCutVoiceCommand('export', filename='NUL.mp4'),
    CapCutVoiceCommand('export', filename=' Sample.mp4'),
    CapCutVoiceCommand('export', filename='Sample.mp4\n'),
])
def test_path_resolution_validates_even_manually_constructed_commands(folders, command):
    with pytest.raises(ValueError):
        resolve_capcut_output(command, **folders)


@pytest.mark.parametrize('invalid', ['', None, 'Videos', 'missing', 'file', 'parent_traversal'])
def test_resolution_never_creates_or_guesses_a_missing_or_nonabsolute_known_folder(
        folders, tmp_path, invalid):
    root = invalid
    if invalid == 'missing':
        root = tmp_path / 'missing'
    elif invalid == 'file':
        root = tmp_path / 'file'
        root.write_text('not a directory')
    elif invalid == 'parent_traversal':
        root = folders['videos'] / '..' / 'Documents'
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    with pytest.raises(ValueError):
        resolve_capcut_output(command, videos=root, documents=folders['documents'])
    assert not (tmp_path / 'missing').exists()
    assert list(folders['videos'].iterdir()) == []


def _symlink(link, target, *, directory=False):
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError) as error:
        pytest.skip(f'Symbolic links unavailable: {error}')


@pytest.mark.parametrize('dangling', [False, True])
def test_destination_symlinks_never_become_fresh_output_names(folders, tmp_path, dangling):
    target = tmp_path / 'target.mp4'
    if not dangling:
        target.write_bytes(b'keep me')
    _symlink(folders['videos'] / 'Sample.mp4', target)
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    with pytest.raises(ValueError, match='Existing files will not be overwritten'):
        resolve_capcut_output(command, **folders)
    assert not dangling or not target.exists()
    if not dangling:
        assert target.read_bytes() == b'keep me'


@pytest.mark.parametrize('ancestor', [False, True])
def test_known_folder_and_ancestor_symlinks_are_rejected(folders, tmp_path, ancestor):
    link = tmp_path / 'linked'
    _symlink(link, tmp_path if ancestor else folders['videos'], directory=True)
    root = link / 'Videos' if ancestor else link
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    with pytest.raises(ValueError, match='symbolic links or junctions'):
        resolve_capcut_output(command, videos=root, documents=folders['documents'])
    assert list(folders['videos'].iterdir()) == []


def test_windows_reparse_attributes_are_rejected_without_path_is_junction(
        folders, monkeypatch):
    root = folders['videos']
    original = Path.lstat

    def reparse_stat(path, *args, **kwargs):
        info = original(path, *args, **kwargs)
        if path == root:
            return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev,
                                   st_ino=info.st_ino, st_file_attributes=0x400)
        return info

    monkeypatch.setattr(Path, 'lstat', reparse_stat)
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    with pytest.raises(ValueError, match='symbolic links or junctions'):
        resolve_capcut_output(command, **folders)


def test_regular_parent_replacement_during_validation_invalidates_review(
        folders, monkeypatch):
    original = capcut_voice.new_mp4
    root = folders['videos']

    def replace_parent(path):
        output = original(path)
        root.rename(root.with_name('Videos-before'))
        root.mkdir()
        return output

    monkeypatch.setattr(capcut_voice, 'new_mp4', replace_parent)
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    with pytest.raises(ValueError, match='folder changed'):
        resolve_capcut_output(command, **folders)
    assert list(root.iterdir()) == []


def test_filename_created_during_review_is_rejected_by_existing_new_mp4(
        folders, monkeypatch):
    original = capcut_voice.new_mp4

    def competing_writer(path):
        path.write_bytes(b'created elsewhere')
        return original(path)

    monkeypatch.setattr(capcut_voice, 'new_mp4', competing_writer)
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    with pytest.raises(ValueError, match='Existing files will not be overwritten'):
        resolve_capcut_output(command, **folders)
    assert (folders['videos'] / 'Sample.mp4').read_bytes() == b'created elsewhere'


def test_path_recheck_rejects_output_created_after_the_initial_review(folders):
    command = CapCutVoiceCommand('export', filename='Sample.mp4')
    output = resolve_capcut_output(command, **folders)
    output.write_bytes(b'new owner')
    with pytest.raises(ValueError, match='Existing files will not be overwritten'):
        resolve_capcut_output(command, **folders)
    assert output.read_bytes() == b'new owner'


def test_output_identity_is_immutable_and_stable_while_the_destination_is_written(folders):
    output = folders['videos'] / 'Sunday clip.mp4'
    reviewed = capcut_output_identity(output)
    assert isinstance(reviewed, tuple) and all(isinstance(part, tuple) for part in reviewed)
    assert len(reviewed) == len(output.parent.parents) + 1
    assert reviewed[-1][0] == str(output.parent)
    assert not output.exists()
    output.write_bytes(b'encoding has started')
    assert capcut_output_identity(output) == reviewed
    with output.open('ab') as handle:
        handle.write(b'encoding continues')
    assert capcut_output_identity(str(output)) == reviewed


@pytest.mark.parametrize('replace_ancestor', [False, True])
def test_output_identity_changes_when_a_regular_parent_is_replaced_at_the_same_path(
        folders, tmp_path, replace_ancestor):
    root = folders['videos']
    (root / 'Project').mkdir()
    output = root / 'Project' / 'Sample.mp4'
    reviewed = capcut_output_identity(output)
    parent = root if replace_ancestor else output.parent
    parent.rename(tmp_path / 'before-replacement')
    parent.mkdir()
    if replace_ancestor:
        (parent / 'Project').mkdir()
    assert capcut_output_identity(output) != reviewed
    assert not output.exists()


@pytest.mark.parametrize('invalid', ['', None, 'Sample.mp4', '../Sample.mp4', 'missing', 'traversal', 'root'])
def test_output_identity_requires_an_existing_absolute_canonical_parent(folders, tmp_path, invalid):
    output = invalid
    if invalid == 'missing':
        output = tmp_path / 'missing' / 'Sample.mp4'
    elif invalid == 'traversal':
        output = folders['videos'] / '..' / 'Documents' / 'Sample.mp4'
    elif invalid == 'root':
        output = Path(tmp_path.anchor)
    with pytest.raises(ValueError):
        capcut_output_identity(output)
    assert not (tmp_path / 'missing').exists()


def test_output_identity_rejects_a_replaced_parent_symlink(folders, tmp_path):
    root = folders['videos']
    output = root / 'Sample.mp4'
    capcut_output_identity(output)
    root.rename(tmp_path / 'Original Videos')
    _symlink(root, folders['documents'], directory=True)
    with pytest.raises(ValueError, match='symbolic links or junctions'):
        capcut_output_identity(output)


def test_output_identity_rejects_parent_changes_observed_during_the_check(folders, monkeypatch):
    root = folders['videos']
    output = root / 'Sample.mp4'
    original = Path.resolve
    replaced = False

    def resolve_then_replace(path, *args, **kwargs):
        nonlocal replaced
        canonical = original(path, *args, **kwargs)
        if path == root and not replaced:
            replaced = True
            root.rename(root.with_name('Videos-before'))
            root.mkdir()
        return canonical

    monkeypatch.setattr(Path, 'resolve', resolve_then_replace)
    with pytest.raises(ValueError, match='folder changed'):
        capcut_output_identity(output)
