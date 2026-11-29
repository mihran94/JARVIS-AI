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
