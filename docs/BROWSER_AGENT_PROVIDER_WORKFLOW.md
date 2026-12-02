# The browser agent: one provider request, end to end

Author: M. Mihran (owner) · Branch `feat/browser-agent-provider-workflow-m1`
· Base `main` at `ffbff552c101c4b98a09df3affb185ac26bc84d5`
· Pull request #142 (draft)

## What this milestone adds

One real provider workflow — ask **Gemini** or **ChatGPT** a question in
the authorized browser session — with every boundary the owner asked for in
place:

| Requirement | Where it lives | Checked by |
| --- | --- | --- |
| Understand Tamil, Tanglish and English requests | `automation/provider_browser.py::parse_provider_request` | `tests/test_provider_browser.py` |
| Open the correct site in an authorized session | `automation/provider_session.py::ProviderSession.open` | `tests/test_provider_session_live.py` |
| Show the exact destination and the proposed prompt | `ProviderPlan.review_text` | `tests/test_provider_browser.py` |
| Obtain explicit approval before submission | `ProviderWorkflow.approve` / `_begin_submit` | `tests/test_provider_browser.py`, `tests/test_provider_workflow.py` |
| Approve **by voice**, with the trusted code of the review on screen | `desktop/app.py::arm_provider_voice_review`, `automation/provider_approval.py` | `tests/test_provider_approval.py` |
| Answer only the turn that was just sent | `ProviderSession.snapshot` / `read_new_answer` | `tests/test_provider_workflow.py`, `tests/test_provider_session_live.py` |
| Wait for the provider to finish writing, not for a pause | `ProviderSession.generation_complete` | `tests/test_provider_session_live.py` |
| Keep each provider in its own authorized profile | `automation/provider_session.py::provider_profile`, `ProviderControl._worker_for` | `tests/test_provider_workflow.py` |
| Treat a sending of unknown outcome as unknown | `ProviderDispatchUnknown`, `ProviderLedger` | `tests/test_provider_browser.py`, `tests/test_provider_workflow.py` |
| Save the file without replacing anything | `automation/artifact.py::finalise_exclusive` | `tests/test_provider_artifact.py` |
| Read the approved prompt back before sending it | `ProviderSession.submit` | `tests/test_provider_session_live.py` |
| Submit exactly once | `ProviderWorkflow.submit` / `submit_async`, `ProviderLedger` | `tests/test_provider_browser.py`, `tests/test_provider_workflow.py` |
| Wait for a genuine response | `ProviderWorkflow.wait_for_answer`, `ProviderSession.read_answer` | `tests/test_provider_workflow.py`, `tests/test_provider_session_live.py` |
| Capture the real result | `ProviderWorkflow.accept_answer` | `tests/test_provider_workflow.py` |
| Show the proposed local destination before downloading | `ProviderPlan.destination`, `artifact.suggest_destination` | `tests/test_provider_browser.py` |
| Download to a fresh file, validate type and contents, report the exact path | `automation/artifact.py` (`finalise`, `verify_artifact`) | `tests/test_provider_browser.py` |
| Cancellation, timeouts and safe recovery without duplicate submissions | `ProviderWorkflow.cancel` / `timeout` / `next_attempt`, `ProviderLedger` | `tests/test_provider_browser.py` |
| Never bypass authentication, CAPTCHA or approval | `ProviderSession._check_boundary`, `security.policy` approvals | `tests/test_provider_session_live.py` |

## The order of events

```
speech or text
   │
   ├─ parse_provider_request ── names the provider, the prompt, the file
   │     └─ refused when no provider is named, so no other command is swallowed
   │
   ├─ build_plan ── the exact website, the exact prompt,
   │                and the exact fresh file path
   │
   ├─ owner approval
   │     ├─ by voice: a six-digit code on the review, said in the same
   │     │  voice session, with the same microphone consent, in the same
   │     │  conversation, before the review expires
   │     └─ typed: the ordinary confirmation
   │     └─ nothing reaches the browser before this, in any approval mode
   │
   ├─ open the provider page in that provider's own authorized profile
   │     └─ a redirect to another site is refused
   │     └─ a password box or a CAPTCHA stops the request
   │
   ├─ take the conversation snapshot ── what is already on the page is
   │                                   not the answer to this request
   │
   ├─ write the approved prompt into the prompt box  (nothing sent yet)
   │     └─ the text is read back; a missing readback is not a verification
   │
   ├─ send  ── once. The ledger remembers the request, so a second
   │            attempt with the same request is refused.
   │     └─ the origin, the sign-in boundary and the prompt are checked
   │        again immediately before the click
   │     └─ a click that fails is an *unknown* outcome: the prompt may
   │        have reached the provider, so it is not sent again by itself
   │
   ├─ read the new answer until the provider has finished writing it
   │     └─ the provider's own stop control is the proof, not a pause
   │     └─ no answer within the timeout is a timeout, never a guess
   │
   └─ when a file was asked for:
        stage the download ── under a unique name
        └─ a separate review names the exact path, the type, the size
           and the digest
        └─ save and verify ── the bytes are checked against the reviewed
           bytes, the file is created exclusively, and the file on disk is
           read back before the result is reported
```

## The voice path

`desktop/app.py::on_voice_transcript` now has one more step in its chain:
`prepare_spoken_provider(text)`. It returns `False` for anything that is
not a provider request, so every other spoken command is untouched.

A request that does **not** name a provider is refused by the parser
(`Say which provider to use: Gemini or ChatGPT.`). Guessing a provider
would have turned every spoken command into a browser question.

### The approval is spoken, not clicked

The provider request uses the **existing trusted spoken-approval
mechanism**, the same one the Calculator and CapCut reviews use:

* `desktop/app.py::arm_provider_voice_review` gives the review a
  six-digit code, exactly as `arm_voice_desktop_approval` does;
* the review is bound to the exact action and its fingerprint, the
  conversation (`session`), the microphone consent (`consent_revision`),
  the voice session (`origin`) and a ninety-second expiry;
* the decision is read with `desktop/voice_approval.py::parse_voice_decision`,
  which understands English, Tamil and the spoken number words, and never
  accepts a bare "yes";
* the rules live in `automation/provider_approval.py`, so they are
  checked without a window. `decision_problem` returns the real reason a
  decision was refused: a wrong code, a changed conversation, a revoked
  microphone permission, a different voice session, an expired review, a
  changed plan or a changed review;
* the code is consumed before the request runs, so a duplicate final
  transcript cannot approve it twice;
* an Emergency Stop refuses the decision.

A typed request (`provider …` in the Automation panel) uses the ordinary
confirmation instead, because there is no voice turn to approve it.

### Stop, cancellation and recovery

* A result that belongs to a request that is no longer current is
  dropped. A late callback may not publish a success and may not replace
  a newer request (`automation/provider_approval.py::RequestRegistry`).
* A finished request gives up the cancellation slot, so it never
  intercepts a later cancellation.
* A cancelled request is not resumed. The next attempt is a new request
  with a new identity and a new approval.
* Emergency Stop stops the running request, and the window's close stops
  the worker thread **before** Qt destroys it; a thread that will not stop
  is left alone rather than destroyed.
* Each provider has its own worker and its own browser profile, and a
  retired worker is never reused.

## The honest limit

`tests/test_provider_session_live.py` drives a **real Chromium** against a
**local control server** that imitates a provider page. It proves that the
driver opens the page, writes the prompt, sends once, reads the answer,
refuses a second send, and refuses a password page.

It proves **nothing** about Gemini or ChatGPT themselves, and it is never
reported as if it did. The real-provider acceptance is the checklist below,
and it has not been run.

## Live acceptance checklist (NOT RUN — needs an authorized Windows machine)

The owner's own machine, with the owner's signed-in browser session, the
owner's Gemini or ChatGPT account, and the owner's microphone and speaker.

- [ ] Record the commit SHA, the Windows version, the browser version and the provider used.
- [ ] **Voice, Tamil.** Say: `ஜெமினி ல் 17 க.multiplied by 23 என்ன?` — confirm the
      review shows `https://gemini.google.com/app` and the exact prompt.
- [ ] **Voice, Tanglish.** Say: `gemini la oru report download pannu` — confirm the
      review names the exact website, the prompt and the exact `.txt` path.
- [ ] **Voice, English.** Say: `Gemini, what is the capital of France` — confirm the
      review, then approve by voice.
- [ ] **Approval.** Confirm that nothing is sent before the approval, and that the
      approval review names the exact prompt.
- [ ] **Once.** Confirm that the browser sends the prompt exactly once, and that a
      second approval of the same request is refused.
- [ ] **Genuine answer.** Confirm that the captured answer is the provider's real
      answer and is not invented, and that it arrives in the M-CORE browser panel.
- [ ] **Artifact.** Confirm that the proposed path is shown *before* the download, that
      the download is staged, that the file is verified by content, and that the exact
      final path is reported.
- [ ] **No overwrite.** Confirm that an existing file at the target path is never
      replaced, and that a fresh name is proposed instead.
- [ ] **Cancellation.** Cancel mid-answer; confirm the request stops, that no partial
      answer is presented as a result, and that the next attempt needs a new approval.
- [ ] **Timeout.** Confirm that a provider that never answers ends as a timeout and is
      reported as a timeout.
- [ ] **Sign-in and CAPTCHA.** Confirm that a provider asking the owner to sign in or
      to prove they are human stops the request with a readable reason, and that
      nothing is typed into a password field.
- [ ] **Emergency Stop.** Confirm that Emergency Stop ends a running provider request
      and that the browser session closes.
- [ ] **Recovery.** Confirm that after a cancellation or a crash, the next request
      needs a new approval and the old approval is not replayed.

## Test results for this milestone

Run in this development environment (Linux, Python 3.11; **no PySide6
installed**, so the Qt suite is blocked here and runs in the project's own
CI instead).

| Suite | Command | Result |
| --- | --- | --- |
| Provider workflow rules | `pytest tests/test_provider_browser.py` | **PASS** — 30 passed |
| Provider orchestration | `pytest tests/test_provider_workflow.py` | **PASS** — 6 passed |
| Real browser driver | `pytest tests/test_provider_session_live.py` | **PASS** — 2 passed (real Chromium, control server) |
| New tests together | 38 passed | **PASS** |
| Existing Qt-free suite | 93 files of the repository's 194 test files | see the milestone report |
| Existing Qt suite (PySide6) | not runnable here | **BLOCKED** — `ModuleNotFoundError: No module named 'PySide6'`; the project's CI installs it and runs it |

The two browser tests were run against a real Chromium at
`/usr/local/bin/chromium`; they are not simulations of a browser.

## Blockers for this milestone

1. **No authorized Windows machine.** Every item in the live checklist is
   **BLOCKED** until one is available. Nothing in this milestone may be
   reported as physically accepted before then.
2. **No provider account or key in this environment.** The owner's Gemini
   or ChatGPT session is on the owner's machine.
3. **Chromium in this container cancels downloads.** That is why the
   artifact download was verified against the existing staged-download and
   verification rules (`automation/artifact.py`, 20 passing checks) rather
   than through a live provider download here.
4. **PySide6 is not installed here.** The desktop layer
   (`desktop/provider_browser.py`) and its four `desktop/app.py` hooks were
   written against the existing window patterns but could not be executed
   in this environment; they are verified by the project's CI.
