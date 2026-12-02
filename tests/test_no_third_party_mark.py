"""The Mark LVII plugin is not part of JARVIS M-CORE, and must not come back.

WHAT THIS IS
    The owner has decided that the Mark LVII plugin, its bridge and the
    licensed third-party code behind it are **not** part of this project:

    * pull request #143, "Add the Mark LVII bridge, its plugin and the
      CC BY-NC licence review", is closed and stays closed;
    * pull request #91 carries the same work and is **not** to be ported;
    * no Mark LVII plugin folder, no bridge script, no reactor adapted
      from Mark LVII, and no CC BY-NC licence file go into this tree.

    A decision that is only written down can be undone by accident. This
    file makes it a rule the suite keeps: if any of that comes back, the
    run fails and says why.

WHAT IS NOT AFFECTED
    Everything else in JARVIS M-CORE is untouched by this. The Sci-Fi
    HUD v2 and the English M-CORE interface stay as they are, and the
    independent capabilities stay independent.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: The files and folders that must never be in this tree.
EXCLUDED = (
    'integrations/mark',
    'scripts/mark_bridge.py',
    'desktop/mark_reactor.py',
    'licenses/Mark-LVII.CC-BY-NC-4.0.txt',
    'licenses/Mark-LVII.CC-BY-NC-4.0',
    'agents/mark_lvii.py',
)

#: The words that mean the third-party work has come back.
MARKED_WORDS = (
    'Mark LVII by FatihMakes',
    'Mark-LVII.CC-BY-NC-4.0',
    'adapted from mark lvii',
)


def test_the_mark_plugin_and_its_bridge_are_not_in_the_tree():
    """None of the excluded files or folders is here."""
    present = [name for name in EXCLUDED if (ROOT / name).exists()]
    assert not present, (
        'The Mark LVII plugin and its bridge are excluded from JARVIS M-CORE '
        f'(pull request #143 is closed): {present} must not be in the tree.')


def test_no_source_file_carries_the_mark_lvii_attribution():
    """No code file claims to be adapted from the Mark LVII plugin.

    The documents that *record* the exclusion are allowed to name it —
    that is how the decision is kept visible. What must not come back is
    the code itself.
    """
    offenders = []
    for path in ROOT.rglob('*'):
        if not path.is_file() or '.git' in path.parts:
            continue
        if path.suffix.lower() not in ('.py', '.ps1', '.js', '.cmd', '.bat'):
            continue
        if path.name == 'test_no_third_party_mark.py':
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='replace').casefold()
        except OSError:
            continue
        for word in MARKED_WORDS:
            if word.casefold() in text:
                offenders.append(f'{path.relative_to(ROOT)} ({word})')
    assert not offenders, (
        'The Mark LVII third-party code is excluded from JARVIS M-CORE '
        f'(pull request #143 is closed): {offenders}')


def test_the_exclusion_is_written_down():
    """The decision is in the documents, so it is not only in a test."""
    document = ROOT / 'docs' / 'NEXT_DEVELOPMENT_TASKS_2026_12_01.md'
    assert document.is_file(), document
    text = document.read_text(encoding='utf-8').casefold()
    assert 'mark lvii' in text
    assert '143' in text
    assert 'exclude' in text or 'not integrated' in text or 'never' in text
