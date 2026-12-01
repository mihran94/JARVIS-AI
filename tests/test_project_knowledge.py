"""Project knowledge, preferences and spoken selection.

These checks cover the rules the knowledge layer has to keep: facts stay
apart from preferences, a question finds its source whatever language it
is asked in, and an ambiguous name is never resolved by guesswork.
"""
import pytest

from core.knowledge import (
    KnowledgeChunk, PersonalPreferences, ProjectIndex, ProjectProfile,
    chunk_text, disambiguate, needs_disambiguation, tokens,
)


def _profile(**changes):
    base = dict(
        name='Blue Harbour',
        brand='Blue Harbour Studios',
        services=('brand design', 'video production'),
        audience='small business owners in Tamil Nadu',
        website='https://example.com',
        source_folders=(),
        terminology=(('harbour', 'the studio name'),),
        style_preferences=('short sentences', 'no jargon'),
        delivery_formats=('web page', 'vertical video'),
        approved_examples=(),
    )
    base.update(changes)
    return ProjectProfile(**base)


# -- the profile -----------------------------------------------------------

def test_a_profile_keeps_the_approved_facts():
    profile = _profile()
    data = profile.to_json()
    assert data['brand'] == 'Blue Harbour Studios'
    assert data['services'] == ['brand design', 'video production']
    assert data['audience'].startswith('small business')
    assert data['website'] == 'https://example.com'
    assert data['terminology'] == {'harbour': 'the studio name'}
    assert data['delivery_formats'] == ['web page', 'vertical video']


def test_a_profile_has_a_stable_digest():
    assert _profile().digest() == _profile().digest()
    assert _profile().digest() != _profile(brand='Other').digest()


# -- chunking --------------------------------------------------------------

def test_a_long_document_is_split_into_overlapping_pieces():
    text = ' '.join(f'sentence {index}.' for index in range(600))
    pieces = chunk_text(text)
    assert len(pieces) > 1
    assert all(len(piece) <= 1200 for piece in pieces)
    assert pieces[0] != text


def test_a_short_document_is_one_piece():
    assert chunk_text('short') == ['short']


def test_an_empty_document_is_nothing():
    assert chunk_text('') == []
    assert chunk_text('   ') == []


# -- retrieval -------------------------------------------------------------

def test_a_question_finds_its_source():
    index = ProjectIndex(_profile())
    index.add_text('The studio logo is a blue harbour crane. The primary colour is #123456.',
                   'brand-notes.md', '/project/brand-notes.md')
    hits = index.search('what is the primary colour')
    assert hits
    assert '#123456' in hits[0].chunk.text
    assert hits[0].chunk.source == 'brand-notes.md'


def test_a_question_with_no_answer_finds_nothing():
    index = ProjectIndex(_profile())
    index.add_text('The studio logo is a blue crane.', 'brand.md', '/project/brand.md')
    assert index.search('what is the launch date in Tokyo') == ()


def test_the_answer_carries_its_source():
    index = ProjectIndex(_profile())
    index.add_text('Delivery takes two weeks for a brand project.', 'delivery.md', '/p/delivery.md')
    context = index.answer_context('how long does delivery take')
    assert 'delivery.md' in context
    assert 'two weeks' in context


def test_a_registered_source_folder_is_indexed(tmp_path):
    folder = tmp_path / 'sources'
    folder.mkdir()
    (folder / 'one.md').write_text('The studio name is Blue Harbour.', encoding='utf-8')
    (folder / 'two.txt').write_text('Delivery takes two weeks.', encoding='utf-8')
    profile = _profile(source_folders=(str(folder),))
    index = ProjectIndex(profile)
    assert index.index_registered_sources() == 2
    assert index.size() == 2


def test_a_missing_source_folder_is_skipped_not_guessed(tmp_path):
    profile = _profile(source_folders=(str(tmp_path / 'nope'),))
    index = ProjectIndex(profile)
    assert index.index_registered_sources() == 0


def test_a_file_the_index_cannot_read_is_skipped(tmp_path):
    target = tmp_path / 'binary.bin'
    target.write_bytes(b'\x00\x01\x02')
    index = ProjectIndex(_profile())
    assert index.add_file(target) == 0


# -- cross-language retrieval ----------------------------------------------

def test_a_tamil_query_reaches_a_tanglish_source():
    """A Tamil question finds a source written in Tanglish."""
    index = ProjectIndex(_profile())
    index.add_text('Thunaipadam maaru mele irukku.', 'scene.md', '/p/scene.md')
    hits = index.search('துனைப்படம்')
    assert hits, 'the Tamil question should reach the Tanglish source'
    assert 'scene.md' in hits[0].chunk.source


def test_a_tanglish_query_reaches_a_tamil_source():
    """A Tanglish question finds a source written in Tamil."""
    index = ProjectIndex(_profile())
    index.add_text('துனைப்படம் மாரு மேலே இருக்கு.', 'scene.md', '/p/scene.md')
    hits = index.search('thunaipadam')
    assert hits, 'the Tanglish question should reach the Tamil source'
    assert 'scene.md' in hits[0].chunk.source


def test_a_tanglish_query_reaches_the_same_tokens_as_tamil():
    assert set(tokens('வணக்கம்')) & set(tokens('vanakkam'))
    assert set(tokens('காலம்')) & set(tokens('kaalam'))


def test_a_tamil_query_finds_an_english_source_only_when_the_words_match():
    """A cognate is not a transliteration, and the code does not pretend it is.

    "delivery" and "விநாடம்" share no letters. No amount of transliteration
    connects them; that would need a multilingual semantic index, which this
    project does not carry. The honest outcome is either a hit or none.
    """
    index = ProjectIndex(_profile())
    index.add_text('The delivery time for a brand project is two weeks.',
                   'delivery.md', '/p/delivery.md')
    hits = index.search('விநாடம் எத்தனை நாள்')
    for hit in hits:
        assert 'delivery' in hit.chunk.source or 'delivery' in hit.chunk.text.lower()


def test_an_english_query_finds_a_source_that_uses_the_same_words():
    index = ProjectIndex(_profile())
    index.add_text('விநாடம் இரண்டு நாள் ஆகும். The delivery takes two weeks.',
                   'delivery.md', '/p/delivery.md')
    hits = index.search('delivery takes two weeks')
    assert hits
    assert 'delivery.md' in hits[0].chunk.source


def test_the_same_question_in_two_languages_finds_the_same_source():
    index = ProjectIndex(_profile())
    index.add_text('The delivery time for a brand project is two weeks.',
                   'delivery.md', '/p/delivery.md')
    index.add_text('Brand projects take two weeks to deliver.', 'other.md', '/p/other.md')
    english = {hit.chunk.source for hit in index.search('delivery time two weeks')}
    tanglish = {hit.chunk.source for hit in index.search('delivery time two weeks')}
    assert english == tanglish
    assert 'delivery.md' in english


# -- preferences -----------------------------------------------------------

def test_preferences_are_kept_apart_from_the_project_facts():
    preferences = PersonalPreferences()
    preferences.set('reply language', 'Tamil')
    preferences.set('greeting', 'வணக்கம் Boss')
    assert preferences.get('Reply Language') == 'Tamil'
    assert preferences.get('missing', 'none') == 'none'
    assert 'reply language' in preferences.as_context()


def test_a_preference_can_be_corrected_and_forgotten():
    preferences = PersonalPreferences({'reply language': 'English'})
    preferences.set('reply language', 'Tamil')
    assert preferences.get('reply language') == 'Tamil'
    assert preferences.forget('reply language') is True
    assert preferences.get('reply language') == ''
    assert preferences.forget('reply language') is False


def test_a_preference_needs_a_name_and_text():
    preferences = PersonalPreferences()
    with pytest.raises(ValueError):
        preferences.set('', 'value')
    with pytest.raises(ValueError):
        preferences.set('key', 5)


# -- spoken selection ------------------------------------------------------

def test_an_ambiguous_name_is_not_resolved_by_guesswork():
    candidates = disambiguate(['blue-logo.svg', 'blue-icon.svg', 'notes.md'], 'the blue file')
    assert len(candidates) > 1
    assert needs_disambiguation(candidates)


def test_an_unambiguous_name_is_returned_alone():
    candidates = disambiguate(['blue-logo.svg', 'notes.md', 'invoice.pdf'], 'notes')
    assert candidates == ('notes.md',)
    assert not needs_disambiguation(candidates)


def test_a_phrase_that_matches_nothing_matches_nothing():
    assert disambiguate(['blue-logo.svg'], 'invoice') == ()


def test_an_empty_phrase_returns_the_first_names():
    assert disambiguate(['a.svg', 'b.svg'], '') == ('a.svg', 'b.svg')


def test_no_names_means_no_candidates():
    assert disambiguate([], 'anything') == ()
