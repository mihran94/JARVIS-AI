"""Spoken review paging reads the current review without approving its action."""
from unittest.mock import Mock, call

import pytest

from desktop.voice_approval import parse_voice_review_navigation
from test_capcut_voice_approval import capcut, review


@pytest.mark.parametrize(('phrase', 'direction'), [
    ('review down', 'down'),
    ('review up', 'up'),
    ('Hey Jarvis M, review up!', 'up'),
    ('ஜார்விஸ் எம், review down.', 'down'),
])
def test_exact_review_paging_phrase(phrase, direction):
    assert parse_voice_review_navigation(phrase) == direction


@pytest.mark.parametrize('phrase', [
    None, '', 'review down?', '"review down"', "'review down'",
    'do not review down', 'please review down', 'I said review down',
    'review\ndown', 'review up\r', 'review down and approve action 123456',
    'approve action 123456',
])
def test_review_paging_does_not_extract_or_repair_a_command(phrase):
    assert parse_voice_review_navigation(phrase) is None


@pytest.mark.parametrize('mode', ['local', 'live'])
def test_current_final_voice_can_page_without_changing_review_or_expiry(capcut, mode, monkeypatch):
    pending = review(capcut, mode, 'visual')
    original_expiry = pending['expires']
    original_label = capcut.window.chat_approval_label.text()
    scroll = Mock()
    monkeypatch.setattr(capcut.window.chat_approval_label, 'scroll_details', scroll)
    capcut.turn(mode, 'Jarvis review down.')
    capcut.turn(mode, 'review up')
    assert scroll.call_args_list == [call('down'), call('up')]
    assert capcut.window.voice_desktop_approval is pending
    assert pending['expires'] == original_expiry
    assert capcut.window.chat_approval_label.text() == original_label
    assert capcut.workers == []
    capcut.activated.assert_not_called()
    capcut.exporter.assert_not_called()
    capcut.turn(mode, 'approve action ' + pending['code'])
    assert len(capcut.workers) == 1


@pytest.mark.parametrize('mode', ['local', 'live'])
@pytest.mark.parametrize('state', ['hidden', 'minimized'])
def test_review_reveals_window_without_restarting_the_voice_source(capcut, mode, state,
                                                                  monkeypatch):
    window = capcut.window
    if state == 'hidden':
        window.hide()
    else:
        window.showMinimized()
    if mode == 'live':
        live, socket = capcut.live_session()
    revision = window.voice_panel.consent.revision
    restart = Mock(side_effect=AssertionError('Review must retain the microphone session'))
    monkeypatch.setattr(window, 'leave_wake_standby', restart)
    pending = review(capcut, mode, 'visual')
    assert window.isVisible() and not window.isMinimized()
    assert window.voice_panel.consent.revision == revision
    assert window.voice_desktop_approval is pending
    if mode == 'live':
        assert window.live_voice is live and live.active and live.socket is socket
    restart.assert_not_called()
    assert capcut.workers == []


@pytest.mark.parametrize('mode', ['local', 'live'])
def test_voice_pages_actual_overflowing_review_with_code_still_visible(capcut, mode,
                                                                     qt_application_session):
    window = capcut.window
    window.resize(1360, 790)
    window.show()
    goal = ('trim the current clip gently and preview the result ' * 28).strip()
    capcut.turn(mode, 'capcut visual ' + goal)
    for _ in range(4):
        qt_application_session.processEvents()
    pending = window.voice_desktop_approval
    assert pending is not None
    widget = window.chat_approval_label
    scrollbar = widget.details.verticalScrollBar()
    assert scrollbar.maximum() > 0 and scrollbar.value() == 0
    original = widget.text()
    capcut.turn(mode, 'review down')
    assert scrollbar.value() > 0
    assert widget.text() == original == pending['label']
    assert widget.footer.isVisible()
    assert ' '.join(pending['code']) in widget.footer.text()
    capcut.turn(mode, 'review up')
    assert scrollbar.value() == 0
    assert window.voice_desktop_approval is pending
    assert capcut.workers == []


@pytest.mark.parametrize('origin', ['partial', 'model', 'unbound', 'retired'])
def test_nonfinal_or_unbound_text_cannot_scroll_review(capcut, origin, monkeypatch):
    pending = review(capcut, 'live', 'visual')
    scroll = Mock()
    monkeypatch.setattr(capcut.window.chat_approval_label, 'scroll_details', scroll)
    if origin == 'partial':
        capcut.live_turn('review down', complete=False)
    elif origin == 'model':
        capcut.live_turn(reply='review down')
    elif origin == 'unbound':
        capcut.window.handle_voice_review_navigation('review down')
    else:
        live, _ = capcut.live_session()
        live.socket = object()
        capcut.live_turn('review down')
        # Restore the mock socket for the ordinary fixture shutdown.
        live.socket = pending['origin'][2]
    scroll.assert_not_called()
    assert capcut.window.voice_desktop_approval is pending
    assert capcut.workers == []


@pytest.mark.parametrize('change', ['expired', 'display', 'conversation'])
def test_changed_review_cannot_be_paged_or_approved(capcut, change, monkeypatch):
    pending = review(capcut, 'local', 'visual')
    scroll = Mock()
    monkeypatch.setattr(capcut.window.chat_approval_label, 'scroll_details', scroll)
    if change == 'expired':
        pending['expires'] = 0
    elif change == 'display':
        capcut.window.chat_approval_label.setText('Different action content')
    else:
        capcut.window.session = 'another-conversation'
    capcut.local_turn('review down')
    scroll.assert_not_called()
    assert capcut.window.voice_desktop_approval is None
    capcut.local_turn('approve action ' + pending['code'])
    assert capcut.workers == []


@pytest.mark.parametrize('mode', ['local', 'live'])
def test_compound_or_question_navigation_never_pages_or_approves(capcut, mode, monkeypatch):
    pending = review(capcut, mode, 'visual')
    scroll = Mock()
    monkeypatch.setattr(capcut.window.chat_approval_label, 'scroll_details', scroll)
    capcut.turn(mode, 'review down?')
    capcut.turn(mode, 'review down and approve action ' + pending['code'])
    scroll.assert_not_called()
    assert capcut.window.voice_desktop_approval is pending
    assert capcut.workers == []
