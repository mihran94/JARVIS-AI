# JARVIS M-CORE — the state of the project, 2 December 2026

Author: M. Mihran (owner) · 2 December 2026
Milestone branch: `dev/personal-assistant-google-20261202` · Base `main`
Pull request: **draft #148 — not merged**

Every number in this document comes from a command that was run on this
machine, and the command is named. Nothing here is claimed because it ought
to work.

**At a glance**

| | |
| --- | --- |
| The whole source suite on the milestone branch | **2,978 passed, 49 skipped, 0 failed** — 25 m 51 s |
| The CI on the milestone branch | **ubuntu-latest ✅ and windows-latest ✅** |
| The acceptance sheet on the milestone branch | **PASS 10, PARTIAL 7, FAIL 0, NOT RUN 11, BLOCKED 0** |
| The Emergency Stop, source level | **60.8 ms of a 1,000 ms budget** |
| One hour of runtime | **the app was still running at the end**, and the working set grew by **0.6 MB in 60 minutes** |
| Pull request #146 (the Windows acceptance work) | **merged into `main`** on 2026-12-02, as `b05e405` |
| Pull request #148 (this milestone) | draft, open, mergeable, base `main` |
| Pull request #149 (the HUD keyboard guards) | draft, open, base `main` |
| The Mark LVII plugin | **excluded**, and a test keeps it out |
| The M-CORE HUD v2 | **not redesigned**; the Personal Assistant is a panel inside it |

---

## 1. The three pull requests, and where they are

| Pull request | What it holds | State |
| --- | --- | --- |
| **#146** | The Windows acceptance sheet, runnable from CMD, and the real defects it found | **MERGED** into `main` on 2026-12-02 (`b05e405`) |
| **#148** | The Personal Assistant: the owner's Google account, their place, their day | **Draft**, open, mergeable, base `main`, CI green |
| **#149** | The M-CORE HUD v2 keyboard guards — the F4 / F11 / Escape contract, written again against the HUD that is in the tree now, and the two defects it found | **Draft**, open, base `main` |

### 1.1 What the owner decided, and what was done with it

The Mark LVII plugin and its bridge are excluded from this project. Pull
request #143 is closed and stays closed, pull request #91 carries the same
work and is not ported, and `tests/test_no_third_party_mark.py` makes that a
rule the suite keeps: the files are not in the tree and no code names them.

The Sci-Fi HUD v2 and the English M-CORE interface are preserved. The
Personal Assistant went **into** the existing conversation panels, with one
entry in the existing JARVIS menu — it is not a new page and not a redesign.

---

## 2. The Personal Assistant milestone (pull request #148)

### 2.1 What was built

| Piece | File | What it does |
| --- | --- | --- |
| The account connection | `core/google/accounts.py` | One service at a time, the least scope each one needs, PKCE (S256) with a loopback redirect, the token in the Windows Credential Manager and nothing else. No password field anywhere. |
| The services | `core/google/services.py` | Calendar, Tasks, Gmail (drafts only), Contacts, Drive, Docs, Sheets, Meet, Maps — over the official REST APIs, with receipts that keep the key and drop the value. |
| Where the owner is | `core/location.py` | Four answers kept apart: the phone, this computer, an old reading, and the network's guess. |
| The day | `core/personal_assistant.py` | The briefing, the appointment and departure reminders, the deadlines, and the receipts. |
| The phone answers | `remote/jobs.py`, `remote/server.py`, `iphone-pwa/js/location.js` | A `LOCATION` job kind, a checked answer, a signed endpoint, and a position read once. |
| The voice | `desktop/personal_assistant_commands.py` | "where am I", "what is my next appointment", "brief me", "show my tasks" — in English, Tamil and Tanglish. |
| The view | `desktop/personal_assistant_panel.py` | A compact English panel inside the existing conversation panels. |

### 2.2 The tests

| File | Result |
| --- | --- |
| `tests/test_google_accounts.py` | **15 passed** |
| `tests/test_location.py` | **16 passed** |
| `tests/test_personal_assistant.py` | **49 passed** |
| `tests/test_no_third_party_mark.py` | **3 passed** |
| The whole tree | **2,978 passed, 49 skipped, 0 failed** (25 m 51 s) |

### 2.3 What is not proved, and is the owner's

The **real** Google round trip needs the owner's own account and their own
consent in Google's window. The **real** phone location needs the owner's
paired iPhone with the location allowed on the phone. The **real** travel
time needs the owner's own Maps key. The mocked checks prove the rules; only
the owner's account can prove the services.
`docs/GOOGLE_ACCOUNT_ACCEPTANCE_2026_12_02.md` has the exact steps, one
observable fact per line.

---

## 3. The Windows acceptance sheet, on the milestone code

`VERIFY_JARVIS.cmd --acceptance` on the milestone branch, on this machine:

```
PASS 10   FAIL 0   PARTIAL 7   NOT RUN 11   BLOCKED 0
```

The seven PARTIAL rows are partial because a check inside them was skipped,
and the report says why: symbolic links on Windows, FFmpeg and ffprobe not
installed, a real browser that a child process may not launch here, the
POSIX-only row, and the Windows permission-bits row that has nothing to
check on this platform. The eleven NOT RUN rows are the ones that need the
owner: a microphone, a signed-in provider window, the paired phone, a
disposable CapCut project, and an hour of real runtime.

The Emergency Stop answered in **60.8 ms of its 1,000 ms budget** with work
in flight and an approval waiting.

---

## 4. The runtime, measured on this machine

Every row is the **whole process tree** the launcher starts, measured with
interval-based CPU, by `scripts/measure_runtime.py`.

| State | CPU (one core, mean) | CPU (peak) | RAM (working set) | The command |
| --- | --- | --- | --- | --- |
| Idle, window on screen, **Normal** motion | 39.5 % | 71.9 % | 193.2 MB | `--state idle --seconds 40` |
| Idle, window on screen, **Reduced** motion | **3.3 %** | 12.5 % | 192.1 MB | the same, with `appearance:motion_mode` = `Reduced` |
| Background, window hidden | 2.1 % | 12.5 % | 192.2 MB | `--state background --seconds 40` |
| **One hour of runtime** | mean 30.5 %, median 33.2 %, range 19.8–40.0 % | — | 193.7 → **194.3** MB (**+0.6 MB in 60 minutes**) | `--state stability --minutes 60` |
| Emergency Stop, from the press to the stop | — | — | 84.4 ms of a 1,000 ms budget | the live run of 1 December |

### 4.1 Two numbers that were wrong before, and are right now

**The old "idle" figure was really the background figure.** The sheet
recorded 6.7 % for "idle, window on screen" on 1 December, and the task list
quoted 2.0 %. Today's hidden-window figure is **2.1 %** — the same number.
The old "idle" row was taken while the window was not actually being
painted, so it measured the background state and was written down as the
idle state. The table above is the corrected one.

**The visible HUD costs about 39.5 % of one core, and the setting that fixes
it already exists.** The Sci-Fi HUD v2 paints continuously while it is on
screen, and on this machine — a Dell Precision 7510 with an i7-6820HQ from
2016 — that is about 39.5 % of a core, with peaks of 71.9 %. Choosing
**Reduced motion** in the Settings brings the same HUD down to **3.3 %**,
about a twelfth of the CPU. This was **not** changed in code: Reduced motion
is a mode the product already had, and it was only measured. It is the
owner's choice.

### 4.2 The hour

The app was **still running at the end of the hour**, and the working set
moved from 193.7 MB to 194.3 MB — **0.6 MB in sixty minutes**, which is no
leak. The CPU over the hour ran between 19.8 % and 40.0 %, and it tracked
this machine's own load rather than the app's: the twenty quiet minutes at
the end of the run, when nothing else of this session was working, read
between 19.8 % and 24.7 %, while the minutes in which this session was
running its own test suites read between 32 % and 40 %.

The numbers are in `docs/RUNTIME_STABILITY_2026_12_02.json`, with the idle
and background runs in `docs/RUNTIME_IDLE_2026_12_02.json`,
`docs/RUNTIME_BACKGROUND_2026_12_02.json` and
`docs/RUNTIME_IDLE_REDUCED_MOTION_2026_12_02.json`.

### 4.3 One pre-existing problem that was found and not fixed

`tests/test_one_jarvis_dashboard.py` leaves a voice thread running when it
finishes, and the process then aborts at exit with *"QThread: Destroyed
while thread is still running"*. The checks themselves pass. This was
reproduced on the **unmodified** tree as well, so it is not caused by
anything in these pull requests, and it was left alone rather than changed
under cover of this work.

### 4.4 A fresh clone needs the PWA icons written before the manifest

The repository carries the three PWA pictures as base64 sidecars
(`iphone-pwa/icons/icon-180.png.b64` and its two sisters) and writes the
pictures again with:

```
python iphone-pwa/icons/restore-icons.py
```

A fresh checkout has only the sidecars, and `scripts/source_manifest.py`
counts the files that are really there. So the manifest written in a fresh
clone is three files short, and `tests/test_source_manifest.py` fails on CI
with *"iphone-pwa/icons/icon-180.png is in the tree but not in the manifest"*.
Running the restore script first fixes it. The branch for the HUD keyboard
guards hit exactly this and it is fixed there.

---

## 5. The remaining HUD work, done as its own pull request (#149)

The blueprint left one item for the HUD: the keyboard coverage of pull
request #108, which had been written against the cockpit view that the Sci-Fi
HUD v2 replaced. It is now written again against the HUD that is in the
tree — `tests/test_hud_v2_keyboard_controls.py`, 6 checks — and writing it
found **two real defects**:

* **F4 muted the microphone, but the window still showed it as open.** The
  footer said `MIC · MUTED` and the microphone really was muted, but the mic
  button beside it stayed unchecked. The button now follows the microphone's
  real state.
* **While the JARVIS menu was open, Escape did nothing at all.** The drawer
  had its own Escape shortcut and the window had another one; two shortcuts
  on the same key in one window shadow each other, so neither fired. The
  drawer does not close and nothing stops. The drawer now has no shortcut of
  its own, and Escape means one thing again: close the settings sheet, then
  the JARVIS menu, and only then the Emergency stop.

The checks that touch the microphone button, the drawer and the stop — 189 of
them — pass with both fixes, and the whole tree on that branch is
**2,894 passed, 54 skipped, 0 failed** (24 m 57 s).

---

## 6. What the owner does next, one thing at a time

1. **Read pull request #148 and the blueprint**
   (`docs/PERSONAL_ASSISTANT_BLUEPRINT_2026_12_02.md`).
2. **Create the OAuth client** — Google Cloud console, an OAuth client of the
   type *Desktop app*.
3. **Put the client id in the store** (`google:client_id`) and the secret in
   the Windows Credential Manager (`google:client-secret`).
4. **Connect one service** — Calendar — from the Personal Assistant panel.
5. **Say "brief me".**
6. **Pair the phone**, allow the location, and say **"where am I"**.

Then, and only then, pull request #148 is marked ready for review.

And, if the HUD costs too much on this laptop: **choose Reduced motion in
the Settings** — 3.3 % of a core instead of 39.5 %, with the same window.

---

## 7. Blockers that are the owner's

| # | Blocker | What it stops |
| --- | --- | --- |
| 1 | No Google account connected | every real Google row |
| 2 | No paired iPhone with the location allowed | the live location row |
| 3 | No Maps key | the travel-time estimate — without one, no departure time is invented |
| 4 | No signed-in provider window | the real Gemini or ChatGPT round trip |
| 5 | No CapCut project | the export |
| 6 | FFmpeg, ffprobe and `requirements-dev.txt` are not installed | the CapCut export rows and the source rows from the checkout's own environment |

---

Author: M. Mihran
