"""Acceptance evidence must preserve the owner's state and report real failures."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core.action_history import ActionHistory, completed_today, unified_rows
from core.store import Store
from scripts import windows_live_acceptance as collector
from datetime import datetime, timezone


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.store = Store(self.root / 'history.sqlite3')

    def test_reads_real_metadata_without_restart_recovery_or_credential_access(self):
        self.store.set('google:account', {'email': 'private@example.com', 'services': {
            'calendar': {'consent_id': 'private-grant', 'write': False},
            'gmail': {'write': True}, 'unknown-service': {'token': 'never-export'}}})
        with self.store.connect() as db:
            db.execute("INSERT INTO jobs(id,app,status) VALUES ('busy','Personal Assistant','running')")
        with patch('security.vault.Vault', side_effect=AssertionError('vault must not open')):
            facts = collector.google_facts(self.root)
        self.assertEqual(facts['connected_services'], ['calendar', 'gmail'])
        self.assertEqual(facts['token_validity'], 'NOT CHECKED')
        for secret in ('private@example.com', 'private-grant', 'never-export'):
            self.assertNotIn(secret, json.dumps(facts))
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM jobs WHERE id='busy'").fetchone()[0], 'running')

    def test_missing_database_is_unknown_and_is_not_created(self):
        folder = self.root / 'absent'
        self.assertEqual(collector.google_facts(folder)['status'], 'UNKNOWN')
        self.assertFalse(folder.exists())

    def test_corrupt_database_does_not_export_exception_or_private_content(self):
        (self.root / 'history.sqlite3').write_bytes(b'private corrupt content')
        facts = collector.google_facts(self.root)
        self.assertEqual(facts['status'], 'UNKNOWN')
        self.assertNotIn('private corrupt content', json.dumps(facts))

    def test_read_only_connection_refuses_writes(self):
        import sqlite3
        with collector.ReadOnlyMetadata(self.root).connect() as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM config")

    def test_every_acceptance_target_is_reported_without_live_pass(self):
        rows = collector.live_rows()
        self.assertEqual([r['id'] for r in rows], list(range(1, 31)))
        self.assertEqual(len({r['target'] for r in rows}), 30)
        self.assertTrue(all(r['status'] in ('BLOCKED', 'NOT RUN') and r['reason'] for r in rows))

    def test_pytest_errors_and_skip_only_summaries_and_exit_codes(self):
        for output, code, expected in (
            ('1 passed, 2 failed, 3 skipped, 4 errors in 1.0s', 1, (1, 2, 3, 4)),
            ('2 skipped in 0.1s', 5, (0, 0, 2, 0)),
            ('1 error in 0.1s', 2, (0, 0, 0, 1)),
            ('3 passed in 0.1s', 0, (3, 0, 0, 0)),
        ):
            with self.subTest(output=output), patch.object(collector.subprocess, 'run',
                    return_value=subprocess.CompletedProcess([], code, output, '')):
                facts = collector.source_suite(True, 10)
                self.assertEqual(tuple(facts[k] for k in ('passed', 'failed', 'skipped', 'errors')), expected)
                self.assertEqual(facts['status'], 'PASS' if code == 0 else 'FAIL')
                self.assertEqual(collector.result_exit_code({'source_suite': facts}), int(code != 0))
        self.assertEqual(collector.result_exit_code({'agents': [{'status': 'FAIL'}]}), 1)

    def test_all_history_origins_rehash_outputs_after_modification_and_deletion(self):
        path = self.root / 'output.bin'
        path.write_bytes(b'original')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        ActionHistory(self.store).record(ident='action', status='completed',
            output_path=str(path), output_sha256=digest, output_verified=True)
        detail = json.dumps({'at': 1234567890, 'verified': True,
                             'details': {'path': str(path), 'sha256': digest}})
        with self.store.connect() as db:
            db.execute("INSERT INTO jobs(id,app,status,detail) VALUES ('job','Video','completed',?)", (detail,))
            db.execute("INSERT INTO tasks(id,kind,status,detail) VALUES ('task','Coding','completed',?)", (detail,))
        self.store.set('assistant:receipts', [{'action': 'saved', 'at': 1234567890,
            'details': {'path': str(path), 'sha256': digest}}])
        self.assertEqual(len(unified_rows(self.store)), 4)
        from core.action_history import verify_output
        import time
        observed=[]
        def traced(*args, **kwargs):
            began=time.perf_counter()
            result=verify_output(*args, **kwargs)
            observed.append(dict(result, expected=args[1], elapsed_seconds=time.perf_counter()-began))
            return result
        with patch('core.action_history.verify_output', side_effect=traced):
            checked=unified_rows(self.store)
        self.assertTrue(all(r['output_verified'] for r in checked), observed)
        path.write_bytes(b'replaced')
        self.assertTrue(all(not r['output_verified'] for r in unified_rows(self.store)))
        path.unlink()
        self.assertTrue(all(not r['output_verified'] for r in unified_rows(self.store)))

    def test_failed_or_running_rows_with_timestamps_are_not_completed_today(self):
        now = datetime.now(timezone.utc)
        rows = [{'id': state, 'status': state, 'completed_at': now.isoformat()}
                for state in ('completed', 'failed', 'running', 'cancelled')]
        self.assertEqual([r['id'] for r in completed_today(rows, zone='UTC', now=now)], ['completed'])

    def test_cmd_preserves_collector_exit_across_echo_and_pause(self):
        script = (Path(collector.ROOT) / 'WINDOWS_LIVE_ACCEPTANCE.cmd').read_text()
        self.assertIn('set "acceptance_exit=%errorlevel%"', script)
        self.assertTrue(script.rstrip().endswith('exit /b %acceptance_exit%'))


class IntegrationSafetyTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(Path(self.folder.name) / 'history.sqlite3')

    def test_partial_google_consent_does_not_store_tokens_or_grants(self):
        from core.google.accounts import GoogleAccounts, GoogleAccountError, GoogleService, READ_SCOPES
        class Vault:
            def put(self, *args):
                raise AssertionError('No ungranted token should be stored')
        accounts = GoogleAccounts(self.store, Vault(), client_id='test')
        request = accounts.begin(GoogleService.CALENDAR, write=True)
        with self.assertRaises(GoogleAccountError):
            accounts.finish(request.state, 'test-code', token_exchange=lambda *_: {
                'access_token': 'private', 'scope': READ_SCOPES[GoogleService.CALENDAR]})
        self.assertFalse(accounts.connected(GoogleService.CALENDAR))
        self.assertNotIn(request.state, accounts.pending)

    def test_reads_all_document_tabs_including_children_without_duplicating_legacy_body(self):
        from core.google.services import GoogleServices
        from core.google.accounts import GoogleService
        import httpx
        class Accounts:
            def require(self, service, **options):
                self.asserted_service = service
                return 'fixture-token'
        def document(text):
            return {'body': {'content': [{'paragraph': {'elements': [{'textRun': {'content': text}}]}}]}}
        def reply(request):
            self.assertEqual(request.url.params['includeTabsContent'], 'true')
            return httpx.Response(200, json={'documentId': 'd', 'title': 'Fixture', 'revisionId': 'r1',
                'body': document('legacy')['body'], 'tabs': [
                    {'tabProperties': {'tabId': 't1', 'title': 'One'}, 'documentTab': document('first\n'),
                     'childTabs': [{'tabProperties': {'tabId': 't2', 'title': 'Child'},
                                    'documentTab': document('second\n')}]}]})
        result = GoogleServices(Accounts(), transport=reply).read_document('d')
        self.assertEqual(result['text'], 'first\nsecond\n')
        self.assertEqual([t['id'] for t in result['tabs']], ['t1', 't2'])
        self.assertEqual(result['revision_id'], 'r1')

    def test_qualified_sheet_range_preserves_the_reviewed_sheet(self):
        from core.google.operations import effective_range
        self.assertEqual(effective_range("'My sheet'!B3:E9", [['one'], ['two']]), "'My sheet'!B3:B4")

    def test_priority_is_bounded_and_shared_by_translated_labels(self):
        from core.task_priority import priority, label
        from core.google.services import GoogleTask
        task = GoogleTask(identifier='one', title='Call')
        for raw, expected in [('broken', 0), (999, 9), (-1, 0), (5, 5)]:
            self.store.set('personal:priority:one', raw)
            self.assertEqual(priority(self.store, 'one'), expected)
        self.assertIn('local priority 5', label(self.store, task))
        self.assertIn('முன்னுரிமை 5', label(self.store, task, 'ta'))
        self.assertIn('munnurimai 5', label(self.store, task, 'tanglish'))

    def test_network_output_paths_do_not_trigger_file_access(self):
        from core.action_history import verify_output
        with patch.object(Path, 'is_file', side_effect=AssertionError('network IO forbidden')):
            self.assertFalse(verify_output(r'\\server\share\secret', 'hash')['verified'])

    def test_identical_plans_prepared_before_enqueue_cannot_both_be_admitted(self):
        from core.google.operations import GoogleOperations
        from core.google.services import GoogleServiceError
        from types import SimpleNamespace
        grants = {'gmail': {'write': True, 'consent_id': 'fixture'}}
        services = SimpleNamespace(accounts=SimpleNamespace(account=lambda: SimpleNamespace(services=grants)))
        operations = GoogleOperations(services, self.store)
        args = {'to': 'owner@example.com', 'body': 'A fixture', 'subject': 'Test'}
        first = operations.prepare('create_draft', args)
        second = operations.prepare('create_draft', args)
        operations.enqueue(first)
        with self.assertRaisesRegex(GoogleServiceError, 'matching Google action'):
            operations.enqueue(second)
        self.assertEqual(len(self.store.tasks()), 1)

    def test_new_task_completion_has_observed_time_and_reconciliation_does_not_invent_one(self):
        ident = self.store.task('fixture', 'safe')
        self.store.finish(ident, 'completed')
        row = next(r for r in unified_rows(self.store) if r['id'] == ident)
        self.assertTrue(row['completed_at'])
        self.assertEqual(row['status'], 'completed')
        from core.reconciliation import Reconciler
        with self.store.connect() as db:
            db.execute("INSERT INTO jobs(id,app,status,detail) VALUES ('unknown','Personal Assistant','outcome unknown',?)",
                       (json.dumps({'kind': 'fixture', 'arguments': {}}),))
        Reconciler(self.store).resolve('unknown', 'completed')
        row = next(r for r in unified_rows(self.store) if r['id'] == 'unknown')
        self.assertEqual(row['completed_at'], '')
        self.assertIn('reconciled_at', row['detail'])

    def test_code_search_cannot_follow_a_file_symlink_outside_the_workspace(self):
        from core.coding_workspace import CodingWorkspace
        root = Path(self.folder.name) / 'project'
        root.mkdir()
        (root / 'safe.txt').write_text('fixture-public-marker')
        target = Path(self.folder.name) / 'outside.txt'
        target.write_text('fixture-private-marker')
        try:
            (root / 'innocent.txt').symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest('This runner does not allow symlink creation.')
        workspace = CodingWorkspace(root)
        self.assertNotIn('innocent.txt', workspace.list_files())
        self.assertEqual(workspace.search('fixture-private-marker'), [])
        self.assertTrue(workspace.search('fixture-public-marker'))

    def test_code_search_rechecks_boundary_after_enumeration(self):
        from core.coding_workspace import CodingWorkspace
        root = Path(self.folder.name) / 'project'
        root.mkdir()
        workspace = CodingWorkspace(root)
        with patch.object(workspace, 'list_files', return_value=['../outside.txt']):
            (Path(self.folder.name) / 'outside.txt').write_text('fixture-private-marker')
            self.assertEqual(workspace.search('fixture-private-marker'), [])

    def test_verified_browser_or_pc_task_records_completion_time(self):
        ident = self.store.task('provider_request', 'fixture')
        self.store.finish(ident, 'verified')
        row = next(r for r in unified_rows(self.store) if r['id'] == ident)
        self.assertTrue(row['completed_at'])
        self.assertEqual([r['id'] for r in completed_today([row])], [ident])

    def test_code_reads_are_bounded_before_allocating_the_entire_file(self):
        from core.coding_workspace import CodingWorkspace, MAX_READ_CHARACTERS
        from io import StringIO
        root = Path(self.folder.name) / 'project'
        root.mkdir()
        (root / 'large.txt').touch()
        class BoundedReader(StringIO):
            def read(self, size=-1):
                self.assert_size = size
                if size != MAX_READ_CHARACTERS + 1:
                    raise AssertionError('The read must be bounded')
                return super().read(size)
        reader = BoundedReader('x' * (MAX_READ_CHARACTERS + 10))
        workspace = CodingWorkspace(root)
        with patch.object(Path, 'open', return_value=reader):
            result = workspace.read_text('large.txt')
        self.assertIn('cut short', result)
        self.assertLess(len(result), MAX_READ_CHARACTERS + 200)

    def test_document_replacements_scope_reviewed_tabs_and_require_each_readback(self):
        import httpx
        from types import SimpleNamespace
        from core.google.operations import GoogleOperations
        from core.google.services import GoogleServices, GoogleServiceError
        for lose_one_tab in (False, True):
            with self.subTest(lose_one_tab=lose_one_tab):
                values = ['Old first\n', 'Old child\n']
                posted = []
                grants = {'docs': {'write': True, 'consent_id': 'fixture'}}
                accounts = SimpleNamespace(require=lambda *a, **k: 'fixture-token',
                    account=lambda: SimpleNamespace(services=grants))
                def document():
                    return {'title': 'Fixture', 'revisionId': 'r1', 'tabs': [
                        {'tabProperties': {'tabId': str(i), 'title': 'Tab ' + str(i)},
                         'documentTab': {'body': {'content': [{'paragraph': {'elements': [
                             {'textRun': {'content': text}}]}}]}}}
                        for i, text in enumerate(values)]}
                def reply(request):
                    if request.method == 'GET':
                        return httpx.Response(200, json=document())
                    payload = json.loads(request.content)
                    change = payload['requests'][0]['replaceAllText']
                    self.assertEqual(change['tabsCriteria']['tabIds'], ['0', '1'])
                    self.assertEqual(payload['writeControl']['requiredRevisionId'], 'r1')
                    posted.append(True)
                    values[0] = values[0].replace('Old', 'New')
                    if not lose_one_tab:
                        values[1] = values[1].replace('Old', 'New')
                    return httpx.Response(200, json={})
                operations = GoogleOperations(GoogleServices(accounts, transport=reply), self.store)
                plan = operations.prepare('update_document', {'id': 'doc', 'old': 'Old', 'new': 'New'})
                operations.enqueue(plan)
                if lose_one_tab:
                    with self.assertRaisesRegex(GoogleServiceError, 'readback differs'):
                        operations.execute(plan, lambda: None)
                else:
                    self.assertEqual(operations.execute(plan, lambda: None).outcome, 'Readback verified')
                self.assertEqual(posted, [True])


    def test_restart_recovery_updates_unified_history_as_well_as_task_and_job_rows(self):
        path = self.store.path
        ident = self.store.task('fixture', 'safe')
        self.store.finish(ident, 'running')
        with self.store.connect() as db:
            db.execute("INSERT INTO jobs(id,app,status) VALUES ('job-running','Fixture','running')")
        ActionHistory(self.store).record(ident='job-running', status='running')
        reopened = Store(path)
        rows = {r['id']: r for r in unified_rows(reopened)}
        for key in (ident, 'job-running'):
            self.assertEqual(rows[key]['status'], 'interrupted')
            self.assertEqual(rows[key]['completed_at'], '')


    def test_native_preflight_uses_the_same_tesseract_fallback_as_the_application(self):
        from scripts.personal_acceptance_preflight import preflight
        with patch('scripts.personal_acceptance_preflight.shutil.which', return_value=None), \
             patch('core.ocr.tesseract_executable', return_value='fixture-tesseract') as fallback, \
             patch('scripts.personal_acceptance_preflight.subprocess.run',
                   return_value=subprocess.CompletedProcess([], 0, 'tesseract fixture-version', '')):
            facts = preflight()['tools']
        fallback.assert_called_once()
        self.assertTrue(facts['tesseract']['available'])
        self.assertEqual(facts['tesseract']['path'], 'fixture-tesseract')
        self.assertFalse(facts['ffmpeg']['available'])


    def test_collector_suite_cannot_inherit_live_pc_audio_or_external_output_flags(self):
        inherited = {'JARVIS_WINDOWS_PC_LIVE': '1', 'JARVIS_AZURE_LIVE_AUDIO': '1',
                     'JARVIS_BROWSER_ACCEPTANCE': '1', 'JARVIS_CONTAINER_TESTS': '1',
                     'JARVIS_STOP_MEASUREMENT': 'private-output.json',
                     'JARVIS_DEVELOPMENT_PROFILE': 'a' * 24, 'GITHUB_ACTIONS': 'true',
                     'QT_QPA_PLATFORM': 'windows'}
        with patch.dict(collector.os.environ, inherited), patch.object(collector.subprocess, 'run',
                return_value=subprocess.CompletedProcess([], 0, '1 passed in 0.1s', '')) as run:
            self.assertEqual(collector.source_suite(True, 10)['status'], 'PASS')
        environment = run.call_args.kwargs['env']
        for name in inherited:
            if name not in ('JARVIS_DEVELOPMENT_PROFILE', 'QT_QPA_PLATFORM'):
                self.assertNotIn(name, environment)
        self.assertNotEqual(environment['JARVIS_DEVELOPMENT_PROFILE'], 'a' * 24)
        self.assertEqual(environment['QT_QPA_PLATFORM'], 'offscreen')
        self.assertIn('--basetemp', run.call_args.args[0])
