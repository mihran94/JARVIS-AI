# Current blueprint completion update

The automatic runtime and reviewed Google/task-management integration described
as missing in the historical record below are now implemented in source. See
[BLUEPRINT_COMPLETION_MASTER_2026_12_02.md](BLUEPRINT_COMPLETION_MASTER_2026_12_02.md)
and [BLUEPRINT_COMPLETION_READINESS_2026_12_02.md](BLUEPRINT_COMPLETION_READINESS_2026_12_02.md).
Actual Google/Windows/iPhone live acceptance remains BLOCKED; the older source
test counts below do not prove the new head. Main is not merged.

---

# Final Google and Windows acceptance — 2 December 2026

Branch: `dev/live-acceptance-integration-20261202`; consolidated PR: #150.
Main already contains HUD fix #149 at `d8473d7`. This PR is **not merged**.
This report supersedes the current-status claims of rounds one and two;
their historical results remain available, with corrections at their top.

## Observed fixes

- Google setup buttons now display and retain the setup wizard. Qt converts
  string enums stored in combo boxes to strings; the wizard converts the
  selected value back before using service methods.
- Voice connect opens that same wizard with the requested service selected,
  including its real loopback callback, rather than opening a URL whose port
  has no listener. The wizard keeps polling while token exchange is slow.
  Cancel, Escape and close invalidate pending OAuth state; a cancelled code
  exchange cannot save a grant afterwards.
- Gmail drafts use base64url-encoded MIME, including Tamil text. Reply thread
  IDs are inside the Gmail Message object. `gmail.compose` is necessary for
  draft creation and **also permits sending at Google**. JARVIS enforces its
  no-send rule in the HTTP transport: message/draft reads and draft creation
  only. There is no send action in the app. The wizard discloses the actual
  scope before consent.
- Access-token refresh remains automatic with one retry after a 401. Confirmed
  `invalid_grant` clears local authorization and requires reconnection.
  Network failures, 429/5xx and malformed refresh responses keep the grant
  and report an error rather than falsely treating an outage as revocation.
- Google network calls and phone polling run away from Qt's UI thread. Stop
  discards late replies, cancels phone polling and closes queued location
  jobs. Exit keeps the window alive until its workers finish. Phone bridge
  updates are queued onto Qt's GUI thread.
- Saved location renders a valid, key-free Maps hyperlink. Unsolicited phone
  timestamps are converted from milliseconds to seconds. Both location
  endpoints require desktop permission; late answers cannot revive cancelled
  jobs. Permission is checked again when queued updates reach the window.
- Routes requests now use the documented Routes API `computeRoutes` endpoint,
  API-key header and field mask; the former code called legacy Directions
  despite the guide telling the owner to enable Routes. Daily request slots
  are reserved atomically before requests, including concurrent callers.
- Meet reads an owner-supplied code using `spaces.get`; the earlier probe
  called a `spaces.list` endpoint that does not exist. Missing Meet codes or
  accessible Docs/Sheets are NOT RUN, not a successful live read.
- Future departure calculations say “Leave at HH:MM”, not “Leave now”.
- Automatic installer packaging is disabled. The installer workflow requires
  explicit `workflow_dispatch`; normal Windows/Ubuntu source CI continues.
  No EXE, installer or APK was built for these changes.

The HUD v2 and English interface are preserved. Existing Tamil, Tanglish and
English parsing tests remain in the test run; these do not prove live speech.

## Evidence and limits

Validation results are recorded below after the run. The setup PNG in
`evidence/2026-12-02-final/` is an actual capture of a Qt widget rendered on
Linux offscreen, with empty credential fields. It is not a Windows
screenshot. The location screenshot upload was blocked by automatic review
because sensitive information could not be ruled out; it is excluded from
the deliverables. Location rendering is covered by the integration test,
using synthetic coordinates, not a genuine iPhone sensor reading.

The loopback test makes a real HTTP callback to 127.0.0.1 and delays a
synthetic token exchange. It tests the actual wizard lifecycle without
using an owner's credential. The signed phone probe uses an in-process
bridge and synthetic coordinates, not physical hardware or a real device.

## Recorded validation

| Check | Observed result | Evidence |
| --- | --- | --- |
| Focused Google/phone desktop and request-boundary tests | **83 passed**, 7.65 s; synthetic transports, real loopback callback, no owner credentials | `evidence/2026-12-02-final/focused-tests.txt` |
| Reminder calculations | **13 passed**; includes future departure text | `evidence/2026-12-02-final/reminder-rules.txt` |
| Real local signed HTTP/TLS bridge listener tests | **17 passed**, 6.30 s; test-owned loopback endpoints | `evidence/2026-12-02-final/bridge-listener-tests.txt` |
| Synthetic phone bridge probe | **PASS** for the in-process signed path and invalid coordinate refusal; not a genuine device | `evidence/2026-12-02-final/synthetic-phone-probe.txt` |
| Full local suite | **BLOCKED / INCOMPLETE**, not green; approval review stopped unexpected unverified internal HTTP access. A broad retry with model discovery isolated was also blocked. Neither blocked command was resumed. | `evidence/2026-12-02-final/local-full-run-status.txt` and `local-full-run-incomplete.txt` |
| Real Chromium browser attempt | **1 failed, 3 passed**; missing `/usr/lib/chromium/chromium` behind system wrapper; no installation attempted | `evidence/2026-12-02-final/real-browser-attempt.txt` |
| Protocol CI on code commit bc25066 | **SUCCESS** | <https://github.com/mihran94/JARVIS-AI/actions/runs/46906120249> |
| Windows and Ubuntu full CI on code commit bc25066 | **IN PROGRESS** at report time; earlier branch results do not prove this new commit | <https://github.com/mihran94/JARVIS-AI/actions/runs/46906120219> |
| Installer CI | **SKIPPED**, as intended; packaging requires explicit manual dispatch | <https://github.com/mihran94/JARVIS-AI/actions/runs/46906120408> |
| Source integrity | **MATCHES** after restoring the PWA icons and regenerating the manifest | `python scripts/source_manifest.py --check` |

Automatic review also rejected uploading a location screenshot because it
could not verify absence of sensitive content. That image is excluded;
the empty-field setup screenshot and text/test evidence are retained.
The synthetic phone probe now generates a fresh random pairing secret for
each run rather than embedding a shared value in its source.

## Owner acceptance still required

| Acceptance item | Current status | Exact missing evidence |
| --- | --- | --- |
| Calendar, Tasks, Gmail, Contacts, Drive, Docs, Sheets, Meet | NOT RUN with owner account | JARVIS OAuth consent and an actual API response for each service; one real draft created and read back without sending |
| Google Cloud configuration | NOT VERIFIED | Desktop OAuth client/test user, enabled APIs, Routes/Geocoding key restrictions, application restrictions, billing and explicit quotas observed in owner's console |
| Genuine iPhone location | NOT RUN | Paired iPhone, foreground PWA over HTTPS, desktop sharing allowed, iOS permission, real sensor coordinates/accuracy/time and a clickable Maps link |
| Daily briefing | On-request calculation tested; scheduled cloud delivery NOT PROVED | Connected Calendar/Tasks and spoken output on Windows; scheduled daily cloud briefing still needs runtime integration/acceptance |
| Appointment and task deadline alerts | Calculation tested; automatic cloud delivery NOT PROVED | Calendar/Tasks calculations are not yet wired to recurring desktop delivery; local reminders use their existing scheduler |
| Departure alert | Route and departure calculation tested; automatic delivery NOT PROVED | Owner-authorized route, correct origin/destination, time-triggered delivery; no background paid routing was enabled |
| Voice reminders and languages | Source tests only | Real microphone/speaker, Tamil/Tanglish/English utterance and observed reminder delivery |
| Windows CMD, tray, close/restart, one-hour runtime | NOT RUN on owner's PC | Windows source execution, observed behavior and measured CPU/RAM on that PC |
| Gemini Live and ChatGPT | NOT RUN with provider | Owner account/session or key, approved exact prompt, final response and voice interruption |
| CapCut | NOT RUN | Installed CapCut, approved owner project, export and verified file/readback |
| Coding Agent | NOT RUN live | Owner project/worktree, approved change, diff and tests with the configured coding provider |
| Consolidated integration | PR #150 updated; unmerged | Owner review/approval and the outstanding physical acceptance evidence |

No Windows desktop or paired iPhone control tool is available in this
session. Google/Gmail connectors, even when signed in, do not exercise
JARVIS's own stored OAuth client or tokens and are not substituted for
these tests. No owner credential or paid Maps request was used here.

## Owner setup: first step only

In the existing Google Cloud project, open **Google Auth Platform → Clients**
and check whether a client of type **Desktop app** already exists. Reuse it.
Do not share its secret or API key in chat. After that is confirmed, follow
`GOOGLE_CLOUD_OAUTH_SETUP_2026_12_02.md` to save credentials locally and
connect **Calendar read-only first**. Each subsequent service is connected
and observed separately. No installation is needed for this step.

## References checked

- Gmail scopes: <https://developers.google.com/workspace/gmail/api/auth/scopes>
- Gmail draft format: <https://developers.google.com/workspace/gmail/api/guides/drafts>
- OAuth refresh expiry: <https://developers.google.com/identity/protocols/oauth2>
- Meet get: <https://developers.google.com/workspace/meet/api/reference/rest/v2/spaces/get>
- Routes: <https://developers.google.com/maps/documentation/routes/compute_route_directions>
- Maps security: <https://developers.google.com/maps/api-security-best-practices>
- Maps costs: <https://developers.google.com/maps/billing-and-pricing/manage-costs>
