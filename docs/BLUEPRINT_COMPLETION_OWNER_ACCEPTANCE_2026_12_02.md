# Owner-only Windows acceptance — no installation or merge

Use the existing project and approved Windows checkout. No credentials in chat,
logs or screenshots. Do not overwrite personal files; use fresh disposable names.
The development executor has no connected Windows desktop, microphone, speaker,
Google OAuth client or paired iPhone. No physical acceptance was run remotely.

1. Check the consolidated PR #150's current head and green Windows/Ubuntu/
   Protocol source checks. Use that exact approved source branch through CMD.
2. Run read-only preflight, using a fresh evidence filename:

```cmd
python scripts\personal_acceptance_preflight.py --json personal-preflight-new.json
```

3. If this **Windows** preflight reports a missing dependency, stop that feature.
   These are proposed actions only; approve before running any installation:

| Missing requirement | Feature blocked | Owner-approved action only |
| --- | --- | --- |
| requirements-dev.txt packages | Source/Qt tests | After explicit approval, use the existing environment with `python -m pip install -r requirements-dev.txt` |
| FFmpeg + ffprobe | Preview / media readback | Owner chooses trusted FFmpeg distribution, adds both binaries to PATH, verifies `ffmpeg -version` and `ffprobe -version` |
| Tesseract | Scanned PDF OCR | Owner approves Tesseract and desired language data, then verifies `tesseract --version` |
| tzdata, only for named IANA zones | Named-zone scheduling | System/UTC work without it. After approval only, `python -m pip install tzdata`; do not silently substitute an offset |

No installer command above was run by this mission. Do not repeat installations
for already-present requirements. The Linux dependency report is not a Windows
inventory. Existing Google guides describe OAuth/key setup; credentials stay in
Windows Credential Manager.

4. Start source with the existing CMD launcher. Connect **Calendar read-only
   first**, then Tasks, Gmail, Contacts, Drive, Docs, Sheets and Meet separately.
   Upgrade only the service whose reviewed write is needed; do not grant blanket
   permissions. Consent and account selection must happen in Google's window.
   Every service is a separate row below: record the one that was tested, the
   account that was used and the exact permission that was granted.
5. In **Personal Assistant**, choose timezone, wake/morning/evening/deadline clocks,
   appointment lead, calendar/list IDs, sync interval, late grace and optional
   email filter. Enable scheduled notifications deliberately. Maps is never polled.
   Choose the **notification and answer language** (English, தமிழ், Tanglish)
   and save. Read the **time zone note** under the settings: it says whether
   this machine can resolve named zones and whether the `tzdata` package is
   present. If it says a named zone is missing, use `system` or `UTC` until
   the owner approves `python -m pip install tzdata`. Nothing is installed
   automatically.
6. Say `remind me tomorrow at 9 AM to call the clinic` (or use a nearer future
   time for acceptance). Do not ask again at the due time. Record actual UI,
   spoken sound and timestamps. The log distinguishes UI rendered, desktop
   requested, speech requested, missed and uncertain; it never proves heard.
7. Test a real Calendar/Tasks briefing, appointment and deadline; disconnect
   network, close/restart around a due time, change timezone, snooze/dismiss/
   reschedule/cancel. Confirm one notification per occurrence and truthful missed
   history. A crash after claim requires explicit notification retry.
8. Example bounded write commands (each opens an exact review, does not execute):

| Command | What must be reviewed |
| --- | --- |
| `add task Call clinic for tomorrow` | Title, date, selected list |
| `mark task TASK_ID complete` | Exact task ID and version |
| `move my appointment to Friday` | Specific next event, exact date/time, duration and conflicts |
| `create appointment Clinic on tomorrow at 9 AM for 30 minutes at Clinic Address` | Title, start/end/timezone, destination/conflicts |
| `prepare email to owner@example.com subject Clinic body Thank you` | Exact recipient, subject and body; draft only |
| `prepare reply to email MESSAGE_ID with Thank you` | Original sender is untrusted data; inspect exact recipient/thread/body |
| `create document Clinic note with Bring referral` | New title/body and readback |
| `review google update_document {"id":"DOC_ID","old":"exact old","new":"exact new"}` | Exact text and revision; no blind overwrite |
| `review google update_sheet {"id":"SHEET_ID","range":"A1","values":[["approved value"]]}` | Exact range and old/new content; coordinate collaborative editing first |

Speak the **current** six-digit approval code, using the existing approval
system. A wrong/expired/previous code, muted/revoked microphone, changed session,
Stop or decline must not dispatch. Unknown cloud outcomes require manual Google
reconciliation, never automatic replay. There is no email send operation.

9. Pair the actual iPhone through the existing HTTPS PWA. Allow desktop location
   sharing and iOS geolocation. Keep the PWA foreground; request `where am I`.
   Record the real phone source, time, accuracy and key-free Maps link. No locked-
   screen tracking or synthetic coordinates count as acceptance.

9a. **A voice approval that is spoken.** Start a reviewed Google write, read
    the exact review on screen, and say the current six-digit code out loud
    with the microphone enabled. The action must run only after the spoken
    code is accepted. A muted or revoked microphone, a wrong code, an expired
    code, a previous code, a changed session, Stop or a decline must leave
    the action unexecuted. Repeat once with the microphone muted and confirm
    nothing runs.
10. Request `what time should I leave` (or explicit traffic estimate), review
    the one paid route request and approve. Observe a departure alert from that
    matching 30-minute cache. No new paid call should occur merely on sync/ticks.
11. Execute issue #138's disposable Calculator/Notepad/CapCut checks, real Gemini/
    ChatGPT browser requests and verified downloads, then a real isolated coding
    worktree mission with approved tests and a draft PR. Existing modules are not
    rebuilt. Record raw final speech, exact reviews, receipts, output hashes and
    paths, interruptions and actual results.

11a. **The new panels.** In Personal Assistant, set the notification language
    to தமிழ், save, and confirm the wake alarm and the briefing text are in
    Tamil. Set it to Tanglish and repeat. Open **Reconcile an action with an
    unknown outcome** and confirm it says that nothing is waiting when the
    history is clean.

11b. **An ambiguous action, settled by hand.** Review a Sheets write, stop
    JARVIS while it is running so the outcome is unknown, then reopen the
    panel. The action must appear under **Reconcile an action with an unknown
    outcome**. Look at the sheet yourself. Choose **It happened** and confirm
    the action is settled and that repeating the same write is refused. Repeat
    with **It did not happen** and confirm a fresh request is now allowed and
    that nothing was replayed by itself.

11c. **The history.** In the task history list, open a completed action and
    confirm it shows a completion time, and an output path marked *verified*
    or *not verified*. An action from an older run that never recorded a time
    must say its time is unknown rather than borrow one.
12. For each requested workload, observe the real activity first, then sample
    the existing JARVIS PID (this command does not start it):

```cmd
python scripts\personal_acceptance_preflight.py --pid JARVIS_PID --activity google_sync --seconds 30 --json google-sync-new.json
python scripts\personal_acceptance_preflight.py --pid JARVIS_PID --activity one_hour --seconds 3600 --json one-hour-new.json
```

Repeat with `idle`, `continuous_voice`, `background_listening`, `browser_task`,
`coding_mission`, `capcut_export`. Labels are owner-attested; keep contemporaneous
screenshots/task receipts. CPU is percent of one core and RSS sums the process
and its children. PID/create-time checks prevent silently sampling a replacement.
A completed measurement is not a functional pass for the named activity.

## Coverage of the acceptance targets

Every target the owner named, one row each, so nothing is silently skipped.
The launcher is the existing START_JARVIS.cmd; nothing is installed and no
other launcher is needed. Record PASS / FAIL / BLOCKED / NOT RUN per row,
with the exact commit, the time and the safe evidence file.

| # | Target | How it is exercised | What must be observed |
| --- | --- | --- | --- |
| 1 | Existing agent: PC Control | Automation page, one harmless local action | The queue row, the review, the run and the receipt with the real output |
| 2 | Existing agent: Coding Assistant | Coding Assistant page, one read-only file | The file content returned; nothing written outside the worktree |
| 3 | Existing agent: Voice / Hey Jarvis | Speak one command with the microphone live | The transcript matches, the reply is spoken, the HUD shows the real state |
| 4 | Existing agent: Phone Remote | Pair the actual phone, then approve one job from it | The job row, the approval and the result |
| 5 | Existing agent: Video Editor | Open the existing folder, play one clip | Real playback; no new player was written |
| 6 | Existing agent: Business | Read one existing draft | The draft is read and shown, not sent |
| 7 | Existing agent: Memory | Save one note and read it back | The note is stored and returned |
| 8 | Existing agent: Mission Control | Run one short mission | The steps, the stop and the outcome |
| 9 | Existing agent: Cybersecurity | Run the existing read-only check | The result, with no change to the system |
| 10 | Existing agent: Quantum Visual Player | Play one local video | A real picture, not an empty surface |
| 11 | Existing agent: Command Center | Open the dashboard | The counters match the real history |
| 12 | Existing agent: Task Queue, Step Workflows, Task History | Queue one safe step and one workflow | Both rows, their real states and the history |
| 13 | Existing agent: Review changes | Review one change | The diff is the real one |
| 14 | Existing agent: AI Providers, System & Usage | Open both pages | The real provider list and the real usage |
| 15 | Google Calendar | Read only, then one reviewed create, move and cancel | The event exists with the exact title, time and duration; the move and the cancel are read back |
| 16 | Google Tasks | Read, then one reviewed create and complete | The task and its completion are read back |
| 17 | Google Gmail | Read one important thread, prepare one draft and one reply | The body is readable, the drafts exist and are not sent, the reply is in the right thread |
| 18 | Google Contacts | Search one contact | The contact is found |
| 19 | Google Drive | Search for one file and read its link | The file is found and no personal file is overwritten |
| 20 | Google Docs | Read one document, then one reviewed update with its exact old text | The text is read back exactly and the revision was required |
| 21 | Google Sheets | Read one range, then one reviewed update | The range is read back exactly, the plan said out loud that the write is not atomic, and no cell outside the approved ones was blanked |
| 22 | Google Meet | Read one space and open the browser link | The link is the meet.google.com one; opening it is not proof of attendance |
| 23 | Google Maps | One reviewed route request | The estimate is shown, the paid call did not repeat on its own, and the departure notice came from the approved cache |
| 24 | Automatic scheduled reminder | Enable the wake and the morning briefing, then wait past the clock | One notification per occurrence, the log distinguishes rendered, requested, missed and uncertain, and nothing claims it was heard |
| 25 | Real phone location | Paired foreground PWA, then ask where am I | The phone source, the capture time, the accuracy and a key-free Maps link |
| 26 | Voice approval | Spoken six-digit code on a reviewed action | The action runs only after the spoken code; a muted microphone, a wrong code, Stop and a decline each leave it unexecuted |
| 27 | Browser workflow | One real Gemini request and one real ChatGPT request | The real response, the real URL and the real time |
| 28 | CapCut export | The disposable export from issue 138 | The exported file exists, its path and hash are recorded, and the path is verified against that hash |
| 29 | Coding mission | One isolated worktree, approved tests, a draft PR | The tests actually ran, the result is honest, the PR is a draft and nothing was merged |
| 30 | Restart recovery | Close the app across a due time and around an approved action | Nothing is claimed twice, an interrupted action stays unsettled until the owner settles it, and no approval survives a restart |

Rows 1 to 14 are the existing agents; rows 15 to 23 are the Google services;
rows 24 to 30 are the live behaviours. A row that cannot be run on the day is
marked BLOCKED with the reason. It is never marked PASS without the
observation.

Return actual PASS/FAIL/BLOCKED/NOT RUN for every row, tested commit, timestamps
and safe evidence. No main merge, package build, physical robotics or software
installation is authorized by running this checklist.
