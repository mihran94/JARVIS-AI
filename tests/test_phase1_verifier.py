"""The Phase 1 source verification has to point at files that are there.

PR #103 added the Phase 1 suite to the Windows verifier. These checks are
about the suite itself: that every file it names exists, that it covers
the HUD and the Settings, and that a suite which was asked for is never
quietly skipped.

These tests do not need Qt, so they run on a machine with no display
stack and in CI.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'verify_windows.py'


def load_verifier():
    spec = importlib.util.spec_from_file_location('verify_windows', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_phase1_file_is_really_there():
    module = load_verifier()
    assert module.PHASE1_TESTS
    for name in module.PHASE1_TESTS:
        assert (ROOT / name).is_file(), name


def test_the_phase1_suite_covers_the_hud_and_the_settings():
    module = load_verifier()
    assert 'tests/test_mcore_hud.py' in module.PHASE1_TESTS
    assert 'tests/test_settings_views.py' in module.PHASE1_TESTS


def test_the_default_suite_is_still_the_quick_one():
    module = load_verifier()
    assert module.DEFAULT_TESTS == (
        'tests/test_omega.py', 'tests/test_mark_lvii_assistant.py')


def test_a_requested_suite_is_not_skipped_when_pytest_is_missing(monkeypatch, capsys):
    """A suite the owner asked for must fail loudly, not pass quietly."""
    module = load_verifier()
    real_find_spec = module.importlib.util.find_spec

    def find_spec(name, *args, **kwargs):
        # Only pytest is made unavailable. Everything else keeps working,
        # because the test framework looks modules up as well.
        if name == 'pytest':
            return None
        return real_find_spec(name, *args, **kwargs)

    monkeypatch.setattr(module.subprocess, 'call', lambda *args, **kwargs: 0)
    monkeypatch.setattr(module.importlib.util, 'find_spec', find_spec)
    assert module.run_checks(phase1=True) == 1
    assert 'FAIL' in capsys.readouterr().out
    assert module.run_checks() == 0
    assert 'SKIP' in capsys.readouterr().out

def test_phase1_runs_diagnosis_startup_and_requested_suite_with_exit_status(monkeypatch):
    module = load_verifier()
    monkeypatch.setattr(module.importlib.util, 'find_spec', lambda name: object())
    monkeypatch.setattr(module.sys, 'argv', ['verify_windows.py', '--phase1'])
    for expected in (0, 5):
        calls = []

        def run(args, *, cwd, env):
            calls.append(args[1:])
            assert env['QT_QPA_PLATFORM'] == 'offscreen'
            return expected if args[1:3] == ['-m', 'pytest'] else 0

        monkeypatch.setattr(module.subprocess, 'call', run)
        assert module.main() == expected
        assert calls[:2] == [
            ['scripts/diagnose.py'],
            ['scripts/launch.py', '--dev-data', '--smoke-test'],
        ]
        assert calls[2][:4] == ['-m', 'pytest', '-q', '--basetemp']
        assert tuple(calls[2][5:]) == module.PHASE1_TESTS
