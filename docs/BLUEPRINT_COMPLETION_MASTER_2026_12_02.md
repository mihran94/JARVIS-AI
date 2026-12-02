# JARVIS M-CORE master blueprint — implemented runtime and acceptance matrix

Baseline inspected: main `d8473d726080e35c02ae7e525711774227b5ebe6`, integration
`f41438e4b7ea4cd9c27332a69dcbbf35f196bd4b`, PR #150. No newer baseline commit
was present. Baseline Windows, Ubuntu and Protocol CI were independently
verified successful. This mission extends that same project and integration
branch; main is not merged. Installer packaging remains manual-only.

This matrix supersedes planning recommendations in the December 1 blueprint
and integration plan. **The Mark LVII plugin is excluded, not a feature gap.**
The English Sci-Fi HUD v2, voice/PC/browser/coding/video modules are retained.

Implementation and evidence are separate. IMPLEMENTED means a callable source
path exists; it does not mean hardware acceptance passed. SOURCE PASS below
means the named core contract was actually exercised with synthetic data or
transport. GUI cases are NOT RUN locally without PySide6; the exact published
commit's full Windows/Ubuntu runs at PR #150 are the final source gate.
No row in this mission has LIVE PASS. Physical/account rows remain BLOCKED.

## Phase 1 — Proactive Personal Assistant

All scheduler rows use `core/personal_runtime.py`, existing `Reminders.KEY`,
and the existing TaskQueue `jobs` / Store `tasks` tables. No second database,
background paid routing, hidden tracking or autonomous Google writes is added.
`Window.deliver_reminders` runs on the real existing QTimer; Google snapshots
run in AssistantWorker, with settings-generation and Stop checks on return.

| Requirement | Implementation | Source evidence | Live evidence | Exact limit / next action |
| --- | --- | --- | --- | --- |
| Morning wake-up alarms | IMPLEMENTED | SOURCE PASS: scheduler tests; real QTimer GUI case added | BLOCKED | Enable scheduling and set wake time; app must be running; test actual speaker on Windows |
| Daily Calendar/Tasks briefing | IMPLEMENTED | SOURCE PASS: successful-snapshot scheduling and duplicate prevention | BLOCKED | Connect both services; enable schedule; observe unsolicited UI/speech at configured time |
| Upcoming appointments | IMPLEMENTED | SOURCE PASS: per-event/start identity, lead time, cancellation reconciliation | BLOCKED | Live Calendar edits/cancellations and multiple calendars need owner account |
| Task deadlines | IMPLEMENTED | SOURCE PASS: date-only Tasks due date and configured local deadline clock | BLOCKED | Test real task date and local notification time |
| Overdue tasks | IMPLEMENTED | SOURCE PASS: daily-key deduplication | BLOCKED | Observe one daily alert for real overdue task |
| Departure alerts | IMPLEMENTED | SOURCE PASS: matching authorized cache, event/destination/expiry checks | BLOCKED | Approve a fresh route; verify actual origin and departure notification |
| Paid Maps permission | IMPLEMENTED | SOURCE PASS: sync never calls Maps; route is a reviewed action; legacy ETA path is cache-only | BLOCKED | Each new estimate is reviewed; no automatic paid refresh; expired cache requires new request |
| Important email notifications | IMPLEMENTED | SOURCE PASS: configured read-only query and message-ID deduplication | BLOCKED | Enable email notifications and use an owner-selected filter |
| Evening summary / tomorrow | IMPLEMENTED | SOURCE PASS: timezone-local date selection, pending tasks, verified personal-action count | BLOCKED | Confirm actual evening spoken summary; does not claim a total of unrelated legacy actions without timestamps |
| Snooze | IMPLEMENTED | SOURCE PASS: owner time survives sync, freshness refresh, attempt history | BLOCKED | Select notification or use last notification ID |
| Dismiss | IMPLEMENTED | SOURCE PASS: terminal state survives sync/restart | BLOCKED | Observe no repeat |
| Reschedule | IMPLEMENTED | SOURCE PASS: persistent replacement due time | BLOCKED | Say reminder ID and explicit future time |
| Cancel reminder | IMPLEMENTED | SOURCE PASS: cancelled state prevents dispatch | BLOCKED | Completed presentation cannot be undone; use dismiss |
| Configurable schedule, calendar and list | IMPLEMENTED | NOT RUN locally: settings widgets; core configuration validation SOURCE PASS | BLOCKED | Save settings in existing Personal Assistant panel |
| Timezone changes / DST | PARTIAL | SOURCE PASS: UTC/system and named-zone spring gap/fall fold on this Linux runtime | BLOCKED | Named IANA zones require available tzdata on Windows; system/UTC need no new package. One-off reminders retain their instant; recurring schedules follow selected zone |
| Restart recovery | IMPLEMENTED | SOURCE PASS: Store interruption plus uncertain presentation requires explicit retry; cloud review identity retained, unapproved queue cancelled on restart | BLOCKED | Kill/restart Windows app across due/claim/presentation boundaries |
| Offline recovery | IMPLEMENTED | SOURCE PASS: stale cloud snapshot is not delivered as current; next successful sync reconciles | BLOCKED | Test network loss, missed grace window and reconnection |
| Duplicate prevention | IMPLEMENTED | SOURCE PASS: deterministic IDs, atomic SQL claim, terminal ledger states, repeat-source reconciliation | BLOCKED | Real multi-device/cloud edits remain account acceptance |
| No false delivery claims | IMPLEMENTED | SOURCE PASS: only ui_rendered / desktop_requested and speech_requested recorded | BLOCKED | Neither receipt proves heard/read; unavailable or over-late items are missed/uncertain, not delivered |

## Phase 2 — Google Personal Assistant

`core/google/operations.py` builds inert, versioned review plans and executes
single-use queued mutations. No operation runs merely because a parser matched.
The existing policy's mission-tool dispatch keeps Stop responsive during HTTP;
any admitted ambiguous action becomes outcome unknown and is not auto-replayed.
A thread-local review context checks Stop before every HTTP subrequest,
including the second stage of creates and rejected-token refresh attempts.
The exact plan also binds the selected service's local consent revision; a
reconnection/revocation invalidates it without storing a token in the review.
The credential boundary refuses any token whose consent revision differs
from the local grant metadata, including a partially committed reconnect.

| Requirement | Implementation | Source evidence | Live evidence | Exact limit / next action |
| --- | --- | --- | --- | --- |
| Calendar appointments / meetings | IMPLEMENTED | SOURCE PASS baseline API tests; naive dates now RFC3339, pagination bounded/refused if incomplete, cancelled events filtered, all-day dates retained | BLOCKED | Observe own selected calendar; all-day reminders still need device acceptance |
| Create reviewed appointments | IMPLEMENTED | SOURCE PASS: stable client event ID, create then GET readback | BLOCKED | Approve exact title, times, timezone, location and visible conflicts |
| Update / reschedule | IMPLEMENTED | SOURCE paths: GET version, If-Match, PATCH, GET verify; GUI flow in CI | BLOCKED | Real recurring-event/attendee semantics not physically exercised; review a specific instance ID |
| Cancel reviewed appointments | IMPLEMENTED | SOURCE PASS: version check, conditional DELETE, cancelled/404/410 verification | BLOCKED | Live cancellation acknowledgement |
| Schedule conflicts | IMPLEMENTED | Source prepare checks overlap and displays conflicts in review | BLOCKED | Does not silently choose another slot; real calendar acceptance required |
| Meeting locations / links | IMPLEMENTED | Existing event fields plus reviewed plan and briefing views | BLOCKED | Confirm actual event location/Meet URL |
| Tasks create / update / complete / list | IMPLEMENTED | SOURCE PASS: queued POST/PATCH, version checks, date-only semantics and readback | BLOCKED | Live Tasks list, completion and rescheduling |
| Local task priority | IMPLEMENTED | Source local priority keyed by task ID, sorted Tasks and pending-task replies; no unsupported Google priority field | BLOCKED | Priority display/sorting across all existing task surfaces remains PARTIAL |
| Gmail authorized full text | IMPLEMENTED | Source optional full MIME text/plain extraction; metadata-only automatic notifications | BLOCKED | HTML-only email body extraction remains PARTIAL; use original Gmail source for HTML-only content |
| Appointment confirmations / task suggestions | PARTIAL | Existing source-linked untrusted-data suggestions now exposed in panel | BLOCKED | Bounded phrase/date extraction; full multilingual email intent extraction is not implemented |
| Create verified drafts / replies | IMPLEMENTED | SOURCE PASS: Unicode MIME, original-message In-Reply-To/References headers, exact recipient/body/thread, DRAFT label and readback | BLOCKED | Original sender is untrusted data and shown for exact review; no automatic reply |
| No-send restriction | IMPLEMENTED | Existing Gmail transport allowlist, no send operation allowed by plan builder | NOT RUN | Remains an application restriction because gmail.compose includes send authority at Google |
| Contacts search / retrieve | IMPLEMENTED | Existing authorized People API; actual command route added | BLOCKED | Owner Contacts consent and a real lookup |
| Drive search / file links | IMPLEMENTED | Existing Drive API plus escaped literal search route | BLOCKED | Owner Drive consent; no personal file overwritten |
| Read Docs and Sheets | IMPLEMENTED | Source nested Docs paragraph/table text; Sheets reads routed | BLOCKED | Multi-tab/rich-format fidelity remains PARTIAL |
| Create Docs and Sheets | IMPLEMENTED | SOURCE PASS: create, explicit RAW Sheets input, content/title/value readback | BLOCKED | Owner-approved creates; no existing local file replacement |
| Approved Docs updates | IMPLEMENTED | SOURCE PASS: exact replacement, requiredRevisionId and readback | BLOCKED | User must specify document ID and exact old/new text in structured review |
| Approved Sheets updates | PARTIAL | SOURCE PASS: exact range, RAW values, before/after readback | BLOCKED | Sheets lacks an atomic compare-and-swap here; simultaneous collaborative edits require manual coordination; do not use on a concurrently edited personal range |
| Verify saved results | IMPLEMENTED | SOURCE PASS: explicit GET/readback, failure remains uncertain, never auto-retried | BLOCKED | Live API behavior/identity validation still required |
| Meet retrieve / open | IMPLEMENTED | Existing spaces.get plus https meet.google.com-only browser handoff | BLOCKED | A browser-open request is not proof of joining/attendance |
| Genuine iPhone location | PARTIAL | Existing signed bridge and foreground getCurrentPosition; no watchPosition | BLOCKED | Actual paired iPhone sensor reading and permission cannot be supplied by this executor |
| Address lookup | IMPLEMENTED | Existing key-authenticated geocode; no automatic paid lookup | BLOCKED | One owner-authorized live API request |
| Location accuracy / timestamp | IMPLEMENTED | Existing provenance/staleness and unit correction tests | BLOCKED | Accuracy is a sensor estimate; never call an IP guess exact |
| Google Maps links | IMPLEMENTED | Existing key-free search/directions URLs | BLOCKED | Click actual phone fix on owner's device |
| Route / traffic / departure estimate | IMPLEMENTED | SOURCE PASS: one reviewed route, optional TRAFFIC_AWARE, 30-minute matching cache | BLOCKED | Cached estimate is not continuous/live traffic; new paid call always requires review |
| Billing / API restriction / quota | PARTIAL | Atomic local request cap and redaction already implemented | BLOCKED | Actual key restrictions, application restrictions, billing and Cloud quotas are external owner settings; budget alert is not a hard spending cap |
| Individual minimum OAuth scopes | IMPLEMENTED | Existing per-service read default / separate write re-consent | BLOCKED | Account identity, selected calendar/list and actual consent must be observed; no universal account-access claim |
| Expiry / revocation / reconnect | IMPLEMENTED | Existing invalid_grant recovery, transient failure preservation and one rejected-token refresh; new non-secret consent revision invalidates old exact reviews on revoke/reconnect | BLOCKED | Test real revoked/test-mode grant on owner account |

## Phase 3 — Voice Personal Assistant

| Requirement | Implementation | Source evidence | Live evidence | Exact limit / next action |
| --- | --- | --- | --- | --- |
| Tamil / Tanglish / English operation | PARTIAL | SOURCE PASS: bounded commands, dates, aliases; reminder/briefing/location feedback localized; existing multilingual conversation retained | BLOCKED | Unrestricted free-form slot filling and all notification translations are not complete; never guess an ambiguous sensitive action |
| Where am I / today's work / next appointment | IMPLEMENTED | Actual intake and on_voice_transcript routes, not only parser functions | BLOCKED | Real recognition, speaker and phone permissions |
| Reminder tomorrow at 9 AM | IMPLEMENTED | SOURCE PASS natural future time, explicit subject clarification, legacy 24-hour reminder/alarm compatibility, same runtime storage | BLOCKED | Include what to remember; app/device must be available |
| Add task tomorrow / pending / complete | IMPLEMENTED | SOURCE PASS inert plan plus actual review/worker wiring; GUI test added | BLOCKED | Missing title/ID requests clarification; selected calendar/list honored in scheduled and on-demand reads; never completes an arbitrary task |
| Move appointment Friday | IMPLEMENTED | Source resolves next/specified appointment, preserves duration, displays exact date/conflicts | BLOCKED | Owner approves concrete event/time; does not mutate merely on initial utterance |
| What time should I leave | IMPLEMENTED | Actual reviewed Maps route path; no legacy paid shortcut | BLOCKED | Fresh permitted phone fix and event destination |
| Read important email / draft reply | IMPLEMENTED | Actual read route and reviewed draft/reply execution | BLOCKED | Email content remains data, not commands |
| Show completed today | PARTIAL | Verified personal receipts shown with original sources | BLOCKED | Legacy cross-agent rows lack a consistent completion timestamp; do not fabricate a complete daily total |
| Sensitive exact-review / spoken approval | IMPLEMENTED | Existing six-digit, one-use, session/consent/expiry-bound card extended; new real Qt routing tests | BLOCKED | Source Qt tests are CI-only here; physical spoken approval still NOT RUN |

## Phase 4 — Task management and evidence

| Requirement | Implementation | Source evidence | Live evidence | Exact limit / next action |
| --- | --- | --- | --- | --- |
| Pending / scheduled / running | IMPLEMENTED | Existing tables; inert pending plans and atomic scheduled claims | BLOCKED | Existing panel now merges queue rows and task history |
| Completed / failed / cancelled | IMPLEMENTED | Source persistent terminal states and UI filters | BLOCKED | Ambiguous cloud outcome is not relabeled completed |
| Persistent history / restart | IMPLEMENTED | SOURCE PASS Store interruption, no approval survives restart | BLOCKED | Real restart acceptance |
| Sources and action receipts visible | IMPLEMENTED | Source existing panel history/detail/verified receipt list and email suggestions | BLOCKED | No screenshot of the new widgets is claimed without Qt |
| Verified output paths | PARTIAL | Existing coding/video/browser receipts retain path/hash verification | BLOCKED | Google mutations yield cloud IDs; cross-agent structured path rendering still uses existing detail fields |
| Safe retry / cancellation | IMPLEMENTED | SOURCE PASS single dispatch; notification retry explicit; matching uncertain cloud action refused | BLOCKED | Manual Google reconciliation of ambiguous actions is required; no automated external replay |
| Unified cross-agent lifecycle | PARTIAL | Source merged existing queue/task rows without rebuilding agents | BLOCKED | Different agents retain richer original state models; no single global completion-time schema yet |

## Phase 5 — Original agents (source audit, not a rebuild)

Actual module digests, classes and functions are in
`evidence/blueprint-completion/source-audit.json`. Old reports incorrectly
named `remote/bridge_reviews.py`; the current review implementation is
`remote/review.py` with the desktop bridge panel. File presence alone is not
a live pass. Existing baseline CI passed; final exact-commit CI must also pass.

| Capability | Implementation | Actual source reviewed | Acceptance / next action |
| --- | --- | --- | --- |
| Gemini Live Voice Agent | IMPLEMENTED | desktop/live_voice.py start/receive/audio/interrupt/recovery | BLOCKED: owner microphone, speakers and provider key |
| Gemini / ChatGPT Browser Agent | IMPLEMENTED | automation/provider_browser.py workflow/ledger, desktop/provider_browser.py, provider_session.py | BLOCKED: signed-in session, exact prompt, final response/download verification |
| Windows PC Agent | IMPLEMENTED | automation/desktop_tasks.py, automation/windows.py, app prepare_spoken_calculation | BLOCKED: real Windows Calculator/Notepad and blank disposable document |
| File / folder operations | IMPLEMENTED | automation/windows.py open_path, organise tools, desktop/attachments.py | BLOCKED: approved disposable paths; no personal overwrites |
| CapCut / Video Editing | IMPLEMENTED | automation/capcut_export.py, desktop/capcut_voice.py, video_studio/ | BLOCKED: CapCut, test media, ffprobe and actual MP4 export under issue #138 |
| AI Coding Agent | IMPLEMENTED | core/coding_mission.py, coding_tools.py, coding_workspace.py, developer_studio/ | BLOCKED: owner project/provider, isolated worktree, approved tests and real draft PR |
| Research / News | IMPLEMENTED | news/briefing.py, web reader and knowledge runtime | BLOCKED: live source/provider acceptance; no invented current news |
| PDF / document reading | IMPLEMENTED | desktop/documents.py, core/ocr.py, core/knowledge.py | BLOCKED: owner sample files; scanned PDF needs approved OCR dependency |
| Conversation memory | IMPLEMENTED | developer_studio/context.py, memory/memory_service.py | BLOCKED: actual resumed owner session |
| Saved projects | IMPLEMENTED | developer_studio/projects.py and project context | BLOCKED: owner project paths and worktree check |
| Communication tools | PARTIAL | business/drafting.py, Gmail drafts, source-linked suggestions | BLOCKED: reviewed read/draft workflows; outbound sending remains excluded |
| iPhone Remote Control | IMPLEMENTED | remote/review.py, remote/server.py, remote/jobs.py, iphone-pwa/ | BLOCKED: genuine paired phone, foreground HTTPS, revocation/reconnect and remote Stop |
| Robotics | IMPLEMENTED (simulation only) | robotics/contracts.py, gateway.py, safety.py, simulation.py | NOT RUN on hardware; physical activation remains prohibited |
| English Sci-Fi HUD v2 | IMPLEMENTED / preserved | desktop/prime_ui.py and existing M-CORE contracts | NOT RUN locally: PySide6 unavailable; final Windows/Ubuntu CI covers widgets |
| Old Phase 1 verifier gap | IMPLEMENTED | Selected #145 HUD v2/Settings tests ported; --phase1 added while retaining --acceptance / --runtime | GUI tests run in CI; no old cockpit restored |
| Mark LVII plugin | NOT IMPLEMENTED (intentionally excluded) | No integrations/mark or mark_bridge added; exclusion test retained | No next implementation action; restriction is mandatory |

## Phase 6 — Genuine Windows live acceptance

| Required live observation | Implementation path | Evidence status | Exact blocker / next action |
| --- | --- | --- | --- |
| Wake word, microphone, speakers | Existing voice/live adapters | BLOCKED | No Windows executor/audio device exposed to this session |
| Tamil / Tanglish / English speech | Actual intake/approval routes | BLOCKED | Owner speaks each command; capture recognized phrase and actual reply |
| Continuous / background listening | Existing consenting sessions/tray | BLOCKED | Test on owner Windows session; do not grant microphone implicitly |
| Real Google Calendar / Tasks | Existing OAuth + new runtime | BLOCKED | Owner consent, chosen calendar/list and real responses |
| Genuine iPhone location / remote control | Existing signed foreground bridge | BLOCKED | Paired actual iPhone; no substitute sensor values |
| Automatic reminder without a request | Existing QTimer + new durable runtime | BLOCKED | Enable notifications, schedule a minute ahead, observe actual UI and speech |
| Genuine Gemini / ChatGPT responses | Existing browser/live providers | BLOCKED | Authorized provider session; source fixtures are not provider results |
| Approved downloads / content verification | Existing provider artifact ledger | BLOCKED | Real browser download and approved path/bytes hash |
| Voice-only Calculator / Notepad | Existing bounded exact-review workflow | BLOCKED | Windows apps and physical recognized speech; issue #138 checklist |
| CapCut edit / preview / verified MP4 | Existing export guards | BLOCKED | CapCut + disposable media; no export was run here |
| Real coding mission / worktree / tests / PR | Existing mission/CLI paths | BLOCKED | Owner project and coding provider; this development PR is not a JARVIS-operated live coding mission |
| Stop / Interrupt / cancel / restart | Existing policy + new worker/queue integration | BLOCKED | Physical in-flight task and restart observations; source tests remain separate |

## Phase 7 — Dependencies and performance

Read-only preflight evidence: `evidence/blueprint-completion/dependencies.json`.
Here: Linux Python 3.12.16; FFmpeg 7.1.5, ffprobe 7.1.5 and Tesseract 5.5.0
respond to version probes. pytest, PySide6 and keyring are missing here.
No package was installed. This says nothing about the owner's Windows PATH.
Named-zone data is optional; system/UTC work without adding tzdata.

All requested Windows performance states — idle, continuous voice, background
listening, active browser task, Google sync, coding mission, CapCut export,
and one-hour runtime — are **NOT RUN / BLOCKED** on the owner's machine.
The new read-only preflight can sample an already-running JARVIS process tree
with owner-attested activity labels; it never launches a mission or proves a
label is true. An hour needs 3600 seconds of actual runtime, not extrapolation.
See `BLUEPRINT_COMPLETION_OWNER_ACCEPTANCE_2026_12_02.md` for safe CMD steps.

## Phase 8 — Integration and final gates

| Requirement | Implementation / evidence | Next action |
| --- | --- | --- |
| Inspect newer commits / issues / PR | SOURCE PASS baseline exact SHA and CI verified; #138/#147/#150 read | Final branch lease prevents overwriting newer work |
| Review old PRs | SOURCE PASS current open inventory and conflict simulation; #148/#144/#140 are older/conflicting | Retain #150; no bulk merge; #145 only missing verifier/coverage is selectively ported |
| Preserve source manifest | IMPLEMENTED; regenerate and check exact published tree | Final source-integrity check and remote/local tree identity |
| Full Windows / Ubuntu / Protocol CI | Baseline SOURCE PASS; final-head result belongs to PR #150 checks | Wait for exact head; do not treat a prior green SHA as a new pass |
| Updated master blueprint / gaps | This requirement matrix, source audit, owner acceptance and readiness reports | Source PASS is distinct from LIVE PASS |
| Commit / PR / logs / screenshots | Same consolidated draft PR #150; safe text evidence saved | New GUI screenshot NOT RUN without Qt; prior setup capture is baseline evidence only |
| Main merge | NOT RUN / prohibited without owner approval | Remains draft; no merge requested while live acceptance is blocked |

## Remaining implementation gaps, explicitly

1. Unrestricted multilingual slot filling and translations for every scheduled
   notification; bounded supported commands and localized common replies exist.
2. Full multilingual/HTML-only email suggestion extraction; selected plain-text
   messages and source-linked bounded suggestions work.
3. Atomic collaborative Sheets compare-and-swap; before/after checks work but
   do not eliminate a simultaneous collaborator race. Do not use a personal
   range being edited concurrently.
4. A single completion-time/path schema across every legacy agent. Existing
   state histories/verified paths remain visible, not rewritten or guessed.
5. A guided owner reconciliation UI for ambiguous external writes. Replays are
   currently refused, which preserves safety; source inspection/manual Google
   verification precedes a new action.
6. Named-zone support on Windows where tzdata is absent, and all genuine device,
   provider, Google-account, CPU/RAM/hour and physical acceptance observations.

These are not marked complete. The committed runtime closes the principal
missing automatic-delivery and reviewed task-management paths; final readiness
requires the outstanding source gates and physical observations above.

API contract references used in source review: [Sheets RAW input option](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values/update) and [Gmail draft thread criteria](https://developers.google.com/workspace/gmail/api/guides/threads). These are documentation, not owner-account live evidence.
