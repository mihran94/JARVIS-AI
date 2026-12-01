"""Run the source half of the Windows acceptance sheet and print the evidence.

The acceptance sheet for this project
(`docs/WINDOWS_ACCEPTANCE_HANDOFF_2026_12_01.md`) is a list of observations
that a person makes on the owner's machine. Some of those observations need
a human, a microphone, a speaker and a provider account. The rest of them
are decided by the source, and those are what this script runs.

WHAT THIS SCRIPT DOES
    * records the environment facts the sheet asks for: the commit, the
      Windows version, the browsers and the audio devices that are present,
    * runs the source checks behind each automated row of the sheet,
    * prints one line per row with PASS, FAIL, PARTIAL, NOT RUN or BLOCKED,
      and never anything else,
    * writes the same table to a Markdown file the owner can keep.

WHAT THIS SCRIPT IS NOT
    It is not physical acceptance. A microphone that is listed is not a
    microphone that was heard, and a provider that is configured is not a
    provider that answered. Every row that needs a person, a mouth or a
    network account is reported as NOT RUN, with the reason, and it stays
    that way until a person runs it and writes the result down.

Usage:
    VERIFY_JARVIS.cmd --acceptance
    VERIFY_JARVIS.cmd --acceptance --report docs/WINDOWS_ACCEPTANCE_RESULTS.md
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]

#: The five verdicts the sheet allows. Nothing else is ever printed.
PASS = 'PASS'
FAIL = 'FAIL'
PARTIAL = 'PARTIAL'
NOT_RUN = 'NOT RUN'
BLOCKED = 'BLOCKED'

#: One row of the sheet, and the source checks that decide it.
#:
#: ``sheet`` is the section of the acceptance sheet the row belongs to.
#: ``targets`` are the test files whose result is the evidence. A row with
#: no targets needs a person, and is never given a verdict by this script.
ROWS = (
    # -- 1. The browser agent ------------------------------------------------
    {
        'id': '1.1',
        'section': 'The browser agent',
        'row': 'The request is understood, in Tamil, Tanglish and English, and a '
               'request that names no provider is refused.',
        'targets': ('tests/test_provider_workflow.py', 'tests/test_provider_browser.py',
                    'tests/test_three_language_voice.py'),
    },
    {
        'id': '1.2',
        'section': 'The browser agent',
        'row': 'Nothing reaches the browser before the spoken approval, and the '
               'code only works once, in its own session, before it expires.',
        'targets': ('tests/test_provider_approval.py', 'tests/test_voice_approval_parser.py',
                    'tests/test_voice_approval_languages.py'),
    },
    {
        'id': '1.3',
        'section': 'The browser agent',
        'row': 'The answer that comes back is the provider\'s real answer to this '
               'question, and a second question gets a second answer.',
        'targets': ('tests/test_provider_session_live.py',),
    },
    {
        'id': '1.4',
        'section': 'The browser agent',
        'row': 'The artifact is reviewed, saved without replacing anything, and '
               'read back before it is reported.',
        'targets': ('tests/test_provider_artifact.py',),
    },
    {
        'id': '1.5',
        'section': 'The browser agent',
        'row': 'The boundaries hold: a sign-in is refused, a human check stops the '
               'request, Emergency Stop ends it, and the window closes cleanly.',
        'targets': ('tests/test_provider_browser.py', 'tests/test_browser_control.py',
                    'tests/test_browser_approval_regression.py'),
    },
    # -- 2. The voice agent --------------------------------------------------
    {
        'id': '2a',
        'section': 'The voice agent',
        'row': 'The wake words, the local and Live voice stacks and the voice '
               'panel behave as the interface says.',
        'targets': ('tests/test_voice.py', 'tests/test_voice_panel.py',
                    'tests/test_local_wake.py', 'tests/test_live_voice.py'),
    },
    {
        'id': '2b',
        'section': 'The voice agent',
        'row': 'The reply language follows the owner: Tamil, Tanglish and English '
               'are answered in the language that was asked in.',
        'targets': ('tests/test_language_policy.py', 'tests/test_tanglish.py',
                    'tests/test_voice_models.py', 'tests/test_three_language_voice.py'),
    },
    {
        'id': '2c',
        'section': 'The voice agent',
        'row': 'Interrupt stops the playback without cancelling the task, and '
               'Emergency Stop ends everything at once.',
        'targets': ('tests/test_voice_barge_in.py', 'tests/test_voice_action_approval.py',
                    'tests/test_voice_approval_lifecycle.py', 'tests/test_voice_echo_guard.py'),
    },
    {
        'id': '2d',
        'section': 'The voice agent',
        'row': 'The session recovers from a lost or replaced microphone and from a '
               'network drop, and the microphone consent is still asked for.',
        'targets': ('tests/test_voice_tasks.py', 'tests/test_native_speech_contract.py',
                    'tests/test_hidden_wake_review_session.py', 'tests/test_speech.py'),
    },
    # -- 3. The Windows PC agent ---------------------------------------------
    {
        'id': '3',
        'section': 'The Windows PC agent',
        'row': 'The calculation becomes a review, the permission check refuses when '
               'PC control is off, and cancelling leaves nothing behind.',
        'targets': ('tests/test_windows_acceptance.py', 'tests/test_windows_automation.py',
                    'tests/test_app_control.py', 'tests/test_safe_computer_control.py'),
    },
    # -- 4. The CapCut agent -------------------------------------------------
    {
        'id': '4a',
        'section': 'The CapCut agent',
        'row': 'The visual trim, the review and the spoken approval of the CapCut '
               'action are bounded and bound to the window that was reviewed.',
        'targets': ('tests/test_capcut_visual.py', 'tests/test_capcut_visual_guards.py',
                    'tests/test_capcut_voice_approval.py'),
    },
    {
        'id': '4b',
        'section': 'The CapCut agent',
        'row': 'The export resolves the exact path, refuses to overwrite, and the '
               'voice commands are spoken, paged and declined correctly.',
        'targets': ('tests/test_capcut_export_binding.py', 'tests/test_capcut_export_verification.py',
                    'tests/test_capcut_voice_commands.py', 'tests/test_capcut_voice_lifecycle.py'),
    },
    # -- 5. The coding agent -------------------------------------------------
    {
        'id': '5',
        'section': 'The coding agent',
        'row': 'The project is inspected, the plan is shown first, the change is made '
               'in an isolated worktree, and the test command is approved separately.',
        'targets': ('tests/test_coding_mission.py', 'tests/test_coding_mission_desktop.py',
                    'tests/test_coding_workspace.py', 'tests/test_coding_tools.py',
                    'tests/test_project_inspection.py', 'tests/test_development_workflow.py'),
    },
    # -- 6. The phone and remote control --------------------------------------
    {
        'id': '6',
        'section': 'The phone and remote control',
        'row': 'The pairing, the authenticated command, the review, the revocation and '
               'the pinned certificate are enforced by the bridge.',
        'targets': ('tests/test_bridge_pairing.py', 'tests/test_bridge_certificate.py',
                    'tests/test_bridge_protocol.py', 'tests/test_bridge_server.py',
                    'tests/test_bridge_review.py', 'tests/test_bridge_endpoints.py',
                    'tests/test_bridge_listener.py', 'tests/test_bridge_peers.py',
                    'tests/test_persistent_pairing.py', 'tests/test_mobile_remote_source.py',
                    'tests/test_pwa_javascript.py'),
    },
    # -- 7. Stability and performance ----------------------------------------
    {
        'id': '7a',
        'section': 'Stability and performance',
        'row': 'The M-CORE HUD contract, the motion modes and the reliability '
               'baseline hold, and the HUD is the interface that is preserved.',
        'targets': ('tests/test_mcore_hud_contract.py', 'tests/test_hud.py',
                    'tests/test_hud_economy.py', 'tests/test_mcore_design_upgrade.py',
                    'tests/test_reliability_baseline.py'),
    },
    {
        'id': '7b',
        'section': 'Stability and performance',
        'row': 'The review can be paged with the voice, and the code and the buttons '
               'stay on screen while it is paged.',
        'targets': ('tests/test_voice_review_navigation.py',),
    },
    {
        'id': '7c',
        'section': 'Stability and performance',
        'row': 'The Emergency Stop invalidates the waiting approval and answers inside '
               'its budget, with work in flight. This is the source-level number; '
               'the physical one is measured by the owner.',
        'targets': ('tests/test_emergency_stop_latency.py',),
    },
)

#: The rows of the sheet that need a person, a microphone, a speaker, a real
#: provider account or a real phone. They are never given a verdict here.
PHYSICAL_ROWS = (
    ('1.1', 'A spoken Tamil, Tanglish and English request reaches a real provider.'),
    ('1.2', 'A spoken approval with the real code, in the real voice session.'),
    ('1.3', 'The real provider\'s answer, read from the real browser window.'),
    ('1.4', 'A real download, opened and checked by hand.'),
    ('1.5', 'A real sign-in page, a real human check, a real window close.'),
    ('2', 'A real microphone, a real speaker, a real unplug and a real network drop.'),
    ('3', 'The real Calculator, the real Notepad, and the real Tamil file.'),
    ('4', 'The real CapCut project, the real trim and the real MP4 export.'),
    ('5', 'A real pull request against a real repository.'),
    ('6', 'A real iPhone, pairing and a revoked phone.'),
    ('7', 'One hour of real runtime, with the real CPU and RAM readings.'),
)


# ── the environment facts the sheet asks for ─────────────────────────────────

def git(*args):
    """A git command from the repository, or '' when it cannot be run."""
    try:
        result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True,
                                text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ''
    return result.stdout.strip() if result.returncode == 0 else ''


def windows_facts():
    """The Windows version, the build and the machine."""
    facts = {'system': platform.system(), 'release': platform.release(),
             'machine': platform.node()}
    try:
        import winreg
    except ImportError:
        return facts
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r'SOFTWARE\Microsoft\Windows NT\CurrentVersion') as key:
            for name, field in (('ProductName', 'product'), ('Caption', 'caption'),
                                ('DisplayVersion', 'display_version'),
                                ('CurrentBuild', 'build'), ('UBR', 'update')):
                try:
                    facts[field] = winreg.QueryValueEx(key, name)[0]
                except OSError:
                    pass
    except OSError:
        pass
    # The product name is the one the owner reads on the About page.
    facts['product'] = facts.get('product') or facts.get('caption') or 'Windows'
    return facts


def file_version(path):
    """The product version of a Windows executable, or ''.

    The version resource is read through PowerShell, which is present on
    every Windows machine and needs no extra package.
    """
    try:
        result = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-Command',
             f"(Get-Item -LiteralPath '{path}').VersionInfo.ProductVersion"],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ''
    return result.stdout.strip() if result.returncode == 0 else ''


def browsers():
    """The installed browsers, their paths and their versions."""
    found = {}
    roots = [os.environ.get('ProgramFiles', ''), os.environ.get('ProgramFiles(x86)', ''),
             os.environ.get('LOCALAPPDATA', '')]
    names = {'chrome.exe': 'Chrome', 'msedge.exe': 'Edge', 'firefox.exe': 'Firefox'}
    for root in roots:
        if not root:
            continue
        for folder in ('', 'Google\\Chrome\\Application', 'Microsoft\\Edge\\Application',
                       'Mozilla\\Firefox'):
            for binary, label in names.items():
                candidate = Path(root) / folder / binary
                if candidate.is_file() and label not in found:
                    found[label] = {'path': str(candidate),
                                    'version': file_version(str(candidate))}
    return found


def audio_devices():
    """The audio inputs and outputs the machine has."""
    try:
        import sounddevice
    except Exception:
        return {'inputs': [], 'outputs': [], 'available': False}
    inputs, outputs = [], []
    try:
        for device in sounddevice.query_devices():
            if device.get('max_input_channels', 0) > 0:
                inputs.append(device['name'])
            if device.get('max_output_channels', 0) > 0:
                outputs.append(device['name'])
    except Exception:
        return {'inputs': [], 'outputs': [], 'available': False}
    return {'inputs': sorted(set(inputs)), 'outputs': sorted(set(outputs)),
            'available': True}


def environment():
    """Everything the sheet asks for before anything else is run."""
    return {
        'commit': git('rev-parse', 'HEAD'),
        'branch': git('rev-parse', '--abbrev-ref', 'HEAD'),
        'dirty': bool(git('status', '--porcelain')),
        'windows': windows_facts(),
        'python': platform.python_version(),
        'browsers': browsers(),
        'audio': audio_devices(),
    }


# ── running the source checks ────────────────────────────────────────────────

_SUMMARY = re.compile(r'^=+\s*(.*?)\s*=+\s*$', re.MULTILINE)
_COUNT = re.compile(r'(\d+)\s+(passed|failed|error|errors|skipped)')
_SKIP_LINE = re.compile(r'^SKIPPED \[\d+\] .*?:\d+: (.*)$', re.MULTILINE)


def _skip_reasons(output, limit=3, width=90):
    """The reasons the checks were skipped, in the owner's words.

    The reason a test gives is often one long sentence with a temporary
    path in the middle of it, so it is cut to its first sentence and to a
    readable length.
    """
    reasons = []
    for reason in _SKIP_LINE.findall(output):
        reason = reason.strip()
        if not reason:
            continue
        # The first sentence is the reason; the rest is usually a path.
        sentence = re.split(r'(?<=[.])\s', reason, maxsplit=1)[0].strip()
        if len(sentence) > width:
            sentence = sentence[:width].rstrip() + '...'
        if sentence and sentence not in reasons:
            reasons.append(sentence)
        if len(reasons) >= limit:
            break
    return '; '.join(reasons)


def has_pytest(python):
    """Whether this interpreter can run the test suite."""
    try:
        result = subprocess.run(
            [python, '-c', 'import pytest, sys; sys.exit(0)'],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _candidate_pythons():
    """The Python interpreters on this machine, most specific first."""
    seen = []
    paths = os.environ.get('PATH', '').split(os.pathsep)
    paths.insert(0, str(ROOT / '.venv' / 'Scripts'))
    paths.append(os.path.dirname(sys.executable))
    for entry in paths:
        if not entry:
            continue
        for name in ('python.exe', 'python3.exe'):
            candidate = Path(entry) / name
            if candidate.is_file() and str(candidate) not in seen:
                seen.append(str(candidate))
    return seen


def checkout_site_packages():
    """The checkout's own `.venv` packages, when there is a `.venv`."""
    packages = ROOT / '.venv' / 'Lib' / 'site-packages'
    return str(packages) if packages.is_dir() else ''


def test_interpreter():
    """The interpreter that runs the checks, and the path it needs.

    The repository's own `.venv` is preferred: `setup.cmd` creates it and
    installs the runtime dependencies into it. That `.venv` does not carry
    the test dependencies, because `setup.cmd` does not install
    `requirements-dev.txt`. When another Python on the machine already has
    pytest, that one is used, and the checkout's `.venv` packages are put
    on the path so the runtime dependencies are the ones the checkout
    pins. Nothing is installed: the script only looks for an interpreter
    that already exists.

    Returns (interpreter, extra path). The interpreter is '' when no
    Python with pytest could be found.
    """
    packages = checkout_site_packages()
    own_venv = str(ROOT / '.venv' / 'Scripts' / 'python.exe')
    if Path(own_venv).is_file() and has_pytest(own_venv):
        return own_venv, ''
    if has_pytest(sys.executable):
        # The checkout's packages still win over the interpreter's own.
        return sys.executable, packages
    for candidate in _candidate_pythons():
        if has_pytest(candidate):
            return candidate, packages
    return '', ''


def _environment():
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    for name in ('JARVIS_AZURE_LIVE_AUDIO', 'JARVIS_BROWSER_ACCEPTANCE', 'GITHUB_ACTIONS'):
        env.pop(name, None)
    return env


def run_targets(targets, scratch, name='row', python=None, extra_path='', extra_env=None):
    """Run one row's tests and report the verdict and the counts.

    A row is PASS when every test that ran passed. A skipped test is
    counted and reported, because a skip is not a pass. A row is FAIL when
    a test failed, and BLOCKED when the checks could not be run at all.
    """
    env = _environment()
    env.update(LOCALAPPDATA=str(scratch / 'app-data'), TEMP=str(scratch),
               TMP=str(scratch), JARVIS_DEVELOPMENT_PROFILE=uuid4().hex[:24])
    if extra_path:
        existing = env.get('PYTHONPATH', '')
        env['PYTHONPATH'] = f'{extra_path}{os.pathsep}{existing}' if existing else extra_path
    if extra_env:
        env.update(extra_env)
    # Pytest creates its base temporary directory with a plain mkdir, so the
    # directory above it has to exist before it starts.
    (scratch / 'tests').mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [python or sys.executable, '-m', 'pytest', '-q', '--tb=no', '-rf', '-rs',
         '-p', 'no:cacheprovider', '--basetemp', str(scratch / 'tests' / name), *targets],
        cwd=ROOT, env=env, capture_output=True, text=True)
    output = (result.stdout or '') + (result.stderr or '')
    counts = {}
    for count, label in _COUNT.findall(output):
        label = label.rstrip('s')
        counts[label] = counts.get(label, 0) + int(count)
    if result.returncode not in (0, 1) and not counts:
        return BLOCKED, 'the checks could not be run', output
    if counts.get('failed') or counts.get('error'):
        return FAIL, f"{counts.get('failed', 0)} failed, {counts.get('error', 0)} error", output
    if not counts.get('passed'):
        return BLOCKED, 'no test ran', output
    note = f"{counts['passed']} passed"
    if counts.get('xfailed'):
        note += f", {counts['xfailed']} expected-failure"
    if counts.get('skipped'):
        # A skipped check is a check that was not observed, so the row is
        # not a full pass. It is PARTIAL, and the reason is written down.
        reasons = _skip_reasons(output)
        note += f", {counts['skipped']} skipped"
        if reasons:
            note += f" ({reasons})"
        return PARTIAL, note, output
    return PASS, note, output


def verdict_for(row, scratch, python=None, extra_path=''):
    """Run one row and return its verdict, its note and its output."""
    missing = [target for target in row['targets'] if not (ROOT / target).is_file()]
    if missing:
        return BLOCKED, 'no test file for this row in this tree', ''
    extra_env = {}
    measurement = scratch / 'emergency_stop.json'
    if row['id'] == '7c':
        extra_env['JARVIS_STOP_MEASUREMENT'] = str(measurement)
    try:
        verdict, note, output = run_targets(row['targets'], scratch,
                                            name=row['id'].replace('.', '-'),
                                            python=python, extra_path=extra_path,
                                            extra_env=extra_env)
    except OSError as error:
        return BLOCKED, f'could not start the checks: {error}', ''
    if row['id'] == '7c' and measurement.is_file():
        try:
            numbers = json.loads(measurement.read_text(encoding='utf-8'))
            note += (f", Emergency Stop {numbers['emergency_stop_ms']} ms "
                     f"of a {numbers['budget_ms']} ms budget")
        except (OSError, ValueError, KeyError):
            pass
    return verdict, note, output


# ── the report ───────────────────────────────────────────────────────────────

def build_report(results, env, elapsed):
    """The Markdown table, the environment facts and the honest summary."""
    browsers = env.get('browsers') or {}
    browser_line = ', '.join(
        f"{name} {info.get('version') or 'version unknown'}"
        for name, info in sorted(browsers.items())) or 'none found'
    lines = ['# Windows acceptance results',
             '',
             'Generated by `VERIFY_JARVIS.cmd --acceptance` '
             '(`scripts/windows_acceptance.py`).',
             '',
             'Every row is one line of the acceptance sheet. The verdict is '
             '**PASS**, **FAIL**, **PARTIAL**, **NOT RUN** or **BLOCKED**, and a '
             'row is never given a verdict that was not observed.',
             '',
             '**PASS** means every check of that row ran and passed. **PARTIAL** '
             'means every check that ran passed, but one or more of them was '
             'skipped, so a scenario was not observed; the reason is written '
             'down next to the verdict. **FAIL** means a check failed. '
             '**BLOCKED** means the checks could not be run at all. **NOT RUN** '
             'means the row needs a person, a microphone, a provider account, a '
             'CapCut project, an iPhone or an hour of runtime.',
             '']
    lines += ['## The environment', '',
              f"- Commit: `{env['commit'] or 'unknown'}`",
              f"- Branch: `{env['branch'] or 'unknown'}`",
              f"- Working tree: {'modified' if env['dirty'] else 'clean'}",
              f"- Windows: {env['windows'].get('product', 'Windows')} "
              f"{env['windows'].get('display_version', '')} "
              f"(build {env['windows'].get('build', '?')}.{env['windows'].get('update', '?')})",
              f"- Machine: {env['windows'].get('machine', platform.node())}",
              f"- Python: {env['python']}",
              f"- Checks run with: `{env.get('pytest_python') or 'no pytest interpreter found'}`",
              f"- Checkout packages on the path: "
              f"`{env.get('pytest_extra_path') or 'none'}`",
              f"- Browsers: {browser_line}",
              f"- Microphone inputs: {', '.join(env['audio']['inputs']) or 'none found'}",
              f"- Speaker outputs: {', '.join(env['audio']['outputs']) or 'none found'}",
              f"- Elapsed: {elapsed:.0f} s",
              '']
    lines += ['## The source rows', '',
              '| Row | Sheet section | What it checks | Verdict | Evidence |',
              '| --- | --- | --- | --- | --- |']
    for row in ROWS:
        verdict, note = results[row['id']]
        lines.append(f"| {row['id']} | {row['section']} | {row['row']} | "
                     f"**{verdict}** | {note} |")
    lines += ['', '## The rows that need a person', '',
              'These are **NOT RUN**. A source check cannot stand in for a real '
              'microphone, a real speaker, a real provider account, a real CapCut '
              'project, a real iPhone or an hour of real runtime. Each one stays '
              'NOT RUN until a person runs it and writes down what was seen.', '',
              '| Row | What a person has to do | Verdict |',
              '| --- | --- | --- |']
    for identifier, description in PHYSICAL_ROWS:
        lines.append(f'| {identifier} | {description} | **{NOT_RUN}** |')
    lines += ['']
    return '\n'.join(lines)


def summary_counts(results):
    counts = {PASS: 0, FAIL: 0, PARTIAL: 0, NOT_RUN: 0, BLOCKED: 0}
    for verdict, _ in results.values():
        counts[verdict] = counts.get(verdict, 0) + 1
    counts[NOT_RUN] = len(PHYSICAL_ROWS)
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', default='', help='write the Markdown table here')
    parser.add_argument('--json', default='', help='write the raw results as JSON here')
    args = parser.parse_args(argv)

    env = environment()
    python, extra_path = test_interpreter()
    env['pytest_python'] = python or ''
    env['pytest_extra_path'] = extra_path
    print('Windows acceptance — source rows', flush=True)
    print(f"Commit: {env['commit'] or 'unknown'}  ({env['branch'] or 'unknown'})", flush=True)
    if python:
        print(f'Checks run with: {python}', flush=True)
        if extra_path:
            print(f'Checkout packages on the path: {extra_path}', flush=True)
    else:
        print('No Python with pytest was found on this machine. The source rows '
              'are BLOCKED; install requirements-dev.txt into the checkout.',
              flush=True)

    results = {}
    failed_rows = []
    started = time.monotonic()
    with TemporaryDirectory(prefix='jarvis-acceptance-') as scratch_name:
        scratch = Path(scratch_name)
        if not python:
            for row in ROWS:
                results[row['id']] = (BLOCKED, 'pytest is unavailable on this machine')
        else:
            for row in ROWS:
                verdict, note, _ = verdict_for(row, scratch, python, extra_path)
                results[row['id']] = (verdict, note)
                print(f"  {row['id']:<4} {verdict:<9} {note}", flush=True)
                if verdict == FAIL:
                    failed_rows.append(row['id'])

    elapsed = time.monotonic() - started
    counts = summary_counts(results)
    print('', flush=True)
    print(f"PASS {counts[PASS]}   FAIL {counts[FAIL]}   PARTIAL {counts[PARTIAL]}   "
          f"NOT RUN {counts[NOT_RUN]}   BLOCKED {counts[BLOCKED]}", flush=True)
    print('The NOT RUN rows need a person, a real microphone, a real provider '
          'account or an hour of real runtime. They are not failures and they '
          'are not passes.', flush=True)

    if args.report:
        report = Path(args.report)
        if not report.is_absolute():
            report = ROOT / report
        report.parent.mkdir(parents=True, exist_ok=True)
        # The repository stores every file with Unix line endings, so the
        # report is written that way and the source manifest keeps holding.
        with open(report, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(build_report(results, env, elapsed))
        print(f'Report written to {report}', flush=True)
    if args.json:
        payload = {'environment': env,
                   'results': {key: {'verdict': verdict, 'evidence': note}
                               for key, (verdict, note) in results.items()}}
        destination = Path(args.json)
        if not destination.is_absolute():
            destination = ROOT / destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        print(f'Raw results written to {destination}', flush=True)

    return 1 if failed_rows else 0


if __name__ == '__main__':
    raise SystemExit(main())
