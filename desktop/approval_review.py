"""Bounded plain-text action reviews with an always-visible voice code."""
import math
import re

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QTextCursor, QTextOption
from PySide6.QtWidgets import (
    QAbstractSlider, QFrame, QHBoxLayout, QLabel, QSizePolicy, QTextEdit,
    QVBoxLayout, QWidget,
)


# Only the generated final line is separated from the action details. An
# earlier occurrence, a different code, or an arbitrary "Voice review" line
# remains ordinary untrusted review text.
_VOICE_FOOTER = re.compile(
    r'\n(?P<footer>Voice review: say "approve action '
    r'(?P<code>[0-9](?: [0-9]){5})" or "decline action (?P=code)"\. '
    r'This review expires in 90 seconds\.)\Z')


class ApprovalReviewText(QWidget):
    """Keep the complete action readable without squeezing the desktop HUD.

    ``text()`` reads the current widgets, including the actual document text,
    so changing either displayed part still invalidates an approval bound to
    the original label. No cached input string can conceal a changed review.
    """

    MAX_DETAILS_HEIGHT = 78

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self._fitting = False
        self._fit_timer = QTimer(self, singleShot=True, interval=0)
        self._fit_timer.timeout.connect(self._fit_details)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.details = QTextEdit(self)
        self.details.setAccessibleName('Exact action review')
        self.details.setReadOnly(True)
        self.details.setAcceptRichText(False)
        self.details.setFrameShape(QFrame.Shape.NoFrame)
        self.details.setStyleSheet('QTextEdit { background: transparent; border: 0; padding: 0; }')
        self.details.document().setDocumentMargin(0)
        self.details.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.details.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.details.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.details.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.details.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.details.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.details.viewport().installEventFilter(self)
        self.details.textChanged.connect(self._schedule_fit)
        self.details.document().documentLayout().documentSizeChanged.connect(self._schedule_fit)
        self.details.verticalScrollBar().rangeChanged.connect(self._update_overflow)
        layout.addWidget(self.details)

        self.footer_row = QWidget(self)
        footer_layout = QHBoxLayout(self.footer_row)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(8)
        self.footer = QLabel(self.footer_row)
        self.footer.setAccessibleName('Voice approval phrase')
        self.footer.setTextFormat(Qt.TextFormat.PlainText)
        self.footer.setWordWrap(True)
        self.footer.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        footer_layout.addWidget(self.footer, 1)
        self.scroll_hint = QLabel('Say “review down” / “review up”.', self.footer_row)
        self.scroll_hint.setTextFormat(Qt.TextFormat.PlainText)
        self.scroll_hint.setAccessibleName('Review scrolling instructions')
        footer_layout.addWidget(self.scroll_hint)
        layout.addWidget(self.footer_row)
        self.footer.hide()
        self.scroll_hint.hide()
        self.footer_row.hide()
        self._fit_details()

    def setText(self, text):
        if not isinstance(text, str):
            raise TypeError('Action review text must be a string.')
        match = _VOICE_FOOTER.search(text)
        self.details.setPlainText(text[:match.start()] if match else text)
        cursor = self.details.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self.details.setTextCursor(cursor)
        self.footer.setText(match['footer'] if match else '')
        self.footer.setVisible(match is not None)
        self.details.verticalScrollBar().setValue(0)
        self._fit_details()
        self._schedule_fit()

    def text(self):
        # toPlainText normalizes non-breaking spaces. Raw document text keeps
        # printable Unicode intact; only Qt's structural paragraph markers
        # are mapped back to the newlines supplied to setPlainText.
        details = self.details.document().toRawText().replace('\u2029', '\n')
        return details + '\n' + self.footer.text() if not self.footer.isHidden() else details

    def setToolTip(self, text):
        super().setToolTip(text)
        self.details.setToolTip(text)
        self.footer.setToolTip(text)

    def scroll_details(self, direction):
        actions = {
            'down': QAbstractSlider.SliderAction.SliderPageStepAdd,
            'up': QAbstractSlider.SliderAction.SliderPageStepSub,
        }
        if direction not in actions:
            raise ValueError('Review direction must be up or down.')
        scrollbar = self.details.verticalScrollBar()
        before = scrollbar.value()
        scrollbar.triggerAction(actions[direction])
        return scrollbar.value() != before

    def _schedule_fit(self, *args):
        if not self._fit_timer.isActive():
            self._fit_timer.start()

    def _fit_details(self):
        if self._fitting:
            return
        self._fitting = True
        try:
            height = math.ceil(self.details.document().documentLayout().documentSize().height()) + 2
            height = max(self.details.fontMetrics().lineSpacing() + 2,
                         min(self.MAX_DETAILS_HEIGHT, height))
            if self.details.height() != height:
                self.details.setFixedHeight(height)
            self._update_overflow()
        finally:
            self._fitting = False

    def _update_overflow(self, *args):
        overflowing = self.details.verticalScrollBar().maximum() > 0
        spoken_review = not self.footer.isHidden()
        self.scroll_hint.setVisible(overflowing and spoken_review)
        self.footer_row.setVisible(spoken_review)

    def eventFilter(self, watched, event):
        if watched is self.details.viewport() and event.type() == QEvent.Type.Resize:
            self._schedule_fit()
        return super().eventFilter(watched, event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._schedule_fit()
