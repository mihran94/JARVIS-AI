"""One-shot, read-only live acceptance collector for the owner's own PC.

WHAT THIS IS
    One command that gathers everything which can be observed on the
    owner's own machine without a person in the loop, and writes it to one
    JSON file that can be attached to the pull request.

WHAT THIS IS NOT
    * It never installs anything, never launches JARVIS for the owner,
      never reads a credential and never writes over an existing file.
    * It never claims a live result. A row it cannot observe is written as
      BLOCKED or NOT RUN with the reason, never as PASS.
    * It never records a secret. A service is reported as connected or not,
      never by its account name, and never by its token.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# The Qt platform is chosen before Qt is loaded, so the sweep never puts a
# window on the owner's screen while the collector runs.
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

#: The packages the application needs, and the one the owner approved on
#: 3 December 2026 so that named IANA zones work on Windows.
DEPENDENCIES = ('pytest', 'PySide6', 'httpx', 'psutil', 'pypdf', 'playwright',
                 'keyring', 'tzdata', 'numpy', 'qrcode')

#: The backends behind the pages, checked for reachability.
BACKENDS = ('core.mission', 'core.mission_tools', 'core.coding_mission',
            'core.coding_agent', 'core.downloads', 'core.knowledge',
            'core.local_model', 'core.store', 'core.personal_runtime',
            'core.personal_language', 'core.time_words', 'core.timezones',
            'core.natural_commands', 'core.email_understanding',
            'core.action_history', 'core.reconciliation',
            'core.google.operations', 'core.google.services',
            'desktop.live_voice', 'desktop.browser_control',
            'desktop.capcut_voice', 'desktop.player', 'desktop.documents',
            'video_studio.capcut', 'automation.capcut_export',
            'agents.gateway', 'agents.queue', 'agents.workflows',
            'remote.server', 'remote.pairing', 'security.policy')

#: The live rows that need a person, a phone or a microphone. These are
#: never claimed by this collector.
PHYSICAL_ROWS = (
    ('real phone location', 'A paired foreground iPhone and its permission.'),
    ('voice approval, spoken', 'A working microphone and the spoken six-digit code.'),
    ('speaker output', 'A working speaker to hear the spoken answer.'),
    ('Gemini Live, spoken', 'A working microphone and speaker.'),
    ('CapCut export with audio', 'CapCut installed and a disposable project.'),
)


def _git(*args):
    try:
        result = subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True,
                                text=True, timeout=20)
        return result.stdout.strip() if result.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def host_facts():
    return {
        'platform': platform.platform(),
        'machine': platform.machine(),
        'processor': platform.processor(),
        'python': platform.python_version(),
        'python_executable': sys.executable,
        'commit': _git('rev-parse', 'HEAD'),
        'branch': _git('rev-parse', '--abbrev-ref', 'HEAD'),
        'dirty_tree': bool(_git('status', '--short')),
    }


def dependency_facts():
    import importlib.util
    facts = {}
    for name in DEPENDENCIES:
        try:
            facts[name] = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            facts[name] = False
    return facts


def timezone_facts():
    try:
        from core.timezones import status
        return status()
    except Exception as error:
        return {'error': f'{type(error).__name__}: {error}'}


def source_suite(enabled, timeout):
    """The real source suite, run on the owner's own machine."""
    if not enabled:
        return {'status': 'NOT RUN', 'reason': 'The owner asked for the suite not to be run.'}
    started = time.monotonic()
    try:
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q'],
                                cwd=str(ROOT), capture_output=True, text=True,
                                timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'status': 'FAIL', 'reason': f'The suite did not finish within {timeout} seconds.'}
    except OSError as error:
        return {'status': 'FAIL', 'reason': f'The suite could not be started: {error}'}
    output = (result.stdout or '') + (result.stderr or '')
    passed = failed = skipped = 0
    for line in output.splitlines():
        text = line.strip()
        if ' passed' in text or ' failed' in text or ' error' in text:
            import re
            numbers = re.findall(r'(\d+) (passed|failed|skipped|error)', text)
            for value, label in numbers:
                if label == 'passed':
                    passed = int(value)
                elif label == 'failed':
                    failed = int(value)
                elif label == 'skipped':
                    skipped = int(value)
    summary = ''
    for line in reversed(output.splitlines()):
        if ' passed' in line or ' failed' in line or line.startswith('='):
            summary = line.strip()[:300]
            if summary:
                break
    return {
        'status': 'PASS' if result.returncode == 0 and not failed else 'FAIL',
        'exit_code': result.returncode,
        'passed': passed,
        'failed': failed,
        'skipped': skipped,
        'summary': summary,
        'duration_seconds': round(time.monotonic() - started, 1),
        'note': 'This is the source suite on this machine. It is not physical acceptance.',
    }


def agent_sweep():
    """Every existing agent: does its real class build on this machine."""
    results = []
    try:
        from PySide6.QtWidgets import QApplication
    except Exception as error:
        return [{'name': 'desktop', 'status': 'FAIL', 'detail': f'{type(error).__name__}: {error}'}]
    application = QApplication.instance() or QApplication([])
    from core.local_model import LocalModelStatus, LocalModelSupervisor
    original = LocalModelSupervisor.status
    LocalModelSupervisor.status = lambda self: LocalModelStatus()
    window = None
    try:
        from desktop.app import Window
        window = Window(Path(tempfile.mkdtemp()))
        for name, index in sorted(window.page_indices.items(), key=lambda pair: pair[1]):
            widget = window.pages.widget(index)
            module = type(widget).__module__ if widget is not None else ''
            detail = f'{type(widget).__name__} from {module}' if widget is not None else 'no widget'
            results.append({'name': name, 'status': 'PASS' if widget is not None else 'FAIL',
                            'detail': detail})
        application.processEvents()
    except Exception as error:
        results.append({'name': 'desktop', 'status': 'FAIL',
                        'detail': f'{type(error).__name__}: {error}'})
    finally:
        LocalModelSupervisor.status = original
        if window is not None:
            window.exit_requested = True
            window.close()
            application.processEvents()
            window.deleteLater()
            application.processEvents()
    return results


def backend_sweep():
    """The backends behind the pages, imported for real."""
    results = []
    import importlib
    for name in BACKENDS:
        try:
            importlib.import_module(name)
            results.append({'name': name, 'status': 'PASS', 'detail': 'imported'})
        except Exception as error:
            results.append({'name': name, 'status': 'FAIL',
                            'detail': f'{type(error).__name__}: {error}'})
    return results


def feature_facts():
    """The new parts: language, time zone, reconciliation and history."""
    facts = {}
    try:
        from core.action_history import unified_rows
        from core.reconciliation import Reconciler
        from core.store import Store
        store = Store(Path(tempfile.mkdtemp()) / 'history.sqlite3')
        facts['unified_history_rows'] = len(unified_rows(store))
        facts['reconciliation_pending'] = len(Reconciler(store).pending())
    except Exception as error:
        facts['error'] = f'{type(error).__name__}: {error}'
    try:
        from core.personal_language import LANGUAGES, notification
        facts['languages'] = list(LANGUAGES)
        facts['notification_sample'] = {
            language: notification('departure', language, title='Clinic', minutes=25)
            for language in LANGUAGES}
    except Exception as error:
        facts['language_error'] = f'{type(error).__name__}: {error}'
    try:
        from core.time_words import find_when
        facts['voice_samples'] = {
            'english': find_when('remind me tomorrow at 9 AM to call the clinic'),
            'tamil': find_when('நாளை காலை 9 மணிக்கு clinic கு call பண்ண'),
            'tanglish': find_when('naalai 9 la clinic ku call pannunga solunga'),
        }
    except Exception as error:
        facts['voice_error'] = f'{type(error).__name__}: {error}'
    try:
        from core.email_understanding import body_text, html_to_text
        facts['html_email_readable'] = bool(
            html_to_text('<p>Meeting tomorrow at 9</p><table><tr><td>Clinic</td></tr></table>'))
        facts['html_email_body'] = body_text({'mimeType': 'text/html',
                                               'body': {'data': 'PGI8TWVldGluZyB0b21vcnJvdyBhdCA5PC9wPg=='}})
    except Exception as error:
        facts['email_error'] = f'{type(error).__name__}: {error}'
    return facts


def google_facts():
    """Which services hold a local grant. No account name, no token."""
    facts = {'connected_services': [], 'note': 'Read from the local grant metadata only.'}
    try:
        from core.google.accounts import GoogleAccounts, GoogleService
        from core.store import Store
        store = Store(Path(tempfile.mkdtemp()) / 'history.sqlite3')
        accounts = GoogleAccounts(store)
        facts['connected_services'] = sorted(
            service.value for service in GoogleService
            if accounts.connected(service))
        facts['available_services'] = sorted(service.value for service in GoogleService)
    except Exception as error:
        facts['error'] = f'{type(error).__name__}: {error}'
    return facts


def live_rows():
    """The rows this collector cannot observe, and why."""
    rows = []
    for target, reason in PHYSICAL_ROWS:
        rows.append({'target': target, 'status': 'BLOCKED', 'reason': reason})
    rows.append({'target': 'Google account read (Calendar, Tasks, Gmail)',
                  'status': 'NOT RUN',
                  'reason': 'Consent happens in the owner browser. Run the application, connect '
                            'the service, then record the result in the checklist.'})
    rows.append({'target': 'Automatic scheduled reminder',
                  'status': 'NOT RUN',
                  'reason': 'Needs the application running and a real clock. Enable the wake '
                            'and the morning briefing and wait past the clock.'})
    rows.append({'target': 'Browser workflow, ChatGPT and Gemini',
                  'status': 'NOT RUN',
                  'reason': 'Needs a browser and a provider account.'})
    rows.append({'target': 'AI Coding Agent',
                  'status': 'NOT RUN',
                  'reason': 'Needs a provider account and an isolated worktree.'})
    rows.append({'target': 'One-hour stability',
                  'status': 'NOT RUN',
                  'reason': 'Run the existing process sampler for 3600 seconds.'})
    rows.append({'target': 'Emergency Stop',
                  'status': 'NOT RUN',
                  'reason': 'Needs the running application.'})
    return rows


def collect(*, suite=True, suite_timeout=3600):
    return {
        'at': datetime.now(timezone.utc).isoformat(),
        'collected_by': 'scripts/windows_live_acceptance.py',
        'host': host_facts(),
        'dependencies': dependency_facts(),
        'timezones': timezone_facts(),
        'source_suite': source_suite(suite, suite_timeout),
        'agents': agent_sweep(),
        'backends': backend_sweep(),
        'features': feature_facts(),
        'google': google_facts(),
        'live_rows': live_rows(),
        'installation_performed': False,
        'credentials_read': False,
        'note': 'Read-only. A row is PASS only when this collector observed it. Every other '
                'row is BLOCKED or NOT RUN with its reason. This is not a physical acceptance '
                'of the microphone, the speaker or the phone.',
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', help='new output path; an existing file is refused')
    parser.add_argument('--no-suite', action='store_true', help='do not run the source suite')
    parser.add_argument('--suite-timeout', type=int, default=3600)
    arguments = parser.parse_args(argv)
    result = collect(suite=not arguments.no_suite, suite_timeout=arguments.suite_timeout)
    output = json.dumps(result, indent=2, ensure_ascii=False)
    if arguments.json:
        with open(arguments.json, 'x', encoding='utf-8') as handle:
            handle.write(output + '\n')
    else:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
        name = f'windows-live-acceptance-{stamp}.json'
        for folder in (ROOT, Path.cwd()):
            path = folder / name
            try:
                with open(path, 'x', encoding='utf-8') as handle:
                    handle.write(output + '\n')
            except OSError:
                continue
            print(f'evidence written to {path}')
            break
        else:
            print('the evidence file could not be written; the result is printed below')
    print(output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
