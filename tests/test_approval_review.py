"""Long reviews remain readable without weakening exact-text approval binding."""
import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QTextCursor
from shiboken6 import isValid

from desktop.approval_review import ApprovalReviewText


FOOTER = ('Voice review: say "approve action 1 2 3 4 5 6" or '
          '"decline action 1 2 3 4 5 6". This review expires in 90 seconds.')


@pytest.fixture
def review(qt_application_session):
    widget = ApprovalReviewText()
    widget.resize(1156, 140)
    widget.show()

    def settle(text):
        widget.setText(text)
        for _ in range(6):
            qt_application_session.processEvents()
            widget.resize(1156, widget.sizeHint().height())
        return widget

    try:
        yield settle
    finally:
        if isValid(widget):
            widget.close()
            widget.deleteLater()
            QCoreApplication.sendPostedEvents(widget, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize('details', [
    '', 'An ordinary exact action.',
    '<b>Literal & unchanged</b> <script>not markup</script>',
    'Keep\u00a0this\u00a0caption: விடை\nSecond paragraph with <angle brackets>.',
    'Voice review: this line belongs to the action\nDo not separate it.',
])
@pytest.mark.parametrize('spoken', [False, True])
def test_plain_text_roundtrip_preserves_markup_unicode_and_newlines(review, details, spoken):
    original = details + '\n' + FOOTER if spoken else details
    widget = review(original)
    assert widget.text() == original
    assert widget.footer.isHidden() is not spoken
    assert widget.details.isReadOnly()
    if spoken:
        assert widget.footer.text() == FOOTER


@pytest.mark.parametrize('text', [
    'Action\nVoice review: a different footer.',
    'Action\n' + FOOTER + '\nMore action text follows.',
    'Action\n' + FOOTER.replace('decline action 1 2 3 4 5 6', 'decline action 6 5 4 3 2 1'),
])
def test_only_the_exact_generated_terminal_footer_is_separated(review, text):
    widget = review(text)
    assert widget.text() == text
    assert widget.footer.isHidden()


def test_an_earlier_generated_looking_footer_remains_action_content(review):
    details = 'First action paragraph\n' + FOOTER + '\nActual action details'
    widget = review(details + '\n' + FOOTER)
    assert widget.text() == details + '\n' + FOOTER
    assert widget.details.document().toRawText().replace('\u2029', '\n') == details
    assert widget.footer.text() == FOOTER


def test_getter_observes_changes_to_both_current_displayed_parts(review):
    widget = review('Original action\n' + FOOTER)
    widget.details.setPlainText('Changed\u00a0action <still literal>')
    assert widget.text() == 'Changed\u00a0action <still literal>\n' + FOOTER
    widget.footer.setText('A different displayed footer')
    assert widget.text() == 'Changed\u00a0action <still literal>\nA different displayed footer'
    widget.footer.hide()
    assert widget.text() == 'Changed\u00a0action <still literal>'


def test_long_filename_wraps_without_horizontal_overflow_or_text_changes(review):
    filename = 'CapCut_' + 'A' * 229 + '.mp4'
    original = 'Save the new MP4 to C:\\Users\\Owner\\Videos\\' + filename + '\n' + FOOTER
    widget = review(original)
    assert widget.text() == original
    assert widget.details.horizontalScrollBar().maximum() == 0
    block = widget.details.document().begin()
    layout = block.layout()
    assert layout.lineCount() > 1
    assert all(layout.lineAt(index).naturalTextWidth() <= widget.details.viewport().width() + 1
               for index in range(layout.lineCount()))
    assert widget.footer.visibleRegion().contains(widget.footer.rect())


def test_page_scrolling_exposes_long_goal_tail_without_changing_footer_or_text(review):
    details = ('trim the selected test clip and keep its visible caption ' * 40)[:1500]
    original = details + '\n' + FOOTER
    widget = review(original)
    scrollbar = widget.details.verticalScrollBar()
    assert scrollbar.maximum() > 0
    assert widget.details.height() <= widget.MAX_DETAILS_HEIGHT
    assert widget.scroll_hint.isVisible()
    assert widget.footer.visibleRegion().contains(widget.footer.rect())
    assert widget.scroll_details('down')
    for _ in range(20):
        if not widget.scroll_details('down'):
            break
    assert scrollbar.value() == scrollbar.maximum()
    cursor = QTextCursor(widget.details.document())
    cursor.movePosition(QTextCursor.MoveOperation.End)
    assert widget.details.viewport().rect().intersects(widget.details.cursorRect(cursor))
    assert widget.text() == original and widget.footer.text() == FOOTER
    assert widget.scroll_details('up')
    assert scrollbar.value() < scrollbar.maximum()
    assert widget.text() == original


def test_generic_long_review_does_not_advertise_unavailable_voice_scrolling(review):
    widget = review(('An ordinary non-spoken review. ' * 150).strip())
    assert widget.details.verticalScrollBar().maximum() > 0
    assert widget.footer.isHidden()
    assert widget.scroll_hint.isHidden()


def test_unknown_scroll_direction_is_rejected_without_changing_review(review):
    original = 'An exact action\n' + FOOTER
    widget = review(original)
    with pytest.raises(ValueError, match='up or down'):
        widget.scroll_details('left')
    assert widget.text() == original
