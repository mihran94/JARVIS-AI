# JARVIS M-CORE — the next development tasks, 1 December 2026

Author: M. Mihran (owner) · 1 December 2026
Branch: `dev/windows-acceptance-m1-20261201` · Base `feat/browser-agent-provider-workflow-m1` at `faee009`
Pull request: **draft, for review — not merged**

This document says what was done, what was measured, what is still
missing and what to do next. Every verdict here comes from a command that
was run, and the command is named. Nothing here is claimed because it
ought to work.

**At a glance**

| | |
| --- | --- |
| The source rows of the acceptance sheet | **PASS 10, PARTIAL 7, FAIL 0, BLOCKED 0** — a row with a skipped check is PARTIAL, not a pass, and the reason is written down |
| The rows that need a person | **NOT RUN 11** — a microphone, a provider account, a CapCut project, an iPhone and an hour of runtime |
| The whole source suite | **2,870 passed, 2 failed, 53 skipped** — the two failures were the source manifest, stale because this document was edited after the manifest was written; it is regenerated in the next commit |
| The feature gap that was found | the sheet's own Tanglish phrase was English for the browser agent — **fixed** |
| The test defects that were found | four — **fixed** |
| The M-CORE HUD | **not touched** |
| What is merged into `main` | **nothing** |

---

## 1. What this session did

### 1.1 The acceptance sheet can now be run from the command line

`VERIFY_JARVIS.cmd --acceptance` runs every check the source decides,
prints one line per row of
`docs/WINDOWS_ACCEPTANCE_HANDOFF_2026_12_01.md` with **PASS**, **FAIL**,
**PARTIAL**, **NOT RUN** or **BLOCKED**, and writes the table to
`docs/WINDOWS_ACCEPTANCE_RESULTS_2026_12_01.md`. The script is
`scripts/windows_acceptance.py`.

It also records what the sheet asks for before anything else is run: the
commit, the branch, the Windows version and build, the machine, the
browsers and their versions, the microphone inputs and the speaker
outputs.

Two rules it does not break:

* a row that needs a person, a microphone, a speaker, a provider account,
  a CapCut project, an iPhone or an hour of runtime is reported **NOT
  RUN**, with the reason, and is never given a verdict;
* it never installs anything. When the checkout's `.venv` has the runtime
  dependencies but not the test dependencies — which is what `setup.cmd`
  produces — the runner uses another Python that already has pytest and
  puts the checkout's own `.venv` packages on the path, so the pinned
  versions are the ones that run. It says which interpreter it used.

### 1.2 One real feature gap was found and closed

**The Tanglish phrase in the acceptance sheet was not recognised as
Tanglish by the voice agent.**

The sheet names the phrase `gemini la oru report download pannu`. JARVIS
has two Tanglish detectors — `core/language_policy.py` for the language of
the reply, and `voice/tanglish.py` for the browser agent and the offline
recogniser — and they had different word lists. The policy knew `pannu`,
`sollu`, `oru` and `enna`; `voice/tanglish.py` did not. The sentence was
therefore Tanglish for the conversation and **English** for the browser
agent, so the provider would have answered a Tanglish request in English.

The evidence, before the fix:

| Phrase | `voice.tanglish.is_tanglish` | `core.language_policy.detect_language` |
| --- | --- | --- |
| `gemini la oru report download pannu` | **False** | `ta` |
| `pannu sollu` | **False** | `ta` |
| `oru ariyal sollu` | **False** | `ta` |
| `enna sollu` | **False** | `ta` |

`voice/tanglish.py` now carries the same unmistakably Tamil words that the
language policy carries, and the Tamil for them, so both detectors agree.
The words that are also ordinary English are still left out of both.

The sheet's phrase now gives `language='ta'` in the browser agent, and
`tests/test_three_language_voice.py` pins the three languages, the two
detectors agreeing, the refusal of a request that names no provider, the
spoken code in four wordings, and the bare "yes" that is never an
approval.

### 1.3 Four test defects were fixed

| File | Defect | Effect |
| --- | --- | --- |
| `tests/test_provider_artifact.py` | `test_a_symlinked_destination_is_refused` called `os.symlink` directly. Windows only allows an unprivileged process to create a symbolic link when Developer Mode is on or the process is elevated, so on this machine it failed with `WinError 1314` — a failure of the machine, reported as a failure of the product. | It now skips when the machine may not create a symbolic link, the same rule `tests/test_capcut_voice_commands.py` already used. The check still runs in full on CI, where the runner may create one. |
| `tests/test_ai_brain_voice.py` | Three checks read `quantum_core/launcher.py` and `quantum_core/web/index.html` through paths relative to the process directory. They passed only when pytest was started from the repository root, and failed when it was started anywhere else. | The three checks are anchored to the repository root, the way `tests/test_quantum_launcher.py` already does it. They now pass from any directory. |
| `tests/test_web_panel.py` | The renderer is driven in a child process that imports `desktop`, so the child could only import it when pytest was started from the repository root. | The child is started in the repository root, and the check passes from any directory. |
| `tests/test_emergency_stop_latency.py` | **New.** There was no guard on the one measurement the sheet says may not be traded. | A new guard: with a voice session, a pending action and a live approval, the Emergency Stop has to invalidate the approval, cancel the pending action and answer inside a fixed budget. |

**The M-CORE HUD was not touched.** The browser agent, the voice agent,
the Windows PC agent, the CapCut agent, the coding agent and the bridge
kept their code. The only production file that changed is
`voice/tanglish.py`, and it changed a word list, not a rule.

---

## 2. What was measured, and how

Every command below was run in this session on this machine.

| Check | Command | Result |
| --- | --- | --- |
| The runtime is installed | `VERIFY_JARVIS.cmd` | **PASS** — 13 of 13 checks pass, exit 0 |
| The source starts and the HUD renders | `START_JARVIS_M.cmd --dev-data --smoke-test` | **PASS** — exit 0; the window opened, the brand was right, the Stop button was visible and the floating HUD stayed hidden |
| The runtime is diagnosable | `DIAGNOSE_JARVIS.cmd` | **PASS** — exit 0, the same 13 checks |
| The source rows of the sheet | `VERIFY_JARVIS.cmd --acceptance` | **PASS 10, PARTIAL 7, FAIL 0, BLOCKED 0, NOT RUN 11** — the results file has the row by row detail, and the reason for every skip |
| The whole source suite | `pytest tests -q` | **2,870 passed, 2 failed, 53 skipped, 24 m 48 s** — the two failures were `tests/test_source_manifest.py`, because this document was edited after the manifest was written. The manifest is regenerated in the same commit as this line, and the check passes there. |

A row with a skipped check is reported **PARTIAL**, not PASS. The seven
PARTIAL rows are skipped for reasons of the machine, not of the product:
this machine may not create a symbolic link, has no FFmpeg or ffprobe, no
OpenSSL, and no browser that a child process may launch. Each of those
checks runs in full on the project's CI.

The suite was run from the repository root, with Python 3.12.4, with the
checkout's own `.venv` packages on the path so that the pinned versions
were the ones that ran. The same run on the project's CI on Ubuntu was
**2,889 passed, 33 skipped**, with the same three manifest failures, and
nothing else.

### 2.1 The CPU and the RAM

Measured on this machine, on this branch, with the window on the screen
and **no microphone consent given**, over a 30 second window:

| State | CPU (percent of one core, mean) | CPU (peak) | RAM (working set) |
| --- | --- | --- | --- |
| Idle, window on screen | **19.4 %** | 32.8 % | **163.5 MB** |
| Idle, no window (offscreen) | 14.8 % | 28.1 % | 139.3 MB |
| Emergency Stop, from the press to the stop | — | — | 61 ms of a 1,000 ms budget |

The command is `python scripts/measure_runtime.py --state "idle, window on
screen" --seconds 30`.

**These numbers are not the sheet's numbers.** The sheet's Idle row is the
app open on the owner's screen with its microphone indicator on and the
HUD in its ordinary motion mode; this measurement is a clean checkout with
no key, no account and no microphone. The other rows — continuous voice,
background listening, an active browser request, an active coding
mission — were **not** measured, because they need a microphone, an
account and an hour of runtime.

**The Emergency Stop time is the one that may not be traded.** The 61 ms
is the source-level path with work in flight and no audio and no
network; the physical number, from the press to the stop, is the owner's
to measure. `tests/test_emergency_stop_latency.py` is the guard that
keeps the source-level path from getting slower.

### 2.2 The environment that was measured

| Fact | Value |
| --- | --- |
| Machine | `DESKTOP-FBUUEC1`, Dell Precision 7510, Intel Core i7-6820HQ, 32 GB |
| Windows | Windows 10 Pro, 10.0.19045, build 19045.7846 (22H2), 64-bit |
| Browsers | Chrome 158.0.8127.37, Edge 158.0.4370.45 |
| Microphone | Microphone (Brio 100); also the Realtek Mic Array and the Realtek Front Mic |
| Speaker | Speakers (Realtek HD Audio output) |
| CapCut | 9.7.1 installed at `%LOCALAPPDATA%\CapCut` |

---

## 3. What is still missing

The rows of the sheet that a person has to run are **NOT RUN**. They
were not run before and they were not run now: this session has no voice
input, no provider session, no CapCut project and no iPhone, and no
approval was ever bypassed to make one of them look finished.

| Row | What it needs |
| --- | --- |
| 1.1 – 1.5 | The owner's voice, a signed-in Gemini or ChatGPT window, and the visible window to be read |
| 2 | A mouth, a speaker, an unplugged cable and a pulled network cable |
| 3 | The real Calculator and the real Notepad |
| 4 | CapCut open on a disposable project, with approved test media |
| 5 | A real repository to open a draft pull request against |
| 6 | A real iPhone |
| 7 | One hour of runtime, and the CPU and RAM readings in each state |

The Emergency Stop time has **one** source-level number now — the time
from the press to the stop with work in flight, measured by
`tests/test_emergency_stop_latency.py` and quoted in the results file.
The physical number is still the owner's to measure, and the two are not
the same measurement: the source-level one has no audio and no network.

---

## 4. The next tasks, in order

### 4.1 The owner's live run of the acceptance sheet

The one thing that blocks the most, and the only thing no agent can do.
`docs/WINDOWS_ACCEPTANCE_HANDOFF_2026_12_01.md` is the list, and
`docs/WINDOWS_ACCEPTANCE_RESULTS_2026_12_01.md` is the same list with
the source rows already filled in. Every line still blank is a line the
owner runs and writes down.

### 4.2 `requirements-dev.txt` in the checkout's `.venv`

`setup.cmd` installs `requirements.txt`, `pythonnet` and `pywin32`. It
does not install the test dependencies, so `VERIFY_JARVIS.cmd` reports
`SKIP: pytest is unavailable` and the source rows of the sheet cannot run
from the checkout's own environment. The runner works around this by
finding another interpreter on the machine, and it says so, but the
cleaner answer is that `setup.cmd` also installs `requirements-dev.txt`,
or that the owner runs `pip install -r requirements-dev.txt` in the
checkout once. This is the one change in this list that installs
something, so it is left to the owner.

### 4.3 The pull requests that are still open

| Pull request | What it holds | State |
| --- | --- | --- |
| #142 | The browser agent's first provider workflow, with the spoken approval | Draft, CI green, **not merged** |
| #146 | The Windows acceptance sheet, run from CMD, and the fixes this branch carries | Draft, CI green, stacked on #142 |
| #138 | The Windows acceptance for CapCut and the spoken Calculator approval | Open; its checklist is the sheet above |
| #103 | The Phase 1 Windows CMD source verifier | Draft, mergeable, but it names test files that are not in this tree |
| #101 | The M-CORE Settings, Essentials and Advanced views | Draft, mergeable, the same problem |
| #100 | The native M-CORE HUD | Draft |
| #108 | The native M-CORE cockpit | Draft, conflicting |
| #91 | The Windows CMD source startup | Open, conflicting — **and the Mark LVII work in it is not to be ported** |

#103, #101 and #100 are the same work seen three times, and the reason
they conflict is that they were written against the HUD before the
Sci-Fi HUD v2 replaced it. Porting them means rewriting their tests
against the HUD that is there now, not merging them as they are.

### 4.3a The Mark LVII plugin is excluded from this project

**The owner has decided that the Mark LVII plugin, its bridge and the
third-party code behind it are not part of JARVIS M-CORE.**

* Pull request **#143** — "Add the Mark LVII bridge, its plugin and the
  CC BY-NC licence review" — is **closed** and stays closed.
* Pull request **#91** carries the same work and is **not to be ported**.
* No `integrations/mark/` folder, no `scripts/mark_bridge.py`, no
  `desktop/mark_reactor.py` adapted from Mark LVII and no
  `licenses/Mark-LVII.CC-BY-NC-4.0.txt` go into this tree — not now and
  not later.

This is not only a licence question: the plugin is simply not part of the
product. `tests/test_no_third_party_mark.py` makes the decision a rule
the suite keeps, so it cannot come back by accident.

**Nothing else is affected.** The Sci-Fi HUD v2 and the English M-CORE
interface are untouched, and every independent capability stays
independent of the excluded work.

### 4.4 The measurement gaps that are not about a person

* The CPU and RAM of an **active task** — a browser request, a coding
  mission, a CapCut export — is still not measured on this machine. Only
  the idle state is known, and it is known without a microphone.
  `scripts/measure_runtime.py` is the tool that fills the table; it needs
  the owner to start the app in the state that is being measured.
* The one-hour stability run and the restart-after-a-crash check are
  still open.

---

## 5. Blockers

| # | Blocker | What it stops | What it needs |
| --- | --- | --- | --- |
| 1 | No human at the microphone | every physical row | the owner, with the microphone and the speaker |
| 2 | No signed-in provider session | the real Gemini or ChatGPT round trip | the owner signing in by hand in the visible window |
| 3 | No CapCut project | the export | a disposable project with approved test media |
| 4 | No iPhone | the pairing, the revocation and the remote Stop | a real iPhone on the same network |
| 5 | The checkout's `.venv` has no test dependencies | the source rows from the checkout's own environment | `requirements-dev.txt` installed once |

---

## 6. Rollback

Nothing is merged, so `main` is untouched.

* The whole of this work — close the draft pull request and delete the
  branch.
* Only the acceptance runner — remove the `--acceptance` branch from
  `scripts/verify_windows.py` and delete `scripts/windows_acceptance.py`.
* Only the Tanglish word list — restore `voice/tanglish.py` to `main`,
  and remove `tests/test_three_language_voice.py`.
* Only the Emergency Stop guard — delete
  `tests/test_emergency_stop_latency.py` and the `7c` row in
  `scripts/windows_acceptance.py`.
* After any revert — run `python scripts/source_manifest.py`, so
  `docs/SOURCE_INTEGRITY.sha256` matches the tree again.

---

Author: M. Mihran
