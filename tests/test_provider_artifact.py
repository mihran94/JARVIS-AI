"""Saving a provider artifact safely, checked without a window.

The rules that matter here are the ones that stop a file from being
replaced, redirected or written over: the destination is reviewed before
the download, the bytes are checked against the bytes that were reviewed,
the file is created exclusively, and the file on disk is read back before
the result is reported.
"""
from pathlib import Path

import pytest

from automation import artifact


PDF_BYTES = b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n'


def digest_of(contents: bytes) -> str:
    from hashlib import sha256
    return sha256(contents).hexdigest()


def symlink_or_skip(link, target):
    """Create a symbolic link, or skip when the machine may not create one.

    Windows only allows an unprivileged process to create a symbolic link
    when Developer Mode is on or the process is elevated. Without that
    privilege the scenario cannot be exercised at all, so the check is
    skipped rather than reported as a product failure. The same rule is
    used by tests/test_capcut_voice_commands.py.
    """
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as error:
        pytest.skip(f'Symbolic links unavailable: {error}')


def staged_file(tmp_path, contents=PDF_BYTES, name='staged.pdf') -> Path:
    staged = tmp_path / name
    staged.write_bytes(contents)
    return staged


# -- the review --------------------------------------------------------------

def test_the_review_names_the_exact_path_type_size_and_digest(tmp_path):
    staged = staged_file(tmp_path)
    proposal = artifact.propose(staged, tmp_path / 'answer.pdf', source='https://gemini.google.com')
    text = proposal.review_text()
    assert str(tmp_path / 'answer.pdf') in text
    assert 'pdf' in text
    assert str(len(PDF_BYTES)) in text
    assert proposal.sha256 == digest_of(PDF_BYTES)
    assert proposal.digest() != artifact.propose(
        staged, tmp_path / 'other.pdf', source='https://gemini.google.com').digest()


def test_a_collision_is_proposed_as_a_fresh_name(tmp_path):
    (tmp_path / 'answer.pdf').write_bytes(b'an earlier answer')
    destination = artifact.suggest_destination(tmp_path, 'answer.pdf')
    assert destination.name == 'answer (1).pdf'
    assert not destination.exists()


# -- the save ----------------------------------------------------------------

def test_the_file_is_written_and_verified(tmp_path):
    staged = staged_file(tmp_path)
    destination = tmp_path / 'answer.pdf'
    result = artifact.finalise_exclusive(staged, destination, 'pdf',
                                          expected_sha256=digest_of(PDF_BYTES))
    assert result.ok
    assert result.path == str(destination)
    assert destination.read_bytes() == PDF_BYTES
    assert result.sha256 == digest_of(PDF_BYTES)


def test_an_existing_file_is_never_replaced(tmp_path):
    staged = staged_file(tmp_path)
    destination = tmp_path / 'taken.pdf'
    destination.write_bytes(b'an earlier answer')
    result = artifact.finalise_exclusive(staged, destination, 'pdf')
    assert not result.ok
    assert destination.read_bytes() == b'an earlier answer'


def test_a_file_that_appears_between_the_review_and_the_save_is_never_replaced(tmp_path):
    """The race the exclusive create exists for."""
    staged = staged_file(tmp_path)
    destination = tmp_path / 'answer.pdf'
    destination.write_bytes(b'something else got here first')
    result = artifact.finalise_exclusive(staged, destination, 'pdf')
    assert not result.ok
    assert destination.read_bytes() == b'something else got here first'


def test_a_staged_file_that_changed_after_the_review_is_refused(tmp_path):
    staged = staged_file(tmp_path)
    destination = tmp_path / 'answer.pdf'
    result = artifact.finalise_exclusive(staged, destination, 'pdf',
                                          expected_sha256=digest_of(b'a different file'))
    assert not result.ok
    assert not destination.exists()


def test_a_file_of_the_wrong_type_is_refused_and_leaves_nothing_behind(tmp_path):
    staged = staged_file(tmp_path, b'just words, not a pdf')
    destination = tmp_path / 'answer.pdf'
    result = artifact.finalise_exclusive(staged, destination, 'pdf')
    assert not result.ok
    assert not destination.exists()


def test_a_symlinked_destination_is_refused(tmp_path):
    staged = staged_file(tmp_path)
    real = tmp_path / 'real.pdf'
    real.write_bytes(b'earlier')
    destination = tmp_path / 'answer.pdf'
    symlink_or_skip(destination, real)
    result = artifact.finalise_exclusive(staged, destination, 'pdf')
    assert not result.ok
    assert real.read_bytes() == b'earlier'


def test_the_result_is_only_reported_after_the_file_was_read_back(tmp_path):
    staged = staged_file(tmp_path)
    destination = tmp_path / 'answer.pdf'
    result = artifact.finalise_exclusive(staged, destination, 'pdf')
    assert result.ok
    # The reported digest is the digest of the file that is on disk.
    assert result.sha256 == digest_of(destination.read_bytes())
    assert result.kind == 'pdf'
    assert result.size == len(PDF_BYTES)


def test_a_missing_staged_file_is_refused(tmp_path):
    destination = tmp_path / 'answer.pdf'
    result = artifact.finalise_exclusive(tmp_path / 'nothing.pdf', destination, 'pdf')
    assert not result.ok
    assert not destination.exists()


def test_the_staging_name_is_unique(tmp_path):
    """Two downloads never share a staging path."""
    first = artifact.stage_download(staged_file(tmp_path, name='a.pdf'), tmp_path / 'stage')
    second = artifact.stage_download(staged_file(tmp_path, name='b.pdf'), tmp_path / 'stage')
    assert first != second
    assert first.exists() and second.exists()
