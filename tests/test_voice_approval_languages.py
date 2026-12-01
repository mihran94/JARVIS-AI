"""The spoken approval grammar in every declared language.

WHAT IS COVERED
    * The exact approve and decline words in English, Tamil and French.
    * The review paging words in the same three languages.
    * A bare "yes", "okay" or "oui" is never an approval.
    * A missing, wrong, partial or extra-word code is never an approval.
    * The code must be the six digits of the current review, and the words
      that carry them are the English and Tamil digit words.
"""
import pytest

from desktop.voice_approval import (VoiceDecision, is_voice_decision_attempt,
                                     parse_voice_decision, parse_voice_review_navigation,
                                     supported_decision_words)


CODE = '123456'
DIGITS = '1 2 3 4 5 6'


@pytest.mark.parametrize('phrase', [
    'approve action 123456',
    'Jarvis approve action 123456',
    'approve action 1 2 3 4 5 6',
    'Approve action 1 2 3 4 5 6.',
])
def test_the_english_approve_phrase(phrase):
    decision = parse_voice_decision(phrase)
    assert decision == VoiceDecision(True, CODE)


@pytest.mark.parametrize('phrase', [
    'அனுமதி action 123456',
    'ஜார்விஸ் அனுமதி action 1 2 3 4 5 6',
])
def test_the_tamil_approve_phrase(phrase):
    decision = parse_voice_decision(phrase)
    assert decision == VoiceDecision(True, CODE)


@pytest.mark.parametrize('phrase', [
    'approuve action 123456',
    'valide action 1 2 3 4 5 6',
    'accepte action 123456',
])
def test_the_french_approve_phrase(phrase):
    decision = parse_voice_decision(phrase)
    assert decision == VoiceDecision(True, CODE)


@pytest.mark.parametrize('phrase', [
    'decline action 123456',
    'நிராகரி action 1 2 3 4 5 6',
    'refuse action 123456',
    'rejette action 1 2 3 4 5 6',
])
def test_the_decline_phrases(phrase):
    decision = parse_voice_decision(phrase)
    assert decision == VoiceDecision(False, CODE)


@pytest.mark.parametrize('phrase', [
    'approve action',
    'approve action 12345',
    'approve action 1234567',
    'approve action 1 2 3 4 5',
    'approve action forty two',
    'approve action 123456 and open everything',
    'approve 123456',
])
def test_an_incomplete_or_wrong_code_is_not_an_approval(phrase):
    assert parse_voice_decision(phrase) is None


@pytest.mark.parametrize('phrase', [
    'yes',
    'okay',
    'oui',
    'do it',
    'ஆம்',
    'sounds good',
])
def test_a_bare_yes_is_never_an_approval(phrase):
    assert parse_voice_decision(phrase) is None
    assert is_voice_decision_attempt(phrase) is False


@pytest.mark.parametrize('phrase', [
    'approve action 12345',
    'approve action',
    'approve action one two three four five',
])
def test_an_attempt_with_a_bad_code_is_recognised_as_an_attempt(phrase):
    """The desktop refuses it locally instead of treating it as a request."""
    assert is_voice_decision_attempt(phrase) is True


@pytest.mark.parametrize('phrase,direction', [
    ('review down', 'down'),
    ('review up', 'up'),
    ('page down', 'down'),
    ('விமர்சனம் கீழே', 'down'),
    ('விமர்சனம் மேலே', 'up'),
    ('revue bas', 'down'),
    ('revue haut', 'up'),
])
def test_the_review_paging_words(phrase, direction):
    assert parse_voice_review_navigation(phrase) == direction


@pytest.mark.parametrize('phrase', [
    'review sideways',
    'approve action 123456',
    'down',
])
def test_a_word_that_is_not_a_paging_word_is_not_paging(phrase):
    assert parse_voice_review_navigation(phrase) is None


def test_the_supported_words_are_declared_for_the_spoken_guidance():
    words = supported_decision_words()
    assert 'approve action' in words['approve']
    assert 'அனுமதி action' in words['approve']
    assert 'approuve action' in words['approve']
    assert 'refuse action' in words['decline']
    assert 'revue bas' in words['navigate']


def test_a_quote_in_the_phrase_does_not_become_a_command():
    assert parse_voice_decision('"approve action 123456"') is None
    assert parse_voice_decision('do not say approve action 123456') is None
