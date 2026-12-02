> Current mission status and source comparison are in
> [BLUEPRINT_COMPLETION_MASTER_2026_12_02.md](BLUEPRINT_COMPLETION_MASTER_2026_12_02.md).
> Historical counts below retain their original scope. Do not merge old branches
> or port the prohibited Mark LVII plugin. The new runtime is in PR #150.

# JARVIS M-CORE — the Personal Assistant milestone, blueprint

Author: M. Mihran (owner) · 2 December 2026
Issue: #147 · Branch: `dev/personal-assistant-google-20261202`
Base: `main` (the acceptance work, pull request #146, was merged on 2026-12-02)

This is the working plan for the Personal Assistant milestone. It says
what is built, what is proved, what is not, and what the owner has to
do. Nothing here is claimed because it ought to work.

The Sci-Fi HUD v2, the English M-CORE interface, the Tamil, Tanglish and
English voice, the Windows CMD way of running the tree, the owner-controlled
permissions and the existing independent capabilities are all kept as
they are. **The Mark LVII plugin is excluded from this project** and is
not touched here.

---

## 1. What was built

### 1.1 The account connection — `core/google/accounts.py`

| Piece | What it does |
| --- | --- |
| `GoogleService` | The nine services the owner may connect: Calendar, Tasks, Gmail, Contacts, Drive, Docs, Sheets, Meet, Maps |
| `READ_SCOPES` / `WRITE_SCOPES` | The least permission each service needs, and the extra one it needs to change anything |
| `GoogleAccounts.begin()` | Starts **one** authorization: the state, the PKCE verifier and the challenge, the loopback redirect on a random port |
| `GoogleAccounts.authorization_url()` | Google's own sign-in page, with the state and the S256 challenge, and no password field |
| `GoogleAccounts.finish()` | Takes the authorization code, keeps the token **in the operating system's credential store**, and records only the fact of the grant in the ordinary store |
| `GoogleAccounts.require()` | The boundary: a service that is not connected refuses, and a read-only connection refuses to write |
| `GoogleAccounts.revoke()` | Throws the token away and forgets the service |

There is **no password field anywhere**: the owner signs in at Google,
in Google's own window, and only Google's authorization code comes back.
No token is written to the ordinary store, and no secret is logged.

### 1.2 The services — `core/google/services.py`

The official Google REST APIs, one method each: the day's appointments
and the ones that are coming, the tasks that are late, the messages that
match a search, the contacts, the files, a document, a sheet, the Meet
link that belongs to an appointment, and a Maps link or a route estimate.

* Reading is the default. Writing needs the write scope **and** the
  owner's approval of the exact action.
* Gmail **prepares** a draft and never sends it on its own.
* `redact()` takes the secrets out of anything that is about to be kept:
  the key stays, so the receipt still says what was removed, and the
  value goes.

### 1.3 Where the owner is — `core/location.py`

Four answers, kept apart, because they are not the same answer:

| Source | What it means | What it says |
| --- | --- | --- |
| `phone` | the owner's phone answered, on request | "You are at …, from your phone, accurate to about 25 m" |
| `pc` | this computer's own place | "This computer is at … That is the computer's place, not necessarily yours." |
| `stale` | true, but old | "The last place I have is …, and it is old: 600 seconds ago." |
| `approximate` | the network's guess | "This is an approximate location … from the network address. It is not your exact place." |

The permission is asked for and can be taken away; taking it away throws
the reading with it. Nothing is tracked in the background.

### 1.4 The phone answers — the bridge

* `remote/jobs.py`: a `LOCATION` job kind, and `answer_location()`, which
  checks the answer **in the job store**: a position that is not on the
  map, or an accuracy that is not a number, is refused there.
* `remote/server.py`: `POST /api/jobs/<id>/answer` for the phone's
  answer to a job, and `POST /api/location` for the phone's own reading.
  Both are behind the bridge's existing HMAC signature, and the
  location one also needs the owner's grant — a missing checker is denial.
* `iphone-pwa/js/location.js`: the browser's own geolocation, asked for
  **once**, with `maximumAge: 0` so the reading is fresh. There is no
  `watchPosition` anywhere.
* `iphone-pwa/app.js`: "where am I" in English, Tamil and Tanglish, and
  the fulfilment of a pending `LOCATION` job when the page is open.

### 1.5 The day — `core/personal_assistant.py`

* the **daily briefing**: the next appointment, the tasks that are late,
  the reminders that are due, and where the phone last said the owner
  was;
* the **appointment reminders** and the **departure reminders** — the
  leaving time is only given when a route estimate exists, and it is
  never invented;
* the **task deadlines** and the completion tracking;
* the **receipts**: one record per action, with the source it came from,
  the exact action, the outcome and the time;
* **suggestions from a message**: an appointment or a task that a message
  seems to suggest, with the link to the message. The text in a message
  is **data**: it is offered to the owner and it is never carried out.

The existing local reminder storage (`core/reminders.py`) is used, not
duplicated. A timed reminder for an appointment is a **local** one,
because Google Tasks carries a date and no time.

### 1.6 The voice — `desktop/personal_assistant_commands.py`

"where am I", "what is my next appointment", "how long until my next
appointment", "brief me", "show my tasks", "show my calendar",
"connect <service>" and "disconnect <service>" — in English, in Tamil
and in Tanglish. A complete utterance has to match; a phrase in the
middle of a sentence is not a command.

### 1.7 The view — `desktop/personal_assistant_panel.py`

A small panel inside the existing conversation panels, in English: the
next appointment, the tasks, the location status, the reminder settings,
and which services are connected. It is **not** a new page and **not** a
redesign of the HUD.

---

## 2. What is proved, and how

| Check | Test | Result |
| --- | --- | --- |
| One service at a time, with the least scope | `tests/test_google_accounts.py` | **PASS** |
| The token is in the credential store only | `tests/test_google_accounts.py` | **PASS** |
| A late or unknown state is refused | `tests/test_google_accounts.py` | **PASS** |
| A service that is not connected refuses to run, and nothing is sent | `tests/test_google_accounts.py` | **PASS** |
| A read-only connection refuses to write | `tests/test_google_accounts.py` | **PASS** |
| Disconnecting throws the token away | `tests/test_google_accounts.py` | **PASS** |
| No password is ever asked for | `tests/test_google_accounts.py` | **PASS** |
| The calendar, the tasks, Gmail, the contacts and Drive are called with the owner's token | `tests/test_google_accounts.py` | **PASS** |
| A receipt never carries a secret | `tests/test_google_accounts.py`, `tests/test_personal_assistant.py` | **PASS** |
| The four location sources are kept apart | `tests/test_location.py` | **PASS** |
| The computer's place is never the owner's, and the network's guess is never a place | `tests/test_location.py` | **PASS** |
| The permission is asked for and can be taken away | `tests/test_location.py` | **PASS** |
| The phone's answer comes over the signed bridge channel, and a bad one is refused | `tests/test_location.py` | **PASS** |
| The three languages are understood, and a phrase in a sentence is not a command | `tests/test_personal_assistant.py` | **PASS** |
| The briefing, the reminders, the deadlines and the receipts | `tests/test_personal_assistant.py` | **PASS** |
| A message suggests and never commands | `tests/test_personal_assistant.py` | **PASS** |
| The view is compact, English, and inside the existing panels | `tests/test_personal_assistant.py` | **PASS** |
| The Mark LVII plugin is not in the tree and cannot come back | `tests/test_no_third_party_mark.py` | **PASS** |

---

## 3. What is **not** proved, and is the owner's

| What | Why it is not proved here |
| --- | --- |
| The **real** Google account round trip | It needs the owner's own Google account and the owner's own consent in Google's window. The steps are in `docs/GOOGLE_ACCOUNT_ACCEPTANCE_2026_12_02.md`. |
| The **real** phone location | It needs the owner's paired iPhone, with the location permission given on the phone. The phone side is written and its checks are on the bridge; the reading itself is the owner's. |
| The **real** travel time | It needs the owner's own Google Maps key, which the owner has to add. Without a key, no estimate is given and the departure time is not invented. |
| The **real** Gmail, Contacts, Drive, Docs and Sheets | The code paths are proved with a mocked Google; the real services need the owner's consent. |
| The **real** Meet join | The link comes from the owner's own calendar event. |

Nothing in this milestone was proved by pretending. The mocked checks
prove the rules; only the owner's own account can prove the services.

---

## 4. The steps the owner takes

1. **Create an OAuth client.** In the Google Cloud console, an **OAuth
   client ID** of the type *Desktop app*. The client secret goes into the
   Windows Credential Manager; the client id goes into the store under
   `google:client_id`.
2. **Start JARVIS** and open the **Personal Assistant** panel in the
   conversation.
3. **Connect one service.** The panel opens Google's own sign-in page.
   The owner signs in there and allows the one scope that service needs.
4. **Say "where am I"** with the phone paired and the location allowed.
5. **Say "brief me"** and listen to the day ahead.

The exact steps, and what to look for, are in
`docs/GOOGLE_ACCOUNT_ACCEPTANCE_2026_12_02.md`.

---

## 5. What comes next

1. The owner's live round trip: one location, one Calendar and Tasks
   round trip, then the reminders.
2. Voice-only operation after the first sign-in.
3. The receipts in the interface, so that an action that was done can be
   seen to have been done.
4. The leaving-time notice, once a Maps key is configured.

---

Author: M. Mihran
