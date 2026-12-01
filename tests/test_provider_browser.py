"""The provider browser workflow, checked without a browser and without Qt.

Every rule the workflow promises is checked here:

    * a request is understood in Tamil, Tanglish and English;
    * the plan shows the exact website, the exact prompt and the exact file;
    * nothing is sent before the owner approves it;
    * the prompt is sent exactly once;
    * a cancelled or timed-out request cannot be resumed without a new
      approval;
    * a file is staged, verified and written to a fresh path, never over an
      existing one.
"""
import pytest

from automation import artifact
from automation import provider_browser as pb


def plan(prompt='hello', provider='gemini', **kwargs):
    return pb.ProviderPlan(provider=provider, url=pb.PROVIDERS[provider].url,
                            prompt=prompt, language='en', **kwargs)


# -- understanding the request ---------------------------------------------

def test_an_english_request_names_the_provider_and_keeps_the_prompt():
    request = pb.parse_provider_request('gemini, what is the capital of France')
    assert request.provider == 'gemini'
    assert request.prompt == 'what is the capital of France'
    assert request.artifact_requested is False


def test_a_tamil_request_is_understood():
    request = pb.parse_provider_request('ஜெமினி ல் தமிழ் வரலாறு பற்றி சொல்லு')
    assert request.provider == 'gemini'
    assert request.prompt == 'தமிழ் வரலாறு பற்றி சொல்லு'
    assert request.language == 'ta'


def test_a_tanglish_request_is_understood():
    request = pb.parse_provider_request('gemini la oru report ezhuthunga')
    assert request.provider == 'gemini'
    assert 'report' in request.prompt
    assert request.language == 'ta'


def test_chatgpt_can_be_named_too():
    request = pb.parse_provider_request('ask chatgpt to explain photosynthesis')
    assert request.provider == 'chatgpt'
    assert request.prompt == 'explain photosynthesis'


def test_a_quoted_prompt_is_used_exactly_as_it_was_written():
    request = pb.parse_provider_request(
        'ChatGPT, save this as a word document: "the four seasons in Tamil"')
    assert request.prompt == 'the four seasons in Tamil'
    assert request.artifact_requested is True
    assert request.artifact_kind == 'docx'


def test_a_word_inside_the_prompt_is_never_cut_apart():
    """A filler word that is part of a longer word stays in the prompt."""
    request = pb.parse_provider_request('gemini la write a report in Tamil about rain')
    assert 'in' in request.prompt
    assert 'Tamil' in request.prompt
    assert request.prompt.startswith('write')


def test_a_tamil_word_is_never_cut_apart():
    request = pb.parse_provider_request('ஜெமினி ல் கொடும்பு பற்றி சொல்லு')
    assert 'கொடும்பு' in request.prompt


def test_a_request_for_a_file_is_noticed_and_typed():
    request = pb.parse_provider_request(
        'Gemini la, tell me about the Tamil literature and download it as pdf')
    assert request.artifact_requested is True
    assert request.artifact_kind == 'pdf'
    assert 'download' not in request.prompt.lower()
    assert 'pdf' not in request.prompt.lower()


def test_a_request_with_nothing_to_ask_is_refused():
    with pytest.raises(pb.ProviderRequestError):
        pb.parse_provider_request('gemini')
    with pytest.raises(pb.ProviderRequestError):
        pb.parse_provider_request('   ')


def test_a_request_that_names_no_provider_is_refused():
    """Every other spoken command must not become a browser question."""
    with pytest.raises(pb.ProviderRequestError):
        pb.parse_provider_request('what is the capital of France')
    with pytest.raises(pb.ProviderRequestError):
        pb.parse_provider_request('open the browser')


def test_a_very_long_request_is_refused():
    with pytest.raises(pb.ProviderRequestError):
        pb.parse_provider_request('gemini ' + 'a' * (pb.MAX_PROMPT_CHARS + 10))


# -- the plan the owner is shown -------------------------------------------

def test_the_review_names_the_exact_website_and_prompt():
    text = plan('what is 17 times 23').review_text()
    assert 'https://gemini.google.com/app' in text
    assert 'what is 17 times 23' in text


def test_the_review_names_the_exact_destination_when_a_file_is_wanted(tmp_path):
    destination = tmp_path / 'answer.pdf'
    text = plan('a report', artifact_requested=True, artifact_kind='pdf',
                filename='answer.pdf', destination=str(destination)).review_text()
    assert str(destination) in text
    assert 'pdf' in text


def test_the_plan_is_a_stable_identity():
    first = plan('same prompt')
    second = plan('same prompt')
    assert first.digest() == second.digest()
    assert first.digest() != plan('a different prompt').digest()


def test_a_plan_proposes_a_fresh_file_and_never_an_existing_one(tmp_path):
    (tmp_path / 'gemini-answer.txt').write_text('older answer')
    request = pb.parse_provider_request('gemini la oru report download pannu')
    built = pb.build_plan(request, tmp_path)
    assert built.destination.endswith('gemini-answer (1).txt')
    assert not built.destination.endswith('/gemini-answer.txt')


# -- the approval boundary --------------------------------------------------

def test_nothing_is_sent_before_the_owner_approves():
    workflow = pb.ProviderWorkflow(plan())
    sent = []
    with pytest.raises(pb.ProviderWorkflowError):
        workflow.submit(lambda p: sent.append(p))
    assert sent == []


def test_an_approved_plan_is_sent_exactly_once():
    workflow = pb.ProviderWorkflow(plan())
    sent = []
    workflow.approve()
    workflow.submit(lambda p: sent.append(p))
    assert len(sent) == 1
    with pytest.raises(pb.ProviderWorkflowError):
        workflow.submit(lambda p: sent.append(p))
    assert len(sent) == 1


def test_a_second_approval_is_refused():
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    with pytest.raises(pb.ProviderWorkflowError):
        workflow.approve()


def test_the_ledger_refuses_a_plan_that_was_already_sent():
    ledger = pb.ProviderLedger()
    ledger.claim('abc')
    with pytest.raises(pb.ProviderWorkflowError):
        ledger.claim('abc')
    assert ledger.claimed('abc') is True


def test_a_plan_that_never_reached_the_provider_can_be_tried_again():
    ledger = pb.ProviderLedger()
    workflow = pb.ProviderWorkflow(plan(), ledger)
    workflow.approve()

    def fail(_plan):
        raise RuntimeError('the browser was not ready')

    with pytest.raises(RuntimeError):
        workflow.submit(fail)
    assert ledger.claimed(workflow.digest) is False
    assert workflow.state == pb.FAILED


def test_a_failed_plan_can_be_started_again_with_a_new_approval():
    ledger = pb.ProviderLedger()
    workflow = pb.ProviderWorkflow(plan(), ledger)
    workflow.approve()
    workflow.cancel('the owner stopped it')
    assert workflow.state == pb.CANCELLED

    second = workflow.next_attempt()
    assert second.state == pb.PREPARED
    assert second.attempt == 2
    sent = []
    with pytest.raises(pb.ProviderWorkflowError):
        second.submit(lambda p: sent.append(p))
    assert sent == []


def test_a_cancelled_request_cannot_be_resumed():
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    workflow.cancel()
    with pytest.raises(pb.ProviderWorkflowError):
        workflow.submit(lambda p: None)


def test_the_ledger_survives_a_cancelled_workflow():
    """A cancelled request is recorded, and it is never sent again silently.

    The same request may not be sent twice. A *new* request for the same
    content is a deliberate repeat, and it is allowed, because the owner
    approved it again.
    """
    ledger = pb.ProviderLedger()
    workflow = pb.ProviderWorkflow(plan(), ledger)
    workflow.approve()
    workflow.submit(lambda p: None)
    workflow.cancel()
    assert ledger.outcome(workflow.digest) == 'dispatched'

    # The same request identity may not be sent again.
    with pytest.raises(pb.ProviderWorkflowError):
        ledger.claim(workflow.digest, workflow.request_id)

    # A new request is a new identity, and it needs its own approval.
    again = pb.ProviderWorkflow(plan(), ledger)
    again.approve()
    again.submit(lambda p: None)
    assert ledger.outcome(again.digest) == 'dispatched'
    assert again.request_id != workflow.request_id


# -- the answer --------------------------------------------------------------

def test_the_answer_is_captured_when_it_stops_changing():
    clock = [0.0]
    pages = iter(['typing', 'typing mor', 'typing more', 'typing more'])
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    workflow.submit(lambda p: None)

    def read():
        clock[0] += 0.5
        return next(pages, 'typing more')

    answer = workflow.wait_for_answer(read, timeout=30, settle=1.0, poll=0.5,
                                      clock=lambda: clock[0], sleeper=lambda s: None)
    assert answer.text == 'typing more'
    assert workflow.state == pb.COMPLETED


def test_an_answer_that_never_arrives_is_a_timeout_not_an_invention():
    clock = [0.0]
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    workflow.submit(lambda p: None)

    def read():
        clock[0] += 5
        return ''

    with pytest.raises(pb.ProviderWorkflowError):
        workflow.wait_for_answer(read, timeout=10, settle=1.0, poll=0.5,
                                 clock=lambda: clock[0], sleeper=lambda s: None)
    assert workflow.state == pb.TIMED_OUT
    assert workflow.response == ''


def test_a_cancelled_workflow_stops_waiting():
    workflow = pb.ProviderWorkflow(plan())
    workflow.approve()
    workflow.submit(lambda p: None)

    def read():
        workflow.cancel('the owner stopped it')
        return 'never mind'

    with pytest.raises(pb.ProviderWorkflowError):
        workflow.wait_for_answer(read, timeout=30, settle=1.0, poll=0.5,
                                 sleeper=lambda s: None)
    assert workflow.state == pb.CANCELLED


def test_an_answer_is_trimmed_and_never_invented():
    assert pb.normalise_response('  hello   world \n') == 'hello world'
    assert pb.normalise_response('') == ''
    assert pb.normalise_response('x' * (pb.MAX_RESPONSE_CHARS + 500)) == \
        'x' * pb.MAX_RESPONSE_CHARS


# -- the artifact -----------------------------------------------------------

def test_a_file_is_staged_verified_and_written_to_a_fresh_path(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(b'%PDF-1.4\n%%EOF\n')
    destination = tmp_path / 'gemini-answer.pdf'
    result = artifact.finalise(staged, destination, 'pdf')
    assert result.ok
    assert result.path == str(destination)
    assert destination.exists()


def test_an_existing_file_is_never_overwritten(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(b'%PDF-1.4\n%%EOF\n')
    destination = tmp_path / 'taken.pdf'
    destination.write_bytes(b'earlier')
    result = artifact.finalise(staged, destination, 'pdf')
    assert not result.ok
    assert destination.read_bytes() == b'earlier'


def test_a_file_of_the_wrong_type_is_refused_and_leaves_nothing_behind(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(b'just words, not a pdf')
    destination = tmp_path / 'answer.pdf'
    result = artifact.finalise(staged, destination, 'pdf')
    assert not result.ok
    assert not destination.exists()


def test_the_artifact_review_names_the_exact_path_and_type(tmp_path):
    staged = tmp_path / 'staged.pdf'
    staged.write_bytes(b'%PDF-1.4\n%%EOF\n')
    destination = tmp_path / 'gemini-answer.pdf'
    proposal = artifact.propose(staged, destination, source='https://gemini.google.com/app')
    text = proposal.review_text()
    assert str(destination) in text
    assert 'pdf' in text


# -- the summary the owner reads -------------------------------------------

def test_the_summary_says_what_happened():
    workflow = pb.ProviderWorkflow(plan())
    assert 'Ready' in workflow.summary()
    workflow.approve()
    assert 'Approved' in workflow.summary()
    workflow.submit(lambda p: None)
    assert 'sent' in workflow.summary().lower()
    workflow.cancel()
    assert 'cancelled' in workflow.summary().lower()


# -- the dispatch evidence -------------------------------------------------

def test_the_ledger_refuses_the_same_request_twice():
    ledger = pb.ProviderLedger()
    ledger.claim('digest-one', 'request-one')
    with pytest.raises(pb.ProviderWorkflowError):
        ledger.claim('digest-one', 'request-one')


def test_a_deliberate_repeat_is_allowed_and_recorded():
    """The owner asking the same thing again is a new request."""
    ledger = pb.ProviderLedger()
    ledger.claim('digest-one', 'request-one')
    ledger.record('digest-one', 'request-one', 'sent')
    ledger.claim('digest-one', 'request-two')
    ledger.record('digest-one', 'request-two', 'sent')
    assert ledger.outcome('digest-one') == 'sent'


def test_the_dispatch_evidence_survives_a_restart(tmp_path):
    path = tmp_path / 'provider-dispatches.json'
    ledger = pb.ProviderLedger(path)
    ledger.claim('digest-one', 'request-one')
    ledger.record('digest-one', 'request-one', 'unknown')

    reopened = pb.ProviderLedger(path)
    assert reopened.claimed('digest-one') is True
    assert reopened.outcome('digest-one') == 'unknown'
    with pytest.raises(pb.ProviderWorkflowError):
        reopened.claim('digest-one', 'request-one')


def test_an_unknown_outcome_is_never_given_back():
    """A prompt that may have reached the provider is not released."""
    ledger = pb.ProviderLedger()
    workflow = pb.ProviderWorkflow(plan(), ledger)
    workflow.approve()
    with pytest.raises(pb.ProviderDispatchUnknown):
        workflow.submit(lambda p: (_ for _ in ()).throw(
            pb.ProviderDispatchUnknown('the click may have gone through')))
    assert workflow.state == pb.UNKNOWN
    assert ledger.claimed(workflow.digest) is True
    assert ledger.outcome(workflow.digest) == 'unknown'


def test_a_request_that_never_left_may_be_tried_again():
    ledger = pb.ProviderLedger()
    workflow = pb.ProviderWorkflow(plan(), ledger)
    workflow.approve()
    with pytest.raises(RuntimeError):
        workflow.submit(lambda p: (_ for _ in ()).throw(RuntimeError('the browser was not ready')))
    assert workflow.state == pb.FAILED
    assert ledger.claimed(workflow.digest) is False


def test_a_sent_request_is_recorded_as_sent():
    ledger = pb.ProviderLedger()
    workflow = pb.ProviderWorkflow(plan(), ledger)
    workflow.approve()
    workflow.submit(lambda p: None)
    workflow.accept_answer('the answer')
    assert ledger.outcome(workflow.digest) == 'sent'
