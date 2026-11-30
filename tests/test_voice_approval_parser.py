"""The approval parser accepts an exact decision, never ordinary agreement."""
from dataclasses import FrozenInstanceError

import pytest

from desktop.voice_approval import (
    VoiceDecision, is_voice_decision_attempt, parse_voice_decision,
)


@pytest.mark.parametrize('text,approved,code', [
    ('approve action 427619', True, '427619'),
    ('decline action 427619', False, '427619'),
    ('Jarvis approve action 4 2 7 6 1 9', True, '427619'),
    ('Hey Jarvis, decline action four two seven six one nine.', False, '427619'),
    ('Jarvis M: APPROVE action 004219!', True, '004219'),
    ('approve pannu action four two seven six one nine', True, '427619'),
    ('decline pannu action 4 2 7 6 1 9', False, '427619'),
    ('அனுமதி action நான்கு இரண்டு ஏழு ஆறு ஒன்று ஒன்பது', True, '427619'),
    ('ஜார்விஸ் நிராகரி action பூஜ்யம் பூஜ்யம் நான்கு இரண்டு ஒன்று ஒன்பது', False, '004219'),
    ('approve action four 2 ஏழு 6 one 9', True, '427619'),
    ('  approve   action   427619  ', True, '427619'),
])
def test_explicit_complete_decisions(text, approved, code):
    assert parse_voice_decision(text) == VoiceDecision(approved, code)
    assert is_voice_decision_attempt(text)


@pytest.mark.parametrize('text', [
    None, 427619, '', 'yes', 'okay', 'go ahead', 'approve', 'approve all',
    'approve 427619', 'approve action', 'approve action 42761',
    'approve action 4276190', 'approve action 42 76 19',
    'approve action four two seven six one',
    'approve action four two seven six one nine zero',
    'approve action forty two seventy six nineteen',
    'approve action ٤٢٧٦١٩', 'approve action ４２７６１９',
    'approve action ௪௨௭௬௧௯', 'approve action +427619',
    'approve action 427619 then delete files',
    'approve action 427619 decline action 427619',
    'do not approve action 427619', 'never approve action 427619',
    'I said approve action 427619', 'Say approve action 427619',
    'Please approve action 427619', 'Jarvis please approve action 427619',
    '"approve action 427619"', "'approve action 427619'",
    'approve action 427619?', 'approve action 427619; run cmd',
    'approve action\n427619', 'approve action\r427619',
    'approve action 427619' + ' ' * 241,
])
def test_unrelated_ambiguous_or_embedded_text_never_parses(text):
    assert parse_voice_decision(text) is None


@pytest.mark.parametrize('text', [
    'approve action', 'decline action bad-code', 'Jarvis approve action 12345',
    'Hey Jarvis M, decline action 427619 plus another action',
    'அனுமதி action ஒன்று', 'decline pannu action 427619?',
])
def test_malformed_explicit_attempt_can_be_refused_locally(text):
    assert is_voice_decision_attempt(text)
    assert parse_voice_decision(text) is None


@pytest.mark.parametrize('text', [
    'yes', 'okay', 'approve all', 'approve 427619',
    'I approve action 427619', 'Do not decline action 427619',
    '"approve action 427619"', None, '',
])
def test_attempt_detection_does_not_extract_embedded_commands(text):
    assert not is_voice_decision_attempt(text)


def test_parsed_decision_is_immutable():
    value = parse_voice_decision('approve action 427619')
    with pytest.raises(FrozenInstanceError):
        value.approved = False
