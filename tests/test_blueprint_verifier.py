"""Verifier selection and truthful failure without installing test dependencies."""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

class BlueprintVerifierTests(unittest.TestCase):
    def load(self):
        path=Path(__file__).resolve().parents[1]/'scripts/verify_windows.py'
        spec=importlib.util.spec_from_file_location('blueprint_verifier',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        return module
    def test_selected_phase1_files_are_present(self):
        verifier=self.load()
        for path in verifier.PHASE1_TESTS:self.assertTrue((verifier.ROOT/path).is_file(),path)
    def test_missing_pytest_cannot_pass_a_requested_suite(self):
        verifier=self.load();output=io.StringIO()
        with patch.object(verifier.subprocess,'call',return_value=0),patch.object(verifier.importlib.util,'find_spec',return_value=None),redirect_stdout(output):
            self.assertEqual(verifier.run_checks(phase1=True),1)
            self.assertEqual(verifier.run_checks(full=True),1)
        self.assertIn('FAIL',output.getvalue())
    def test_default_quick_suite_preserves_existing_contract(self):
        self.assertEqual(self.load().DEFAULT_TESTS,('tests/test_omega.py','tests/test_mark_lvii_assistant.py'))
if __name__=='__main__':unittest.main()
