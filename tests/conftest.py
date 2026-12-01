"""Keep one Qt application alive for the complete desktop test session."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope='session', autouse=True)
def qt_application_session():
    # Individual tests create and close many top-level windows. Letting the
    # Python-owned application disappear between them can leave native Qt
    # events targeting torn-down virtual objects in a later dialog.exec().
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    yield app


def _escape(text):
    """Escape a workflow command, so the annotation stays one line."""
    return text.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Say which test failed, in a place the CI can be asked about.

    A red run that only says "exit code 1" cannot be acted on: the log
    has to be opened with a sign-in to see it. The annotation is written
    as a workflow command, so it lands in the run's annotations, where it
    names the test that failed and what it said.
    """
    outcome = yield
    report = outcome.get_result()
    if not report.failed or report.when not in ('setup', 'call', 'teardown'):
        return
    lines = (report.longreprtext or '').strip().splitlines()
    detail = lines[-1] if lines else 'failed'
    print(f'::error title={_escape(item.nodeid)}::{_escape(detail)}')
