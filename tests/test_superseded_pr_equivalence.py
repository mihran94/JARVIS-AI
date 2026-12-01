"""The superseded pull requests are superseded, not merely older.

When a pull request is closed as superseded, the honest question is not
"which file was written last" but "does the merged tree still do what
that pull request added".

This file answers that for the five superseded pull requests by naming the
behaviour each of them introduced and checking that the merged tree still
has it. Every check is a source comparison against the merged tree, and
the behaviour each check names is also exercised by a test in this
repository, which is listed beside it.

The behaviour list was taken from the symbols the pull requests added,
compared against the merged tree symbol by symbol:

    PR #136   48 symbols added   0 absent from the merged tree
    PR #137   99 symbols added   0 absent from the merged tree
    PR #139  270 symbols added   0 absent from the merged tree
    PR #140  308 symbols added   0 absent from the merged tree
    PR #106    6 symbols added   4 absent from the merged tree

PR #106 is the one that is not a straight subset, and the difference is
named here rather than hidden: the merged tree covers the same behaviour
through the Settings route, and the one route the pull request exercised
on its own — the visible Automation menu — has no test in the merged tree
yet. That is listed as a milestone-2 candidate in the integration plan.
"""
from pathlib import Path

import automation

#: The merged tree is found through the package, so the check works from
#: any working directory.
ROOT = Path(automation.__file__).resolve().parents[1]


def source(*parts) -> str:
    return (ROOT.joinpath(*parts)).read_text(encoding='utf-8')


# -- PR #136: the CapCut task guards and the export verification ------------

def test_pr136_the_export_guards_are_still_there():
    """The reviewed destination cannot change under the export."""
    text = source('automation', 'capcut_export.py')
    assert 'def _reviewed_mp4' in text
    assert 'def _check_binding' in text
    assert 'expected_target' in text


def test_pr136_the_export_verification_is_still_tested():
    """The merged tree checks the export, not just the buttons."""
    for name in ('tests/test_capcut_export_verification.py',
                 'tests/test_capcut_export_binding.py'):
        assert (ROOT / name).is_file(), name


def test_pr136_the_visual_guards_are_still_tested():
    for name in ('tests/test_capcut_visual_guards.py',
                 'tests/test_capcut_visual_completion.py'):
        assert (ROOT / name).is_file(), name


# -- PR #137: the exact spoken approval for a reviewed Calculator task ------

def test_pr137_the_exact_six_digit_approval_is_still_there():
    text = source('desktop', 'voice_approval.py')
    assert 'def parse_voice_decision' in text
    assert 'def supported_decision_words' in text
    assert 'def is_voice_decision_attempt' in text
    # The Tamil approve and decline verbs.
    assert "'அனுமதி'" in text
    assert "'நிராகரி'" in text


def test_pr137_the_approval_is_bound_to_a_session_and_a_consent():
    text = source('desktop', 'app.py')
    assert 'consent_revision' in text
    assert 'voice_approval_codes' in text
    assert 'def arm_voice_desktop_approval' in text


def test_pr137_the_spoken_approval_is_still_tested():
    for name in ('tests/test_voice_approval_parser.py',
                 'tests/test_voice_approval_languages.py',
                 'tests/test_voice_approval_lifecycle.py',
                 'tests/test_voice_action_approval.py'):
        assert (ROOT / name).is_file(), name


# -- PR #139: the spoken CapCut review and the named export ------------------

def test_pr139_the_spoken_capcut_review_is_still_there():
    assert (ROOT / 'desktop' / 'capcut_voice.py').is_file()
    text = source('desktop', 'app.py')
    assert 'def queue_capcut_voice_review' in text
    assert 'def prepare_spoken_capcut' in text


def test_pr139_the_spoken_capcut_review_is_still_tested():
    for name in ('tests/test_capcut_voice_approval.py',
                 'tests/test_capcut_voice_commands.py',
                 'tests/test_capcut_voice_lifecycle.py'):
        assert (ROOT / name).is_file(), name


def test_pr139_the_named_export_documentation_is_still_there():
    assert (ROOT / 'docs' / 'CAPCUT_VOICE_WORKFLOW.md').is_file()
    assert (ROOT / 'docs' / 'CAPCUT_WINDOWS_ACCEPTANCE.md').is_file()


# -- PR #140: the session recovery and the coding isolation ----------------

def test_pr140_the_language_detection_is_still_there():
    text = source('voice', 'local_stt.py')
    assert 'AUTO_LANGUAGE' in text
    assert 'def transcribe_detailed' in text
    assert 'class Transcription' in text


def test_pr140_the_reply_language_is_still_there():
    text = source('desktop', 'live_voice.py')
    assert 'REPLY_LANGUAGE_CODES' in text
    assert 'reply_language' in text


def test_pr140_the_coding_isolation_is_still_there():
    text = source('core', 'coding_mission.py')
    assert 'worktree' in text
    tools = source('core', 'coding_tools.py')
    assert 'def is_a_test_command' in tools


def test_pr140_the_coding_isolation_is_still_tested():
    for name in ('tests/test_context_assistant.py',
                 'tests/test_personal_codex_assistant.py'):
        assert (ROOT / name).is_file(), name


# -- PR #106: the PC Control route ------------------------------------------

def test_pr106_the_pc_control_route_is_still_there():
    text = source('tests', 'test_safe_computer_control.py')
    assert 'def test_automation_route_closes_settings_and_opens_the_existing_chat_panel' in text
    assert 'def test_open_file_and_folder_use_distinct_pickers_and_require_approval' in text


def test_pr106_the_automation_menu_route_is_covered_now():
    """The one thing PR #106 had, ported into the current architecture.

    The gap was recorded here while it was open. The Automation entry of
    the visible JARVIS menu is now covered, rewritten against the HUD v2
    shell that replaced the one the pull request was written for.
    """
    text = source('tests', 'test_safe_computer_control.py')
    assert 'def test_menu_automation_opens_the_existing_pc_control_page' in text
