# The real Google account acceptance — the owner's steps

Author: M. Mihran (owner) · 2 December 2026
For issue #147 · Branch: `dev/personal-assistant-google-20261202`

Everything here is a **real** check against the owner's own Google
account. None of it has been run yet, and nothing below is a result.

Every line asks for one observable fact, so it can be marked **PASS**,
**FAIL**, **PARTIAL**, **NOT RUN** or **BLOCKED**. A line with no
observation is **NOT RUN**, never a pass.

**Before anything else:** record the commit SHA, the Windows version and
the machine.

- Commit SHA: `________________`
- Windows version and build: `________________`
- Machine: `________________`
- The Google account used: `________________`
- The paired phone and its model: `________________`

---

## 1. The OAuth client — once

| Line | Result | What was seen |
| --- | --- | --- |
| An OAuth client of the type **Desktop app** exists in the Google Cloud console | `____` | |
| Its **client id** is in the store under `google:client_id` | `____` | |
| Its **client secret** is in the Windows Credential Manager, and nowhere else | `____` | |
| No client secret is in the ordinary store, in a log, or in the history | `____` | |

**The redirect URI** for a desktop client is the loopback address
`http://127.0.0.1:<port>/oauth2/callback`, with `<port>` any free port
between 49152 and 65151. Google accepts a loopback redirect for a desktop
client, so no redirect URI has to be registered.

**Where the client id goes.** It is the owner's own OAuth client, so it
is stored with the other settings:

```python
from core.store import Store
from core.runtime_profile import data_directory
Store(Path(data_directory()) / 'history.sqlite3').set('google:client_id', 'YOUR-CLIENT-ID.apps.googleusercontent.com')
```

The **client secret** goes into the credential store, the way every other
key does:

```python
from security.vault import Vault
Vault().put('google:client-secret', 'YOUR-CLIENT-SECRET')
```

---

## 2. Connecting one service

| Line | Result | What was seen |
| --- | --- | --- |
| The **Personal Assistant** panel is open in the conversation | `____` | |
| Choosing *Connect* opens **Google's own sign-in page** in the browser | `____` | |
| JARVIS **never asks for a password** — the sign-in happens at Google | `____` | |
| The scope asked for is only the one that service needs | `____` | |
| After the owner allows it, the service shows as **connected** | `____` | |
| The token is in the Windows Credential Manager | `____` | |
| The ordinary store holds only the fact of the grant, never a token | `____` | |
| **Disconnecting** the service removes the token and the grant | `____` | |
| After disconnecting, the service refuses to run | `____` | |

---

## 3. The live location

| Line | Result | What was seen |
| --- | --- | --- |
| The iPhone is **paired** and the bridge is running | `____` | |
| The location permission is **allowed** in the Personal Assistant panel | `____` | |
| Saying **"where am I"** reads the phone's position | `____` | |
| The answer names the **source** — "from your phone" — and the accuracy | `____` | |
| The **Maps link** opens the place on the map | `____` | |
| The reading is **not** taken in the background; it is asked for each time | `____` | |
| On the phone, **"where am I"** sends the position to the PC | `____` | |
| The answer says it is **this computer's** place when the computer answered | `____` | |
| An **old** reading is called old | `____` | |
| The **network's guess** is called approximate and is never given as a place | `____` | |
| **Taking the permission away** stops the answers and throws the reading away | `____` | |

---

## 4. Calendar and Tasks — one real round trip

| Line | Result | What was seen |
| --- | --- | --- |
| **"what is my next appointment"** speaks the real next appointment from the owner's calendar | `____` | |
| **"show my calendar"** lists today's real appointments | `____` | |
| **"show my tasks"** lists the owner's real tasks | `____` | |
| **"brief me"** speaks the day ahead: the next appointment, the late tasks, the reminders | `____` | |
| The **Meet link** of a real appointment is read from the calendar | `____` | |
| A task that is **past its date** is called late | `____` | |
| The local reminder storage and the Google task are **not** confused with each other | `____` | |
| The time zone is right: an appointment is at the hour the owner expects | `____` | |
| A **daylight-saving** change does not move an appointment by an hour | `____` | |
| The offline case is honest: with the network down, JARVIS says it cannot reach Google | `____` | |
| An **expired or revoked** token is refused, and the owner is told to connect again | `____` | |

---

## 5. Writing — only after the owner has approved the exact action

| Line | Result | What was seen |
| --- | --- | --- |
| **Creating** an appointment needs the write scope and the owner's approval | `____` | |
| The created appointment is **really** in the owner's calendar | `____` | |
| **Cancelling** an appointment really removes it | `____` | |
| **Completing** a task really completes it | `____` | |
| Gmail **prepares a draft** and **does not send** it | `____` | |
| A document or a sheet is **read back** after it is written | `____` | |
| **Nothing** is sent, created or deleted without an approval | `____` | |

---

## 6. The receipts

| Line | Result | What was seen |
| --- | --- | --- |
| Every action leaves a receipt with the **source**, the **exact action**, the **outcome** and the **time** | `____` | |
| A receipt from a **message** carries the **link to the message** | `____` | |
| A receipt **never** carries a token, a secret or a password | `____` | |
| The text of a message is treated as **data**: it suggests, and waits | `____` | |
| An inferred appointment is **never** saved without the owner's approval | `____` | |

---

## 7. The voice, after the first sign-in

| Line | Result | What was seen |
| --- | --- | --- |
| The whole flow works with the **keyboard and the mouse untouched** | `____` | |
| "where am I" in **Tamil** is understood | `____` | |
| "where am I" in **Tanglish** is understood | `____` | |
| "where am I" in **English** is understood | `____` | |
| The **answer is spoken aloud**, in the owner's language | `____` | |
| **Interrupt** stops the playback and does not cancel the task | `____` | |
| **Emergency Stop** stops everything at once | `____` | |
| A crash and a restart **do not replay** an old approval | `____` | |

---

## 8. What must never happen

| Line | Result | What was seen |
| --- | --- | --- |
| No password is ever captured, typed or stored | `____` | |
| No location is collected without the owner's permission | `____` | |
| No location is collected in the background | `____` | |
| The computer's location is never presented as the owner's | `____` | |
| An approximate location is never presented as a place | `____` | |
| No scope is granted that the owner did not ask for | `____` | |
| No credential is ever written to the ordinary store, a log or the history | `____` | |
| The Mark LVII plugin is **not** in the tree | `____` | |

---

## 9. The commands

```
REM the source checks for this milestone
.venv\Scripts\python.exe -m pytest tests\test_google_accounts.py tests\test_location.py tests\test_personal_assistant.py tests\test_no_third_party_mark.py -v

REM the whole suite
.venv\Scripts\python.exe -m pytest tests -q

REM the runtime, the CPU and the Emergency Stop
VERIFY_JARVIS.cmd --runtime
```

---

Author: M. Mihran
