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
import re
import sqlite3
from contextlib import contextmanager
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# The Qt platform is chosen before Qt is loaded, so the sweep never puts a
# window on the owner's screen while the collector runs.
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

#: The packages the application needs, and the one the owner approved on
#: 3 December 2026 so that named IANA zones work on Windows.
DEPENDENCIES = ('pytest', 'PySide6', 'httpx', 'psutil', 'pypdf', 'playwright',
                 'keyring', 'tzdata', 'numpy', 'qrcode', 'pywebrtc_audio')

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
ACCEPTANCE_TARGETS = (
    'PC Control', 'Coding Assistant', 'Voice / Hey Jarvis', 'Phone Remote',
    'Video Editor', 'Business', 'Memory', 'Mission Control', 'Cybersecurity',
    'Quantum Visual Player', 'Command Center',
    'Task Queue, Step Workflows, Task History', 'Review changes',
    'AI Providers, System & Usage', 'Google Calendar', 'Google Tasks',
    'Google Gmail', 'Google Contacts', 'Google Drive', 'Google Docs',
    'Google Sheets', 'Google Meet', 'Google Maps', 'Automatic scheduled reminder',
    'Real phone location', 'Voice approval', 'Browser workflow, ChatGPT and Gemini',
    'CapCut export', 'AI Coding Agent', 'Restart recovery, Emergency Stop, one hour',
)


class ReadOnlyMetadata:
    """Never initialize Store: its constructor performs restart recovery writes."""

    def __init__(self, data_dir=None):
        from core.runtime_profile import data_directory
        self.path = (Path(data_dir) if data_dir is not None else data_directory()) / 'history.sqlite3'

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA query_only=ON')
            yield db
        finally:
            db.close()

    def get(self, key, default=None):
        with self.connect() as db:
            row = db.execute('SELECT value FROM config WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default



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
        with tempfile.TemporaryDirectory(prefix='jarvis-acceptance-suite-') as scratch:
            from uuid import uuid4
            # An earlier live test must not silently grant this collector
            # native PC/audio/container execution or an external evidence path.
            environment = {key: value for key, value in os.environ.items()
                           if not key.startswith('JARVIS_') and key != 'GITHUB_ACTIONS'}
            environment.update(LOCALAPPDATA=str(Path(scratch) / 'app-data'),
                               JARVIS_DEVELOPMENT_PROFILE=uuid4().hex[:24],
                               QT_QPA_PLATFORM='offscreen')
            result = subprocess.run([sys.executable, '-m', 'pytest', '-q',
                                     '--basetemp', str(Path(scratch) / 'pytest')],
                                    cwd=str(ROOT), env=environment, capture_output=True, text=True,
                                    timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'status': 'FAIL', 'reason': f'The suite did not finish within {timeout} seconds.'}
    except OSError as error:
        return {'status': 'FAIL', 'reason': f'The suite could not be started: {error}'}
    output = (result.stdout or '') + (result.stderr or '')
    counts = dict.fromkeys(('passed', 'failed', 'skipped', 'errors'), 0)
    # Only pytest's final summary; failure tracebacks can contain arbitrary text.
    for line in reversed(output.splitlines()):
        numbers = re.findall(r'(?<![\w/])(\d+) (passed|failed|skipped|errors?)(?=[, =]|$)', line)
        if numbers:
            for value, label in numbers:
                counts['errors' if label.startswith('error') else label] = int(value)
            break
    summary = ''
    for line in reversed(output.splitlines()):
        if ' passed' in line or ' failed' in line or line.startswith('='):
            summary = line.strip()[:300]
            if summary:
                break
    return {
        'status': 'PASS' if result.returncode == 0 and not counts['failed'] and not counts['errors'] else 'FAIL',
        'exit_code': result.returncode,
        **counts,
        'summary': summary,
        'reason': '' if summary or result.returncode == 0 else 'The test process exited before producing a pytest summary.',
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
    from contextlib import ExitStack
    from unittest.mock import patch
    from security.vault import Vault
    # Window construction normally checks provider keys. A read-only collector
    # must not open the owner's credential backend even for that status check.
    with ExitStack() as boundary:
        boundary.enter_context(patch.object(Vault, 'get', return_value=''))
        boundary.enter_context(patch.object(Vault, 'put', side_effect=RuntimeError('Collector vault writes are disabled.')))
        boundary.enter_context(patch.object(Vault, 'delete', side_effect=RuntimeError('Collector vault writes are disabled.')))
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


def google_facts(data_dir=None):
    """Read only service grant names from actual metadata, without touching the vault."""
    from core.google.accounts import GoogleAccounts, GoogleService
    facts = {'connected_services': [], 'available_services': sorted(s.value for s in GoogleService),
             'status': 'UNKNOWN', 'token_validity': 'NOT CHECKED',
             'note': 'Local grant metadata only; this does not prove a valid token or live access.'}
    store = ReadOnlyMetadata(data_dir)
    if not store.path.is_file():
        facts['reason'] = 'Application metadata does not exist for the selected profile.'
        return facts
    try:
        data = store.get(GoogleAccounts.ACCOUNT_KEY, {})
        grants = data.get('services', {}) if isinstance(data, dict) else None
        if not isinstance(grants, dict):
            raise ValueError('invalid metadata')
        facts['connected_services'] = sorted(s.value for s in GoogleService
                                             if isinstance(grants.get(s.value), dict) and grants[s.value])
        facts['status'] = 'READ'
    except (sqlite3.Error, ValueError, TypeError):
        facts['reason'] = 'Application grant metadata could not be read safely.'
    return facts


def history_facts(data_dir=None):
    """Aggregate actual history checks without exporting private paths or receipt bodies."""
    from core.action_history import unified_rows, FINISHED
    store = ReadOnlyMetadata(data_dir)
    if not store.path.is_file():
        return {'status': 'NOT RUN', 'reason': 'No application history for the selected profile.'}
    try:
        rows = unified_rows(store)
    except (sqlite3.Error, ValueError, TypeError):
        return {'status': 'NOT RUN', 'reason': 'History schema is unavailable or unreadable.'}
    outputs = [r for r in rows if r.get('output_path')]
    return {'status': 'READ', 'rows': len(rows), 'output_files': len(outputs),
            'verified_outputs': sum(bool(r['output_verified']) for r in outputs),
            'unverified_outputs': sum(not r['output_verified'] for r in outputs),
            'completed_without_timestamp': sum(r['status'] in FINISHED and not r['completed_at'] for r in rows),
            'note': 'Files were rehashed now. No action was replayed; no receipt content exported.'}


def live_rows():
    """The canonical 30 targets; none is silently promoted from import to live PASS."""
    blocked = {3: 'Microphone and observed recognition required.',
               4: 'Paired foreground phone required.', 25: 'Consented paired phone location required.',
               26: 'Microphone and spoken one-use approval required.'}
    rows = []
    for number, target in enumerate(ACCEPTANCE_TARGETS, 1):
        reason = blocked.get(number, 'Requires observed execution in the owner acceptance checklist.')
        rows.append({'id': number, 'target': target,
                     'status': 'BLOCKED' if number in blocked else 'NOT RUN', 'reason': reason})
    return rows


def collect(*, suite=True, suite_timeout=3600, data_dir=None):
    return {
        'at': datetime.now(timezone.utc).isoformat(),
        'collected_by': 'scripts/windows_live_acceptance.py',
        'host': host_facts(),
        'dependencies': dependency_facts(),
        'timezones': timezone_facts(),
        'native_tools': native_tool_facts(),
        'source_suite': source_suite(suite, suite_timeout),
        'agents': agent_sweep(),
        'backends': backend_sweep(),
        'synthetic_feature_smoke': feature_facts(),
        'google': google_facts(data_dir),
        'history': history_facts(data_dir),
        'live_rows': live_rows(),
        'installation_performed': False,
        'credentials_read': False,
        'note': 'Read-only. A row is PASS only when this collector observed it. Every other '
                'row is BLOCKED or NOT RUN with its reason. This is not a physical acceptance '
                'of the microphone, the speaker or the phone.',
    }


def native_tool_facts():
    from scripts.personal_acceptance_preflight import preflight
    return preflight()['tools']


def result_exit_code(result):
    if result.get('source_suite', {}).get('status') == 'FAIL':
        return 1
    if any(row.get('status') == 'FAIL' for key in ('agents', 'backends') for row in result.get(key, [])):
        return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', help='existing application data folder; defaults to the active runtime profile')
    parser.add_argument('--json', help='new output path; an existing file is refused')
    parser.add_argument('--no-suite', action='store_true', help='do not run the source suite')
    parser.add_argument('--suite-timeout', type=int, default=3600)
    arguments = parser.parse_args(argv)
    result = collect(suite=not arguments.no_suite, suite_timeout=arguments.suite_timeout, data_dir=arguments.data_dir)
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
    return result_exit_code(result)


if __name__ == '__main__':
    raise SystemExit(main())
