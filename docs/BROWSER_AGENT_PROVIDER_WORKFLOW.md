# The browser agent: one provider request, end to end

Author: M. Mihran (owner) · Branch `feat/browser-agent-provider-workflow`
· Base `main` at `ffbff552c101c4b98a09df3affb185ac26bc84d5`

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
   ├─ owner approval (security.policy, one-use token)
   │     └─ nothing reaches the browser before this
   │
   ├─ open the provider page in the authorized profile
   │     └─ a redirect to another site is refused
   │     └─ a password box or a CAPTCHA stops the request
   │
   ├─ write the approved prompt into the prompt box  (nothing sent yet)
   │
   ├─ send  ── once. The ledger remembers the plan, so a second
   │            attempt with the same plan is refused.
   │
   ├─ read the answer until it stops changing
   │     └─ no answer within the timeout is a timeout, never a guess
   │
   └─ when a file was asked for:
        stage the download ── a separate review names the exact path,
        │                      the type, the size and the digest
        └─ save and verify ── a fresh path, never overwriting an existing file
```

## The voice path

`desktop/app.py::on_voice_transcript` now has one more step in its chain:
`prepare_spoken_provider(text)`. It returns `False` for anything that is
not a provider request, so every other spoken command is untouched.

A request that does **not** name a provider is refused by the parser
(`Say which provider to use: Gemini or ChatGPT.`). Guessing a provider
would have turned every spoken command into a browser question.

Emergency Stop stops a running provider request, and a request that is
stopped is not resumed: the next attempt is a new plan with a new
approval.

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
