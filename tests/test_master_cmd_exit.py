"""The CMD source test command must propagate actual pytest results."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]


def test_cmd_keeps_pytest_status_without_installing_dependencies():
    script=(ROOT/'scripts/test.cmd').read_text()
    assert 'pip install' not in script
    assert script.index('set "TEST_EXIT=%errorlevel%"') < script.index('pause')
    assert script.rstrip().endswith('exit /b %TEST_EXIT%')


@pytest.mark.skipif(sys.platform!='win32',reason='cmd.exe execution requires the Windows CI runner')
def test_native_cmd_preserves_success_and_failure(tmp_path):
    checkout=tmp_path/'cmd-check';(checkout/'scripts').mkdir(parents=True)
    wrapper=checkout/'scripts/test.cmd';shutil.copyfile(ROOT/'scripts/test.cmd',wrapper)
    subprocess.run([sys.executable,'-m','venv','--without-pip','--system-site-packages',str(checkout/'.venv')],check=True,capture_output=True)
    env=dict(os.environ,CI='1')
    for succeeds,expected in [(True,0),(False,1)]:
        case=checkout/'test_result.py';case.write_text(f'def test_result():\n    assert {succeeds}\n')
        completed=subprocess.run(['cmd.exe','/d','/c','call',str(wrapper),str(case)],
            cwd=checkout,env=env,capture_output=True,text=True,timeout=60)
        assert completed.returncode==expected,completed.stdout+completed.stderr
