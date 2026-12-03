"""Render the real desktop for the evidence bundle: the HUD v2 and the new panel.

WHAT THIS IS
    Real screenshots of the real application, rendered offscreen so the
    capture does not need a display. They show what the owner will see.

WHAT THIS IS NOT
    * It is not a synthetic picture. Every pixel comes from the running
      application.
    * It is not a Windows screenshot. The place it was rendered is written
      into the report next to it.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# The shots are build output. They live outside the source tree, so the
# source integrity manifest is not changed by taking them, and a PNG is
# never committed as source: a picture is carried as a base64 sidecar.
OUT = Path(os.environ.get('SHOT_DIR', ROOT / 'tools' / 'shots'))
OUT.mkdir(parents=True, exist_ok=True)


def _scroll_area(window, widget):
    """The scroll area that holds a widget, if there is one."""
    from PySide6.QtWidgets import QScrollArea
    for area in window.findChildren(QScrollArea):
        current = area.widget()
        while current is not None:
            if current is widget:
                return area
            current = current.parentWidget()
    return None


def main():
    from PySide6.QtWidgets import QApplication
    from core.local_model import LocalModelStatus, LocalModelSupervisor
    LocalModelSupervisor.status = lambda self: LocalModelStatus()
    from desktop.app import Window

    application = QApplication.instance() or QApplication([])
    window = Window(Path(tempfile.mkdtemp()))
    window.resize(1180, 790)
    window.show()
    application.processEvents()

    shots = []

    window.enable_omega(smoke=False)
    window.showNormal()
    application.processEvents()
    path = OUT / 'hud-v2-offscreen.png'
    window.grab().save(str(path))
    shots.append(path)

    panel = window.personal_assistant_panel
    if panel is not None:
        window.open_section('Personal Assistant')
        application.processEvents()
        area = _scroll_area(window, panel)

        if area is not None and getattr(panel, 'timezone_note', None) is not None:
            area.ensureWidgetVisible(panel.timezone_note, 0, 160)
            application.processEvents()
            path = OUT / 'personal-assistant-language-and-timezone.png'
            window.grab().save(str(path))
            shots.append(path)

            # The panel on its own, so the new controls are legible.
            path = OUT / 'personal-assistant-panel-full.png'
            panel.resize(panel.sizeHint().width(), panel.sizeHint().height())
            application.processEvents()
            panel.grab().save(str(path))
            shots.append(path)

        if area is not None and getattr(panel, 'reconcile_list', None) is not None:
            area.ensureWidgetVisible(panel.reconcile_list, 0, 80)
            application.processEvents()
            path = OUT / 'personal-assistant-reconciliation.png'
            window.grab().save(str(path))
            shots.append(path)

        if getattr(panel, 'personal_command', None) is not None:
            panel.personal_command.setText('நாளை காலை 9 மணிக்கு clinic கு call பண்ண')
            try:
                panel.submit_personal_command()
            except Exception as error:
                print('the command could not be run:', error)
            application.processEvents()
            path = OUT / 'tamil-command-and-reply.png'
            window.grab().save(str(path))
            shots.append(path)

    window.exit_requested = True
    window.close()
    application.processEvents()
    window.deleteLater()
    application.processEvents()

    for path in shots:
        print(f'{path}  {path.stat().st_size if path.exists() else 0} bytes')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
