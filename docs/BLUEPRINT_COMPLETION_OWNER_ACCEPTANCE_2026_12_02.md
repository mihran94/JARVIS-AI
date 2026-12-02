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
5. In **Personal Assistant**, choose timezone, wake/morning/evening/deadline clocks,
   appointment lead, calendar/list IDs, sync interval, late grace and optional
   email filter. Enable scheduled notifications deliberately. Maps is never polled.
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
10. Request `what time should I leave` (or explicit traffic estimate), review
    the one paid route request and approve. Observe a departure alert from that
    matching 30-minute cache. No new paid call should occur merely on sync/ticks.
11. Execute issue #138's disposable Calculator/Notepad/CapCut checks, real Gemini/
    ChatGPT browser requests and verified downloads, then a real isolated coding
    worktree mission with approved tests and a draft PR. Existing modules are not
    rebuilt. Record raw final speech, exact reviews, receipts, output hashes and
    paths, interruptions and actual results.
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

Return actual PASS/FAIL/BLOCKED/NOT RUN for every row, tested commit, timestamps
and safe evidence. No main merge, package build, physical robotics or software
installation is authorized by running this checklist.
