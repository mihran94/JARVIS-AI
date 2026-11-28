"""Keep one Qt application alive for the complete desktop test session."""
import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication, QEvent
import shiboken6


@pytest.fixture(scope='session', autouse=True)
def qt_application_session():
    # Individual tests create and close many top-level windows. Letting the
    # Python-owned application disappear between them can leave native Qt
    # events targeting torn-down virtual objects in a later dialog.exec().
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    yield app


@pytest.fixture(autouse=True)
def qt_window_cleanup(qt_application_session):
    """Dispose test-owned windows before a later test enters a nested loop."""
    app = qt_application_session
    existing = {id(widget) for widget in app.topLevelWidgets()}
    yield
    # close() alone hides Qt windows; their child timers and native resources
    # remain alive. Keep Python wrappers alive until deferred destruction has
    # finished, rather than letting a later dialog.exec() collect old windows.
    windows = [widget for widget in app.topLevelWidgets() if id(widget) not in existing]
    for widget in windows:
        if shiboken6.isValid(widget):
            widget.close()
            widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
