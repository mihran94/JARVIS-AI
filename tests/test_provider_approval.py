"""The spoken approval of a provider request, checked without a window.

The transcripts here are synthetic: they are the words the grammar
accepts, not a recording of the owner. They prove the routing, the
binding and the refusals. They prove nothing about a microphone.
"""
import pytest

from automation import provider_approval
from desktop.voice_approval import parse_voice_decision, is_voice_decision_attempt


def binding(code='123456', **kwargs):
    values = dict(code=code, request_id='request-1', digest='digest-1', session='session-1',
                  consent_revision=3, origin=('local', 'panel'), label='the review label',
                  expires_at=1000.0)
    values.update(kwargs)
    return provider_approval.ApprovalBinding(**values)


def approve(problem_free=True):
    """The facts of a trusted decision at the moment it is heard."""
    return dict(now=500.0, session='session-1', consent_revision=3,
                origin=('local', 'panel'), plan_digest='digest-1',
                label='the review label', stopped=False, request_id='request-1')


# -- the transcripts ---------------------------------------------------------

def test_the_english_approval_carries_the_code():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    assert decision is not None
    assert decision.approved is True
    assert decision.code == '123456'


def test_the_tamil_approval_carries_the_code():
    decision = parse_voice_decision('அனுமதி action 1 2 3 4 5 6')
    assert decision is not None
    assert decision.approved is True
    assert decision.code == '123456'


def test_the_code_may_be_spoken_as_words():
    decision = parse_voice_decision('approve action one two three four five six')
    assert decision is not None
    assert decision.code == '123456'


def test_the_code_may_be_spoken_as_tamil_words():
    decision = parse_voice_decision(
        'அனுமதி action ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு')
    assert decision is not None
    assert decision.code == '123456'


def test_a_decline_carries_the_code():
    decision = parse_voice_decision('decline action 1 2 3 4 5 6')
    assert decision is not None
    assert decision.approved is False


def test_a_bare_yes_is_not_an_approval():
    assert is_voice_decision_attempt('yes') is False
    assert parse_voice_decision('yes') is None


def test_a_code_that_is_not_six_digits_is_not_an_approval():
    assert parse_voice_decision('approve action 12') is None
    assert parse_voice_decision('approve action 1234567') is None


# -- the binding -------------------------------------------------------------

def test_a_correct_approval_is_carried_out():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    problem = provider_approval.decision_problem(binding(), decision, **approve())
    assert problem == ''


def test_a_wrong_code_is_refused():
    decision = parse_voice_decision('approve action 9 9 9 9 9 9')
    problem = provider_approval.decision_problem(binding(), decision, **approve())
    assert problem == provider_approval.WRONG_CODE


def test_a_revoked_microphone_permission_is_refused():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['consent_revision'] = 4
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.REVOKED_CONSENT


def test_a_changed_conversation_is_refused():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['session'] = 'session-2'
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.STALE_SESSION


def test_a_different_voice_session_is_refused():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['origin'] = ('live', 'socket')
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.WRONG_ORIGIN


def test_an_expired_review_is_refused():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['now'] = 5000.0
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.EXPIRED


def test_a_review_of_another_request_is_refused():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['request_id'] = 'request-2'
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.STALE_PLAN


def test_a_changed_plan_is_refused():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['plan_digest'] = 'digest-2'
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.STALE_PLAN


def test_a_changed_review_label_is_refused():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['label'] = 'a different label'
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.CHANGED_REVIEW


def test_an_emergency_stop_refuses_the_decision():
    decision = parse_voice_decision('approve action 1 2 3 4 5 6')
    facts = approve()
    facts['stopped'] = True
    problem = provider_approval.decision_problem(binding(), decision, **facts)
    assert problem == provider_approval.STOPPED


def test_every_problem_has_a_message():
    for name in provider_approval.MESSAGES:
        assert provider_approval.MESSAGES[name]


# -- the code ----------------------------------------------------------------

def test_a_code_is_six_digits_and_is_not_reused():
    first = provider_approval.new_code()
    assert len(first) == 6 and first.isdigit()
    second = provider_approval.new_code([first])
    assert second != first


def test_the_spoken_digits_are_spaced_out():
    assert provider_approval.spoken_digits('123456') == '1 2 3 4 5 6'


def test_a_binding_expires_after_ninety_seconds():
    made = provider_approval.make_binding(request_id='r', digest='d', session='s',
                                           consent_revision=1, origin='o', label='l', now=0.0)
    assert made.remaining(0.0) == provider_approval.REVIEW_SECONDS
    assert made.expired(provider_approval.REVIEW_SECONDS) is True


# -- the stale callback ------------------------------------------------------

def test_a_result_for_a_retired_request_is_dropped():
    registry = provider_approval.RequestRegistry()
    first = registry.start()
    assert registry.is_current(first) is True
    second = registry.start()
    assert second != first
    # The late result of the first request is no longer current.
    assert registry.is_current(first) is False
    assert registry.is_current(second) is True


def test_a_cleared_registry_accepts_nothing():
    registry = provider_approval.RequestRegistry()
    request = registry.start()
    registry.clear()
    assert registry.is_current(request) is False
    assert registry.is_current('') is False
