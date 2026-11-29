"""Controls and results for the optional Tamil news briefing."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QPlainTextEdit, QPushButton, QSpinBox, QWidget

from news.briefing import REGIONS


class NewsPanel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        layout = QFormLayout(self)
        layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.region = QComboBox()
        for key, label in REGIONS.items():
            self.region.addItem(label, key)
        self.region.setCurrentIndex(max(0, self.region.findData(window.store.get('news:region', 'live'))))
        layout.addRow('Region', self.region)
        self.interval = QSpinBox()
        self.interval.setRange(15, 1440)
        interval = window.store.get('news:interval', 30)
        self.interval.setValue(interval if type(interval) is int else 30)
        self.interval.setSuffix(' min')
        layout.addRow('Interval', self.interval)
        self.schedule = QCheckBox('Brief automatically while JARVIS is open')
        self.speech = QCheckBox('Read Tamil briefing aloud')
        self.schedule.setChecked(window.store.get('news:automatic', False) is True)
        self.speech.setChecked(window.store.get('news:speech', False) is True)
        self.schedule.setToolTip('Check every interval; notify only for new important headlines. Offline data is never called live.')
        layout.addRow(self.schedule)
        layout.addRow(self.speech)
        self.fetch_button = QPushButton('Fetch news now')
        self.fetch_button.clicked.connect(self.fetch_now)
        layout.addRow(self.fetch_button)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addRow(self.output)
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.window.start_news_briefing(self.region.currentData(), automatic=True))
        self.schedule.toggled.connect(self.update_timer)
        self.interval.valueChanged.connect(self.update_timer)
        self.region.currentIndexChanged.connect(self.update_timer)
        self.speech.toggled.connect(self.update_timer)
        self.update_timer()

    def update_timer(self):
        self.window.store.set('news:interval', self.interval.value())
        self.window.store.set('news:region', self.region.currentData())
        self.window.store.set('news:automatic', self.schedule.isChecked())
        self.window.store.set('news:speech', self.speech.isChecked())
        if self.schedule.isChecked() and not self.window.policy.stopped:
            self.timer.start(self.interval.value() * 60_000)
        else:
            self.timer.stop()

    def disable_schedule(self):
        blocked = self.schedule.blockSignals(True)
        self.schedule.setChecked(False)
        self.schedule.blockSignals(blocked)
        self.timer.stop()

    def fetch_now(self):
        self.window.start_news_briefing(self.region.currentData())
