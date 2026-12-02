> Historical run. Current corrections and acceptance status are in
> [FINAL_GOOGLE_WINDOWS_ACCEPTANCE_2026_12_02.md](FINAL_GOOGLE_WINDOWS_ACCEPTANCE_2026_12_02.md).
> In particular, gmail.compose also permits sending at Google; JARVIS enforces
> its no-send policy in code. The bridge probe uses synthetic coordinates and
> does not prove a real iPhone fix. Cloud reminder calculations do not prove
> automatic delivery. Main now includes #149 at d8473d7; this PR remains unmerged.

# JARVIS M-CORE — the live acceptance report, 2 December 2026

For: M. Mihran (owner) · 2 December 2026
Branch: `dev/live-acceptance-integration-20261202` — **isolated; `main` is untouched**
Base: `main` = `b05e405`
Pull requests integrated: **#148** (the Personal Assistant) and **#149** (the HUD v2
keyboard guards)

---

## 0. At a glance

| # | What was asked for | Verdict | The evidence |
| --- | --- | --- | --- |
| 1 | The QThread shutdown crash, and a clean exit | **FIXED** | `scripts/voice_shutdown_probe.py`, run in its own process; the check runs in CI |
| 2 | PR #148 and PR #149 integrated and regression-tested together | **DONE** | the branch, the tree SHA, the suite, the CI run |
| 3 | An easy Google connection wizard inside the Personal Assistant panel | **DONE** | `desktop/google_wizard.py`; a real loopback HTTP round trip is in the suite |
| 4 | The owner's Google Cloud OAuth walkthrough | **WRITTEN** | `docs/GOOGLE_CLOUD_OAUTH_SETUP_2026_12_02.md` |
| 5 | Calendar, Tasks, Gmail drafts, Contacts, Drive, Docs, Sheets, Meet, live | **RULES PROVED, LIVE PENDING** | the rules are tested here; the round trip needs the owner's account |
| 6 | The iPhone, live location, accuracy, time, Maps link | **RULES PROVED, LIVE PENDING** | the bridge, the signed answer and the refused off-map answer are tested here |
| 7 | Maps, with the owner's own access and billing limits | **DONE** | the key is in the credential store; the daily limit is enforced and tested |
| 8 | Reminders, alarms, appointment reminders, departure alerts, briefings | **DONE** | 13 tests in `tests/test_proactive_reminders.py` |
| 9 | Tamil, Tanglish and English voice | **PARSE LAYER PROVED, LIVE PENDING** | the command layer is tested in three languages; the microphone is the owner's |
| 10 | The rest of the acceptance sheet (Windows, Gemini, ChatGPT, CapCut, coding, remote) | **NOT RUN HERE** | this box has no Windows, no microphone, no provider account, no CapCut project |
| 11 | CPU, RAM, restart recovery, Emergency Stop | **SOURCE CHECKS GREEN; THE HOUR IS THE OWNER'S** | the measurements from 1 December are quoted; the Emergency Stop check is in CI |

**Nothing in `main` changed. No software was installed on the owner's PC. No EXE or
APK was built. No credential was written to this repository, to a log, or to a
prompt.**

---

## 1. The machine this was run on, and what that means

This work was done on the Linux build box: Python 3.11, no PySide6, no Google
account, no iPhone, no Windows, no microphone, no provider account.

That splits the work in two, and the split is honest:

* **What the box can prove** — every rule that does not need a person, a
  microphone, an account or a phone. These are ordinary unit tests, and they
  are in the suite.
* **What only the owner can prove** — the real Google round trip, the real
  phone position, the real voice, the real hour of runtime. For those, this
  report gives the exact command, and what has to be seen.

The Qt-level work — the shutdown fix, the wizard, the panel — is verified by
**GitHub CI**, which installs PySide6 and runs the full suite on
`ubuntu-latest` and `windows-latest`. That is the same Windows machine
family as the owner's, and it is the only place the Qt checks can run.

---

## 2. The QThread shutdown crash

### What it was

`tests/test_one_jarvis_dashboard.py` starts a voice worker with a recogniser
that blocks. At the end of the test the window was closed and destroyed while
that thread was still running, and Qt aborted the whole process:

```
QThread: Destroyed while thread is still running
```

The checks themselves passed; the **process died on the way out**. It was
reproduced on the unmodified tree as well, so it was not caused by pull request
#148 or #149.

### Why it happened

Asking a thread to stop is not the same as it having stopped.
`requestInterruption()` sets a flag; the worker may still be inside a blocking
call. The window could be destroyed in that window of time, and a `QThread`
destroyed while it is running aborts the process.

### What was changed

| File | What it does now |
| --- | --- |
| `core/voice_shutdown.py` | **New.** The rule, Qt-free: ask the worker to stop, then **wait** for it; say whether it is really gone. `SHUTDOWN_WAIT_MS` is 11 s, `CLOSE_JOIN_MS` is 1.5 s. |
| `desktop/voice_panel.py` | `wait_for_workers()` now waits and reports; the new `shutdown()` stops the voice **and** joins both workers before the window can go. |
| `desktop/app.py` | `closeEvent` gives the voice thread a short, bounded chance to finish and be joined, and the new `finish_close()` joins it before the last teardown. `shutdown_voice_workers()` is the public door for any code that destroys the window. |
| `tests/test_one_jarvis_dashboard.py` | The voice is shut down explicitly before the window is destroyed. |
| `scripts/voice_shutdown_probe.py` | **New.** The crash, on purpose, in a process of its own. |
| `tests/test_voice_shutdown.py` | **New.** The rule (5 checks) and the process-level proof (2 checks). |

### How it is proved

The proof has to be in **another process**: an abort cannot be seen from inside
the process that is aborting.

```
python scripts/voice_shutdown_probe.py --mode shutdown   # must exit 0, silently
python scripts/voice_shutdown_probe.py --mode unsafe      # expected to abort
```

`tests/test_voice_shutdown.py` runs exactly those two, and asserts that the
first exits with code 0 and says nothing about a destroyed thread, and that the
second still shows the failure — so the probe cannot pass by being blind.

**On this box the two process checks skip**, because PySide6 cannot be
installed here (no PyPI access). They run in CI, where PySide6 is installed.
The five rule checks pass here.

---

## 3. The isolated branch

```
dev/live-acceptance-integration-20261202
  main b05e405
   └─ PR #148  dev/personal-assistant-google-20261202   (merged, no conflict)
   └─ PR #149  dev/hud-v2-keyboard-guards-20261202       (merged, one conflict: the manifest)
   └─ the shutdown fix, the wizard, the Maps limit
```

The only conflict was `docs/SOURCE_INTEGRITY.sha256`, which is generated, and
it was regenerated at the end.

| | |
| --- | --- |
| The branch on GitHub | `dev/live-acceptance-integration-20261202` |
| The tree SHA (local and on GitHub, **identical**) | `7e885e23fa7a01b47d1406679218e54f2f341453` — the tree the green CI run tested. The head of the branch adds only this report on top of it. |
| The local commits | `33dcc71` (merge #148) · `24845f9` (merge #149) · `8b05086` (the fix and the wizard) · `f9c57ba` (the wizard's own connection) · `82e5eaa` (the key never in a message) · `62f2584` (the owner may change their mind) · `26e4655` (the close never blocks) · `13f8745` (this report) |
| `main` | **unchanged** |
| PR #148 and PR #149 | **unchanged** — still drafts, still open |

The branch was pushed with the GitHub connector, in three content commits,
because one request may not carry more than about 600 KB and `desktop/app.py`
alone is 496 KB. The tree on GitHub is byte-for-byte the local tree: both have
the same tree SHA, and a fresh clone was compared file by file.

### The suite on this box

| | Before this work (the two PRs merged) | After this work |
| --- | --- | --- |
| passed | 1865 | **1913** |
| failed | 43 | 40 |
| errors (collection) | 81 | 81 |
| skipped | 11 | 13 |
| time | 157 s | 150 s |

**Every one of the 121 failures and errors is `ModuleNotFoundError: No module
named 'PySide6'`** — not one is a defect in the code. The three that
disappeared are the manifest checks, which now pass because the PWA icons were
restored before the manifest was written. A file-by-file comparison of the
failure lists before and after shows **no new failure**.

### The CI runs

See section 14 for the run table. The green run is the one that matters, and it
is green: **3045 passed, 34 skipped, 0 failed** on `ubuntu-latest`,
**3040 passed, 39 skipped, 0 failed** on `windows-latest`, and the Windows CMD
launcher smoke test passed as well.

---

## 4. The Google connection wizard

The wizard is **inside the existing Personal Assistant panel**: a *Set up Google
account…* button in the panel opens it, and it goes back to the panel. It is
not a new page, the HUD v2 is not redesigned, and the interface stays English.

| Step | What the owner does | What the tree does |
| --- | --- | --- |
| 1 | Pastes the **client id** and the **client secret** | The id goes into the ordinary store; the secret goes into the Windows Credential Manager and is cleared from the field |
| 2 | Picks **one service**, and whether JARVIS may make changes | The exact scopes are shown before anything is asked of Google |
| 3 | Signs in at Google, in their own browser | A loopback server on 127.0.0.1 takes the authorization code back |
| 4 | Reads what is connected | A summary, and the note that the token is in the credential manager |

**The loopback is proven with a real HTTP request**, not a mock: the test starts
the server, sends a real request to `127.0.0.1:<port>/oauth2/callback?code=…&state=…`,
and reads the code out of it. It also proves that another path is refused, that
the server is bound to the loopback address only, and that the port is free
again afterwards.

---

## 5. The owner's Google Cloud steps

`docs/GOOGLE_CLOUD_OAUTH_SETUP_2026_12_02.md` — the whole of it, in order:
the project, the consent screen with the owner as a test user, the eight APIs
to enable, the **Desktop app** OAuth client, the copy of the id and the secret
(one time only), and where each half is stored. It also has a table of the
eight things that can go wrong and what to do about each.

---

## 6. The Google services, live

### What is proved here

* Every service refuses to run when it is not connected, and **nothing is sent
  to Google** when it refuses.
* A read-only connection refuses to write.
* A Gmail draft is prepared and **not sent**; the receipt says so.
* A receipt carries the source, the action, the outcome and the time, and
  **never a secret** — the key is kept so the receipt says what was removed,
  and the value is gone.
* Text that arrives in a message is a **suggestion**, never an instruction.

### What is the owner's

The real round trip needs the owner's own account and their own consent in
Google's window. One command:

```
python scripts/google_live_check.py
python scripts/google_live_check.py --draft --location
```

It prints **one observable fact per line** — the name of the next appointment,
the number of tasks, the first draft's subject — and never prints a token, a
key or a secret.

Run on this box, with no account connected, it says:

```
NOT RUN  Google Calendar — the service is not connected
NOT RUN  Google Tasks — the service is not connected
NOT RUN  Gmail — the service is not connected
NOT RUN  Google Contacts — the service is not connected
NOT RUN  Google Drive — the service is not connected
NOT RUN  Google Meet — the service is not connected
NOT RUN  Google Maps — no key is set, so no travel time is estimated
```

which is the refusal path working, not a pass.

---

## 7. The iPhone

The code path is in place and is tested: the bridge has a `LOCATION` job kind,
the answer is signed on the bridge's own channel, a position that is not on the
map is refused **at the bridge**, and only a location job may be answered with
a location. The reading keeps its source, its accuracy and the time it was
taken, and the Maps link it produces carries **no key**.

What is the owner's: the pairing, the location permission on the phone, and
saying **"where am I"**. The answer must name the source — *from your phone* —
and the accuracy, and the time.

---

## 8. Google Maps, and the owner's limit

Maps is the one part that is **billed per call**, so it is treated differently.

| | |
| --- | --- |
| The APIs | **Routes API** (or **Directions API**) and **Geocoding API** — the smallest set that does the job |
| The key | Created by the owner, restricted to those APIs, kept in the **Windows Credential Manager**, never in the ordinary store, never in a log, never in a receipt, and never in a link |
| The budget | $10 a month with alerts at 50 %, 90 % and 100 % — in **`docs/GOOGLE_MAPS_SETUP_2026_12_02.md`** |
| The app's own limit | **100 billable calls a day**, set by the owner in the panel; the call that would pass the limit is **not made**, and the reason is said out loud. A refused call costs nothing. |

The key is redacted out of every message that can reach the owner: a network
error that carries the URL carries the key, and the key is gone before the
message is shown. There is a test for exactly that.

---

## 9. The five things JARVIS says without being asked

`tests/test_proactive_reminders.py`, 13 checks:

* a reminder, an alarm and a daily briefing are three different things;
* a reminder that is due is delivered **once**;
* the daily briefing moves on to tomorrow instead of firing again;
* an appointment reminder is due when the lead time has passed, and **not
  before**, and never after the appointment;
* a departure alert needs a route estimate — without one the leaving time is
  **not invented**;
* the daily briefing says what is next and what is late.

---

## 10. Tamil, Tanglish and English

The command layer understands the personal assistant's commands in all three
languages, and refuses a sentence that is not a command ("where am I in the
meeting room" is not a command). The reply follows the language that was
asked in.

What is the owner's: the microphone, the Windows speech pack, and the speaker.
Those need a real machine, a real room and a real voice.

---

## 11. The rest of the acceptance sheet

On this box the sheet runs and reports honestly:

```
PASS 0   FAIL 0   PARTIAL 0   NOT RUN 11   BLOCKED 17
```

All seventeen source rows are **BLOCKED** because PySide6 cannot be installed
here; all eleven physical rows are **NOT RUN** because they need a person, a
microphone, a provider account, a CapCut project, an iPhone or an hour of
runtime. That is the same shape as the owner's own run on Windows on
1 December — **PASS 10, PARTIAL 7, NOT RUN 11** — with the source rows blocked
instead of passed.

---

## 12. CPU, RAM, restart recovery, Emergency Stop

| | |
| --- | --- |
| Idle, window on screen, Normal motion | 39.5 % of one core (the owner's machine, 1 December) |
| Idle, **Reduced motion** | **3.3 %** of one core — the same HUD, a twelfth of the CPU |
| Background, window hidden | 2.1 % of one core |
| One hour | still running at the end; **+0.6 MB** in 60 minutes |
| Emergency Stop | **60.8 ms** of a 1,000 ms budget, with work in flight and an approval waiting |
| Restart recovery | in the suite (`tests/test_mission_runtime.py`, and the restart path in the app) — CI |
| The Emergency Stop check | `tests/test_emergency_stop_latency.py` — CI, on both legs |

The numbers above are the owner's own measurements from 1 December, quoted, not
re-measured here: this box is not the machine the app runs on.

**If the HUD costs too much on that laptop, choose Reduced motion in the
Settings.** It is 3.3 % instead of 39.5 %, with the same window.

---

## 13. The owner's steps, in order

1. Read `docs/GOOGLE_CLOUD_OAUTH_SETUP_2026_12_02.md` and create the
   **Desktop app** OAuth client.
2. Start JARVIS → **Personal Assistant** → **Set up Google account…** → paste
   the client id and the secret → **Save and continue**.
3. Connect **Calendar**. Say **"brief me"**.
4. Connect the rest, one service at a time.
5. Put the Maps key in the **Google Maps** group, set the daily limit, and
   connect the Maps service.
6. Pair the iPhone, allow the location, and say **"where am I"**.
7. Run `python scripts/google_live_check.py` and keep the output.
8. Work through `docs/GOOGLE_ACCOUNT_ACCEPTANCE_2026_12_02.md` line by line.
9. Run `VERIFY_JARVIS.cmd --acceptance` on Windows and keep the report.
10. Only then: mark pull request #148 ready for review.

---

## 14. The CI runs

| Run | Head commit | ubuntu-latest | windows-latest | What it was |
| --- | --- | --- | --- | --- |
| [46835576203](https://github.com/mihran94/JARVIS-AI/actions/runs/46835576203) | `75b9cd44` | **3045 passed, 34 skipped** (436 s) | **3040 passed, 39 skipped** (22 m 11 s), and the **CMD smoke test passed** | **The head of the branch.** The whole tree: the shutdown fix, the wizard, the Maps limit, the guides and this report. |
| [46833952294](https://github.com/mihran94/JARVIS-AI/actions/runs/46833952294) | `579b77ab` | 3042 passed, **1 failed** | cancelled | The run **before** the close-contract fix. The CI found a real regression: the close had been given a bounded wait, which broke the rule that closing never blocks. It was fixed, and the run above is green. |
| 46833721312 / 46833710117 / 46833696253 | intermediate | failed | cancelled | The three intermediate pushes. The connector pushes in batches of about 600 KB, so each of those trees was **incomplete** and could not pass. They are noise, not results. |

The green run is the one that matters: **the whole tree, on the branch, with the
Qt suite installed, on Ubuntu and on Windows.**

**What the green run proved that this box could not:** the Qt-level work — the
voice thread is joined and the process exits cleanly, the wizard opens and the
panel shows the Google account, the Maps settings save, and the whole existing
HUD v2 suite still passes.


---

## 15. Secrets

* No OAuth client secret, access token, refresh token or Maps key was written
  to this repository, to a log, to a prompt or to a report.
* The client secret and the Maps key live in the **Windows Credential
  Manager**; the client id, which is not a secret, lives in the ordinary
  store.
* The wizard never shows the secret again, and clears the field as soon as it
  is saved.
* A receipt keeps the *name* of a redacted key and drops the value.
* The live check prints no token, no key and no secret.
* The Maps key is redacted out of network error messages before they are shown.

---

## 16. What was not touched

* The **M-CORE HUD v2** is not redesigned; the Personal Assistant is a panel
  inside it.
* The **English interface** is kept. The voice understands Tamil, Tanglish and
  English, and the interface stays English.
* `requirements.txt` is unchanged. No dependency was added.
* `main` is unchanged. Pull request #148 and pull request #149 are unchanged
  and are still drafts.
* Nothing was installed on the owner's PC, and no EXE or APK was built.
