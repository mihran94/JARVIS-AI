"""Tamil, Tanglish and English, asked for the way the owner asks.

The acceptance sheet names one phrase for each language:

    Tamil     "ஜெமினி ல் தமிழ் வரலாறு பற்றி சொல்லு"
    Tanglish  "gemini la oru report download pannu"
    English   "Gemini, what is the capital of France"

and one request that names no provider, which has to be refused.

WHAT IS COVERED
    * the three phrases are understood, each in its own language;
    * the two Tanglish detectors in JARVIS agree with each other, so the
      same sentence is not Tanglish for the voice agent and English for
      the browser agent;
    * a request that names no provider is refused, and nothing is sent;
    * the spoken approval carries the code in English, in Tamil, in Tamil
      digit words and in English digit words, and a bare "yes" is never
      an approval.
"""
from automation.provider_browser import ProviderRequestError, parse_provider_request
from core.language_policy import ReplyLanguagePolicy, detect_language
from desktop.voice_approval import parse_voice_decision
from voice.tanglish import is_tanglish, language_for

TAMIL = 'ஜெமினி ல் தமிழ் வரலாறு பற்றி சொல்லு'
TANGLISH = 'gemini la oru report download pannu'
ENGLISH = 'Gemini, what is the capital of France'


def test_the_tamil_phrase_is_tamil():
    request = parse_provider_request(TAMIL)
    assert request.provider == 'gemini'
    assert request.language == 'ta'
    assert 'தமிழ்' in request.prompt
    assert request.target.url == 'https://gemini.google.com/app'


def test_the_tanglish_phrase_is_tanglish():
    request = parse_provider_request(TANGLISH)
    assert request.provider == 'gemini'
    assert request.language == 'ta'
    assert request.artifact_requested is True


def test_the_english_phrase_is_english():
    request = parse_provider_request(ENGLISH)
    assert request.provider == 'gemini'
    assert request.language == 'en'
    assert request.prompt == 'what is the capital of France'


def test_the_two_tanglish_detectors_agree_on_the_owners_phrase():
    """The voice agent and the browser agent must not disagree.

    They are two different word lists, and when they disagree the same
    sentence is answered in Tamil by one of them and in English by the
    other.
    """
    assert is_tanglish(TANGLISH) is True
    assert language_for(TANGLISH) == 'ta'
    assert detect_language(TANGLISH).code == 'ta'
    assert is_tanglish(ENGLISH) is False
    assert language_for(ENGLISH) == 'en'


def test_ordinary_english_is_not_tanglish():
    """The longer word list must not turn English into Tanglish."""
    for phrase in ('open the calculator and calculate 17 times 23',
                   'hello there',
                   'download the report from the website',
                   'what is the capital of France'):
        assert is_tanglish(phrase) is False, phrase
        assert language_for(phrase) == 'en', phrase


def test_a_request_that_names_no_provider_is_refused():
    try:
        parse_provider_request('what is the capital of France')
    except ProviderRequestError as error:
        assert 'Gemini or ChatGPT' in str(error)
    else:
        raise AssertionError('a request with no provider must be refused')


def test_the_conversation_language_follows_the_owner():
    policy = ReplyLanguagePolicy()
    assert policy.resolve(TAMIL).code == 'ta'
    tanglish = policy.resolve(TANGLISH)
    assert tanglish.code == 'ta'
    assert tanglish.tanglish is True
    assert policy.resolve(ENGLISH).code == 'en'


def test_the_spoken_approval_carries_the_code_in_every_language():
    for phrase in ('approve action 1 2 3 4 5 6',
                   'அனுமதி action 1 2 3 4 5 6',
                   'அனுமதி action ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு',
                   'approve action one two three four five six'):
        decision = parse_voice_decision(phrase)
        assert decision is not None, phrase
        assert decision.approved is True
        assert decision.code == '123456', phrase


def test_a_bare_yes_is_not_an_approval():
    for phrase in ('yes', 'ok', 'okay', 'sollunga'):
        assert parse_voice_decision(phrase) is None, phrase
