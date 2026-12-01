"""The automatic conversation-language policy.

These tests cover the rules the owner actually sees: the interface stays
English, the reply follows the owner's language turn by turn, a spoken
"answer in English" is honoured for that turn or permanently, and the
narration, caption, document and website languages stay separate from the
conversation language.
"""
import pytest

from core.language_policy import (ARTIFACT_CHANNELS, AUTO, CALCULATION_NOTE_LANGUAGE,
                                  ArtifactLanguages, ReplyLanguagePolicy,
                                  artifact_instruction, capability_rows,
                                  detect_language, explicit_language_request,
                                  is_auto_request, override_scope)


# ── detection ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('text,code', [
    ('கால்குலேட்டரில் 17 × 23 கணக்கிடு', 'ta'),
    ('நீங்கள் என்ன செய்தீர்கள்?', 'ta'),
    ('Enna change pannina nu Tamil-la sollu', 'ta'),
    ('Please open the Calculator and multiply 17 by 23', 'en'),
    ('Open Notepad and write the report', 'en'),
    ('Ouvre le Bloc-notes et écris le rapport', 'fr'),
    ('Réponds-moi en français', 'fr'),
])
def test_a_clear_turn_is_detected(text, code):
    detection = detect_language(text)
    assert detection.code == code
    assert detection.confident


def test_a_tamil_sentence_with_english_words_stays_tamil():
    detection = detect_language('Calculator open பண்ணு and calculate 17 times 23')
    assert detection.code == 'ta'
    assert detection.confident


def test_a_short_ambiguous_turn_is_not_a_language_decision():
    detection = detect_language('ok')
    assert not detection.confident
    assert detection.code == ''


def test_an_app_name_alone_does_not_flip_the_language():
    detection = detect_language('Notepad')
    assert not detection.confident


# ── the policy ───────────────────────────────────────────────────────────────

def test_the_language_follows_the_owner_turn_by_turn():
    policy = ReplyLanguagePolicy()
    assert policy.resolve('Please open the Calculator').code == 'en'
    assert policy.resolve('கால்குலேட்டரைத் திற').code == 'ta'
    assert policy.resolve('Ouvre le Bloc-notes').code == 'fr'


def test_consecutive_language_changes_need_no_restart():
    policy = ReplyLanguagePolicy()
    codes = [policy.resolve(text).code for text in (
        'Please open the Calculator',
        'கால்குலேட்டரைத் திற',
        'Ouvre le Bloc-notes',
        'Please open Notepad')]
    assert codes == ['en', 'ta', 'fr', 'en']


def test_a_short_unclear_turn_keeps_the_recent_language():
    policy = ReplyLanguagePolicy()
    assert policy.resolve('கால்குலேட்டரைத் திற').code == 'ta'
    assert policy.resolve('ok').code == 'ta'
    assert policy.resolve('Notepad').code == 'ta'


def test_an_explicit_request_wins_over_the_detected_language():
    policy = ReplyLanguagePolicy()
    resolved = policy.resolve('தமிழில் சொல்லு, but answer this in English please')
    assert resolved.code == 'en'
    assert resolved.temporary


def test_an_explicit_request_applies_to_that_turn_only():
    policy = ReplyLanguagePolicy()
    assert policy.resolve('answer this in English').code == 'en'
    assert policy.resolve('கால்குலேட்டரைத் திற').code == 'ta'


def test_a_persistent_request_stays_until_it_is_cleared():
    policy = ReplyLanguagePolicy()
    resolved = policy.resolve('from now on always answer in French')
    assert resolved.code == 'fr'
    assert resolved.persistent
    assert policy.resolve('கால்குலேட்டரைத் திற').code == 'fr'
    policy.restore_automatic()
    assert policy.resolve('கால்குலேட்டரைத் திற').code == 'ta'


def test_the_owner_can_ask_to_return_to_automatic():
    policy = ReplyLanguagePolicy()
    policy.set_override('fr', persistent=True)
    assert policy.resolve('anything').code == 'fr'
    assert is_auto_request('back to automatic')
    policy.restore_automatic()
    assert policy.resolve('Please open the Calculator').code == 'en'


def test_a_fixed_selected_language_overrides_the_detection():
    policy = ReplyLanguagePolicy('fr')
    assert policy.resolve('Please open the Calculator').code == 'fr'
    policy.set_mode(AUTO)
    assert policy.resolve('Please open the Calculator').code == 'en'


def test_the_scope_of_an_override_is_explicit():
    assert explicit_language_request('answer in english') == 'en'
    assert explicit_language_request('réponds en français') == 'fr'
    assert explicit_language_request('தமிழ்ல சொல்லு') == 'ta'
    assert explicit_language_request('open the calculator') == ''
    assert override_scope('answer in english') == 'temporary'
    assert override_scope('always answer in english') == 'persistent'


# ── independent output languages ─────────────────────────────────────────────

def test_the_output_channels_stay_independent_of_the_conversation():
    languages = ArtifactLanguages(narration='en', caption='fr')
    resolved = languages.resolved('ta')
    assert resolved['narration'] == 'en'
    assert resolved['caption'] == 'fr'
    assert resolved['document'] == 'ta'
    assert resolved['website'] == 'ta'


def test_the_artifact_instruction_describes_only_the_different_channels():
    text = artifact_instruction({'narration': 'en', 'caption': 'fr'}, 'ta')
    assert 'narration' in text and 'caption' in text
    assert 'document' not in text
    assert 'conversation itself' in text


def test_every_artifact_channel_is_covered():
    assert set(ARTIFACT_CHANNELS) == {'narration', 'caption', 'document', 'website'}


def test_the_calculation_note_language_is_kept():
    assert CALCULATION_NOTE_LANGUAGE == 'ta'


# ── the capability matrix ────────────────────────────────────────────────────

def test_the_capability_matrix_covers_every_capability_and_language():
    rows = capability_rows()
    capabilities = {row['capability'] for row in rows}
    assert capabilities == {'online_recognition', 'online_speech', 'offline_recognition',
                            'offline_speech', 'action_commands'}
    for row in rows:
        assert row['language'] in ('en', 'ta', 'fr')
        assert row['backend']
        assert row['tested'] in ('unit-test-only', 'no-live-credential',
                                 'not-run-windows-only', 'live-verified')
        assert row['limitations']
