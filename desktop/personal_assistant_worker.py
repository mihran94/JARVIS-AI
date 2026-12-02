"""Bounded network work whose lifetime stays owned by the desktop window."""
from threading import Event
from PySide6.QtCore import QThread


class AssistantWorker(QThread):
    def __init__(self, operation, done, parent):
        super().__init__(parent)
        self.operation = operation
        self.done = done
        self.cancelled = Event()
        self.value = None
        self.error = ''

    def cancel(self):
        self.cancelled.set()
        self.requestInterruption()

    def run(self):
        try:
            if not self.cancelled.is_set():
                self.value = self.operation()
        except Exception as error:
            self.error = str(error)
