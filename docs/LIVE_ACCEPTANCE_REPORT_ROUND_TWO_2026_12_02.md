> Historical run. Current corrections and acceptance status are in
> [FINAL_GOOGLE_WINDOWS_ACCEPTANCE_2026_12_02.md](FINAL_GOOGLE_WINDOWS_ACCEPTANCE_2026_12_02.md).
> In particular, gmail.compose also permits sending at Google; JARVIS enforces
> its no-send policy in code. The bridge probe uses synthetic coordinates and
> does not prove a real iPhone fix. Cloud reminder calculations do not prove
> automatic delivery. Main now includes #149 at d8473d7; this PR remains unmerged.

# JARVIS M-CORE — the live acceptance report, round two

For: M. Mihran (owner) · 2 December 2026 (later)
Branch: `dev/live-acceptance-integration-20261202` — **isolated; `main` is untouched**
Base: `main` = `b05e405`
Pull requests integrated: **#148** (the Personal Assistant) and **#149** (the HUD v2 keyboard guards)
This report continues **`docs/LIVE_ACCEPTANCE_REPORT_2026_12_02.md`** (round one).

---

## 0. At a glance — this round

| # | What was asked for | Verdict | The evidence |
| --- | --- | --- | --- |
| 1 | Review the branch, verify source integrity | **PASS** | the manifest matches the tree; the remote tree SHA equals the local one |
| 2 | Gmail scopes for **drafts**, without ever sending | **FIXED** | `gmail.compose`, never `gmail.send`; three new tests |
| 3 | Token expiry, reconnection, revocation | **FIXED** | refresh before expiry, one retry after a 401, the grant is forgotten when it ends; six new tests |
| 4 | Maps authentication, key restrictions, quotas, billing | **FIXED** | the key is the permission and no grant is asked for; the daily limit counts every call; the key is redacted out of every message |
| 5 | The owner's account setup, one step at a time | **WRITTEN** | nine numbered steps in the OAuth guide, each with what to see and how to know it is done |
| 6 | Calendar, Tasks, Gmail, Contacts, Drive, Docs, Sheets, Meet | **RULES PROVED, LIVE PENDING** | the live check now covers all eight; the round trip needs your account |
| 7 | The iPhone, live location, accuracy, time, Maps link | **PATH PROVED END TO END** | `scripts/phone_location_probe.py` runs the real bridge, signs the answer, and prints the source, the accuracy, the time and a key-free link |
| 8 | Briefings, appointment alerts, deadlines, departure alerts, voice reminders | **PROVED** | the live check's `--briefing` prints the day ahead from the connected services; 13 tests on the rules |
| 9 | The remaining Windows, Gemini Live, ChatGPT, CapCut, Coding and iPhone tests | **PARTLY RUN HERE** | the real browser test passes here with Chromium; the rest need your machine |
| 10 | One consolidated integration PR into main | **PREPARED, NOT MERGED** | a draft PR, waiting for your word |

**Nothing was installed, no EXE or APK was built, `main` was not touched, and no
credential was written to the repository, to a log or to this conversation.**

---

## 1. Source integrity

| Check | Result |
| --- | --- |
| `python scripts/source_manifest.py --check` | **matches the tree** |
| The PWA icons, restored before the manifest is written | 3 pictures, the right size |
| The tree on GitHub against the tree here | **the same tree SHA**, file for file |
| `main` | **unchanged** at `b05e405` |
| PR #148 and PR #149 | **unchanged**, still drafts, still clean |

---

## 2. Gmail: drafts, and never a send

**What was wrong.** The write scope for Gmail was `gmail.send`. That is
the permission to **send** a message. Asking for it contradicted the
promise that JARVIS only ever prepares drafts.

**What it is now.**

| | Before | Now |
| --- | --- | --- |
| Read scope | `gmail.readonly` | `gmail.readonly` (unchanged) |
| Write scope | `gmail.send` | `gmail.compose` |
| Can it send? | the permission existed | **the permission is never asked for** |

`gmail.compose` may create and change a draft. Nothing else. The
permission to send a message is not requested anywhere in the tree, and
there is no code that sends one.

**The three new tests** (`tests/test_google_lifecycle.py`):

* the write scope is `compose`, and `gmail.send` is in no scope at all;
* the requested scopes are exactly *read* and *compose*;
* the source of the services module contains no `messages.send` and no
  `send` method — the code cannot send, because there is nothing to
  send with.

---

## 3. The token lifecycle: expiry, reconnection, revocation

**What was wrong.** The refresh token was stored and never used. An
access token lasts about an hour, so a connection made in the morning
died in the middle of the day, and the tree said *Google rejected the
connection* — with no way to recover.

**What it is now.**

| Moment | What happens |
| --- | --- |
| The token is about to expire (two minutes early) | it is **refreshed quietly**, before the call |
| Google rejects the token (401) | **one refresh**, and the call is made again |
| The refresh is refused (`invalid_grant`) | the grant is **forgotten** and the owner is told: *Google ended the grant for Google Calendar. A grant made while the app is in testing mode lasts seven days. Publish the app, or connect it again.* |
| The owner revokes the app at Google | the same message, and the token on this machine is thrown away |
| The owner disconnects in the panel | the token is revoked at Google and deleted here |

**Testing mode** is the reason the seven days matter: while the app is
in *Testing*, Google ends the grant after seven days. Section 8 of the
OAuth guide says how to publish the app, and how to revoke by hand.

**Nothing is pretended.** A service that is not connected says so; a
grant that has ended says so; the tree never keeps a token that Google
will not take.

---

## 4. Google Maps: the key is the permission

**What was wrong.** The route and place calls asked for an OAuth grant
for Maps *and* used the API key. That was two permissions where one is
enough, and it meant the owner had to connect a service that was never
needed.

**What it is now.**

| | Before | Now |
| --- | --- | --- |
| A route or a place | needed the Maps OAuth grant **and** the key | needs **the key only** |
| The panel | *Google Maps — not connected* | *Google Maps — the API key is the permission* |
| The wizard | offered Maps as a service to connect | **does not offer it**, because there is no grant to make |
| The daily limit | counted routes | counts **routes and places**, and counts a call even when Google answered with no route |
| A wrong key | *Google rejected the connection* | *Google rejected the Maps key. Check that the key is correct, that the API is enabled for the project, and that the key is allowed to use it.* |

**The four safeguards, and where each one is:**

| Safeguard | Where it lives |
| --- | --- |
| The key is **restricted** to Routes and Geocoding | the Google Cloud console — section 3 of the Maps guide |
| The **quota** is Google's own | the console, *APIs & Services → Quotas* |
| The **budget** alerts at 50 %, 90 % and 100 % of $10 a month | the console, *Billing → Budgets and alerts* |
| The app's own **daily limit** (100 billable calls, the owner's choice) | the Personal Assistant panel, and the code |

A refused call costs nothing, because it is never made. The key is
redacted out of every message that can reach the owner, because a
network error carries the URL and the URL carries the key.

---

## 5. The owner's setup, one step at a time

`docs/GOOGLE_CLOUD_OAUTH_SETUP_2026_12_02.md` now opens with **nine
numbered steps**, each with what to do, what you should see, and how you
know it is finished:

1. make the project **JARVIS**;
2. **Google Auth platform → Overview**, user type **External**;
3. add **your own address** as a test user;
4. enable the **eight APIs**;
5. **Clients → Create client → Desktop app**, and copy the id and the
   secret;
6. paste them into **Personal Assistant → Set up Google account…**;
7. pick **Google Calendar**, leave *Allow changes* unticked;
8. sign in **at Google** and allow the one permission;
9. say **"brief me"**.

Then one service at a time, repeat steps 7 and 8.

---

## 6. The eight services, and the live check

The live check now covers every service the task names:

```
python scripts/google_live_check.py
python scripts/google_live_check.py --draft --location --briefing --maps
```

| Service | What the check reads |
| --- | --- |
| Google Calendar | the appointments of today, and the next one's title and time |
| Google Tasks | the tasks, and their titles |
| Gmail | the drafts that are waiting |
| Google Contacts | the first contacts |
| Google Drive | the first files |
| Google Docs | the first Google Doc, read back, and how it opens |
| Google Sheets | the first Google Sheet, and what A1:B2 holds |
| Google Meet | the spaces on the account |
| Gmail (draft) | one draft is prepared, and **not sent** |
| The day ahead | the briefing, the appointment reminders, the departure alert, the late and the due tasks |
| Google Maps | one real geocode, and how much of the daily limit is used |

Every line is **PASS**, **FAIL** or **NOT RUN**, and the program never
prints a token, a key or a secret.

---

## 7. The iPhone: the whole path, run for real

`scripts/phone_location_probe.py` stands in for the phone **once**, so
that the path can be watched on a machine that has no phone. Run here:

```
PASS      the bridge created the location job (HTTP 200)
PASS      the bridge accepted the answer (HTTP 200)
PASS      the answer carries the position 9.925, 78.1198
PASS      the source is named: your phone
PASS      the accuracy is kept: about 25 m
PASS      the time is kept: 2026-12-02T10:36:46.924309+00:00
PASS      the Maps link carries no key: https://www.google.com/maps/search/?api=1&query=9.925%2C78.1198
PASS      a position that is not on the map is refused
```

That is the real bridge, the real signed channel, a real `LOCATION`
job, a real answer, and the real refusal of a position that is not on
the map. **The only thing it cannot show is a real iPhone sending its
own position** — that one line is yours.

---

## 8. Briefings, alerts, deadlines and reminders

```
python scripts/google_live_check.py --briefing
```

prints, from the connected services and the local reminders: the daily
briefing (what is next, what is late, what is due today), the
appointment reminders that are due, the departure alert, the late tasks
and the tasks due today.

The rules behind them are proved in `tests/test_proactive_reminders.py`
(13 checks): a reminder is delivered **once**; the daily briefing moves
on to the next day; an appointment reminder is due when the lead time
has passed and **not before**; a departure alert needs a route estimate
and never invents a leaving time.

---

## 9. The rest of the acceptance sheet

**Run here, and green:**

| Test | Result |
| --- | --- |
| `tests/test_browser_control.py` with a **real Chromium** (`JARVIS_BROWSER_ACCEPTANCE=1`) | **4 passed** — a real page, a real file upload bound to its bytes, a Tamil word typed into a real field, and a refusal when the file changed under it |
| The whole source suite | see section 11 |
| The acceptance sheet | `PASS 0 FAIL 0 PARTIAL 0 NOT RUN 11 BLOCKED 17` on this box — every source row is blocked by the missing PySide6, every physical row needs a person |

**Still yours, with the reason:**

| Row | Why it cannot be run here |
| --- | --- |
| Windows CMD launcher, the tray, the installer | no Windows; the CI's Windows leg is the proof |
| Gemini Live and ChatGPT | a signed-in provider window and a key |
| CapCut | the CapCut application, and FFmpeg is not installed |
| The Coding Agent | the Codex CLI, and the project's own worktree |
| The iPhone | the phone itself |
| An hour of runtime, CPU and RAM | this is not the machine the app runs on |

---

## 10. The consolidated pull request

A **draft** pull request from `dev/live-acceptance-integration-20261202`
into `main` holds every verified improvement: the shutdown fix, the
wizard, the Maps limit, the Gmail scope correction, the token lifecycle,
the guides and this report.

It is a **draft on purpose**: nothing goes into `main` without your
word. PR #148 and PR #149 stay exactly as they are.

---

## 11. The suite and the CI

| Run | Head commit | ubuntu-latest | windows-latest |
| --- | --- | --- | --- |
| [46864179766](https://github.com/mihran94/JARVIS-AI/actions/runs/46864179766) | `0a8cca35` | **3058 passed, 34 skipped** (9 m 32 s) | **3053 passed, 39 skipped** (23 m 49 s), and the **CMD smoke test passed** |
| [46839553250](https://github.com/mihran94/JARVIS-AI/actions/runs/46839553250) | `732a32f8` | 3045 passed, 34 skipped | 3040 passed, 39 skipped, CMD smoke test passed |

**Both legs are green.** The thirteen new tests are the difference between
3045 and 3058.

### The suite on this box

| | Round one | This round |
| --- | --- | --- |
| passed | 1913 | **1925** |
| failed | 40 | 40 |
| errors (collection) | 81 | 81 |
| skipped | 13 | 13 |
| time | 150 s | 162 s |

Every one of the 121 failures and errors is
`ModuleNotFoundError: No module named 'PySide6'` - not one is a defect in
the code. A file-by-file comparison of the two failure lists shows **no
new failure**.

### The acceptance sheet on this box

```
PASS 0   FAIL 0   PARTIAL 0   NOT RUN 11   BLOCKED 17
```

All seventeen source rows are BLOCKED by the missing PySide6, and all
eleven physical rows need a person, a microphone, a provider account, a
CapCut project, an iPhone or an hour of runtime. That is the same shape
as the owner's own run on Windows on 1 December - **PASS 10, PARTIAL 7,
NOT RUN 11** - with the source rows blocked instead of passed.

### The real browser

```
JARVIS_BROWSER_ACCEPTANCE=1 python -m pytest tests/test_browser_control.py
4 passed
```

A real Chromium, a real page, a real file upload bound to its bytes, a
Tamil word typed into a real field, and a refusal when the file changed
under it.

---

## 12. What is still yours

| # | What | What it needs |
| --- | --- | --- |
| 1 | The OAuth client | fifteen minutes in the Google Cloud console — section 5 above |
| 2 | The live round trip | your account, and `python scripts/google_live_check.py` |
| 3 | The Maps key and the budget | the console, section 4 of the Maps guide |
| 4 | The iPhone | the phone, paired, with the location allowed |
| 5 | The voice, the providers, CapCut, the hour of runtime | your Windows machine |

Nothing here is a guess: every line that could not be observed is marked
as such, and the command that produces the fact is named.
