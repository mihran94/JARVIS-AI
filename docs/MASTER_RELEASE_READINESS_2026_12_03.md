# M-CORE master release engineering and acceptance record — 3 December 2026

Release decision: **development candidate; physical daily-use acceptance blocked**.
Only master PR [#152](https://github.com/mihran94/JARVIS-AI/pull/152), branch
`dev/mcore-master-release`, tracking [#151](https://github.com/mihran94/JARVIS-AI/issues/151).
Main inspected at `724ab7704a20342494ba9af96a16979c7e35ea07`; starting master head
`dea35b025fbc02157c6a4c15fe58d17dae3b54ba`; no newer work was present at inspection.
Final tested SHA, exact-head CI totals and evidence links belong in PR #152 and
#151, so attaching results does not change the commit being tested. No merge is authorized.

This record supersedes historical readiness statements about unavailable cloud
Qt dependencies, process-local phone replay, synchronous history hashing and
unsupported boolean Docs formatting. Historical reports remain provenance,
not current evidence. The original development blueprint, completion master,
owner checklist, final engineering review, reconciliation and issues #138,
#147 and #151 were checked against executable source paths and regressions.
A source inventory/syntax scan complements focused code review; this is not a
claim of formal verification or certification of every line in every module.

## Completed engineering changes

- Production Phone Remote uses the existing ReplayGuard with the application
  SQLite Store. Successful authentication precedes an atomic durable nonce
  claim. Unique digest rows survive restart/reconnection; expiry is indexed;
  capacity refuses new requests rather than evicting live claims. Database
  failure refuses requests. Secrets, bodies and raw nonces are not stored.
  A persisted clock high-water mark refuses backwards wall-clock jumps exceeding
  one second, including after expired rows were pruned. Restore the correct
  system clock before reconnecting; there is no remote ledger-clear bypass.
- OAuth final consent commits/cancellation share a local lock, without holding
  it over HTTP. Concurrent callbacks cannot commit the same state twice. A late
  refresh cannot overwrite or delete a reconnected grant. Disconnect removes
  local authority before best-effort remote revocation, and invalidates pending
  authorization for that service. Emergency Stop and final window close cancel
  an open sign-in flow. All owned AssistantWorker operations now carry a
  worker/policy checkpoint into Google transport and credential refresh; Stop
  prevents the next request, including refresh after a rejected response. The
  OS vault remains the credential boundary.
- History metadata/receipt recording does no output hashing. The existing
  window-owned AssistantWorker hashes in the background; Stop and close cancel
  it. Default verification caps each file at 128 MiB / two seconds and a UI
  batch at three seconds (cooperative checks between 64 KiB reads). Local
  non-regular files, direct symlinks, network/device paths, missing hashes,
  changed files, cancellations and limits cannot produce a verified flag.
  Handle/path identity is checked before and after hashing and again before
  GUI publication. Refresh compares the local file identity and invalidates
  changed/missing outputs immediately. An in-memory 30-second bounded cache
  avoids hashing unchanged files on every one-second history refresh; expiry
  requires a fresh check. Persisted success flags are never trusted. Synchronous non-UI history reads also have a batch budget.
- Docs replacement accepts an exact selected `tab_ids` list, retains all other
  tabs in readback, and binds requiredRevisionId. Existing all-reviewed-tabs
  behavior remains when selection is omitted. Supported `format_document`
  reviews one unique literal body text run in a selected tab, resolves UTF-16
  indices correctly, and changes only explicit boolean bold/italic/underline/
  strikethrough fields. It binds consent, revision, exact range and one-use
  queue claim, checks text/tab identity and target style coverage after write.
  Omitted/inherited style fields are not treated as false: verification requires
  explicit readback of every requested field, or the outcome stays unknown.
  A reset regression reproduced the prior false-success case and guards it.
  Ambiguous/redacted/multi-run targets and unsupported style fields are refused.
  Readback failure stays outcome unknown; it never becomes a retry permission.
- Formatting can be proposed through the existing English/Tamil/Tanglish
  management parser and exact review, for example:
  `format document DOCUMENT_ID tab TAB_ID text "Heading" bold on`.
  The existing structured review also supports it. This adds no separate agent.
- Local priority validation rejects booleans; labels use the existing shared
  helper. Scheduled daily/evening briefings now include the first five pending
  task labels in priority order, consistent with Tasks replies and the panel.
- `scripts/test.cmd` no longer installs software. It runs the approved source
  environment, accepts pytest arguments, captures the actual exit code before
  pause and returns it. A native Windows regression exercises passing/failing
  pytest invocations. Existing startup/phase1/acceptance wrappers remain.
- Full-suite execution also exposed a native abort after 78 successful test
  assertions. A diagnostic hook identified running VoiceWorkers left by two
  dashboard test teardowns that called deleteLater immediately after asynchronous
  close. Those teardowns now assert the existing bounded shutdown/join contract
  before deleting the window; neither the abort nor a mere assertion count is
  treated as a successful process exit.
- Full-suite execution reproduced an EXDEV history-restore failure when system
  temp and the destination database reside on different filesystems. Restore now
  stages in a private temporary directory beside the destination, preserving
  atomic replace; an explicit cross-device regression and existing restore
  tests exercise it.
- Cybersecurity listener diagnostics treat wildcard IPv4/IPv6 binds as beyond
  loopback, and do not claim firewall reachability from a bind address alone.

## Requirement matrix

“Preserved” means an existing implementation was retained and exercised by the
source suite, not a physical PASS. Every account/device/provider observation
below still requires the 30-row owner acceptance record.

| Requirement | Actual implementation / verification path | Limit or physical gate |
| --- | --- | --- |
| One master development PR | #152 only; lease-checked branch update | No main merge, force push or branch deletion |
| English Sci-Fi HUD v2 / Settings | desktop/prime_ui.py, app.py; test_mcore_hud, test_settings_views | Real DPI, rendering and Tamil fonts |
| Voice-first Tamil/Tanglish/English | desktop/live_voice.py, voice_panel.py, personal_tasks.py, core/personal_language.py | Physical recognition, synthesis and provider |
| Local and Gemini Live Interrupt | app.py + test_hud_v2_keyboard_controls | Speech-only interruption; physical playback still required |
| Mute invalidates spoken approvals | existing F4/voice review session gates and HUD regression | Actual microphone routing |
| File/folder approval ordering | app.py/attachments.py, current Automation menu regressions | Disposable local paths, no overwrite |
| Windows CMD startup/test status | START_JARVIS_M.cmd, VERIFY_JARVIS.cmd, scripts/test.cmd | Exact-head Windows CI and owner checkout |
| Phone authenticated replay | remote/replay.py + production bridge_panel.py wiring; test_master_security | Real foreground HTTPS phone; DB rollback/backup is a separate trusted local operation |
| Pairing / revocation / reconnect | remote/pairing.py, server.py; restart/revoke/replacement-key tests | Real PWA pairing and key removal |
| OAuth credentials / scope / consent | core/google/accounts.py; account/lifecycle/race tests | Actual OAuth account consent; no plaintext fallback |
| One-use external actions | core/google/operations.py, provider_browser.py, security/policy.py | Admitted network effects cannot be undone by Stop |
| Owner reconciliation | core/reconciliation.py + Personal Assistant panel | Owner must inspect the external service first |
| Emergency Stop / cancellation | app.py, policy.py, window-owned workers, new hash/OAuth tests | In-flight reads remain bounded by existing HTTP timeouts |
| Shutdown / restart recovery | retained async browser shutdown, Store interruption and no auto-replay | Physical Windows close/restart/one-hour session |
| Morning alarms | core/personal_runtime.py / real reminder QTimer | App running, awake PC and enabled schedule |
| Daily/evening briefing | successful fresh Calendar/Tasks snapshots, priority labels | Actual scheduled speech/UI delivery |
| Appointments / departure alerts | event identities, reviewed route cache, freshness checks | Real Calendar + approved Maps estimate; no paid auto-refresh |
| Tasks / deadlines / overdue | Tasks API, local clock/date semantics and durable reminder IDs | Correct owner list, timezone and actual notifications |
| Task priority consistency | core/task_priority.py, assistant/runtime/panel | Local 0–9 priority; Google has no priority field |
| Important email notifications | read-only filter, message-ID dedup, untrusted suggestions | Owner filter and real messages |
| Calendar create/update/cancel | version/If-Match/readback and exact review | Specific event/instance; real account semantics |
| Tasks create/update/complete | exact fields, version/readback, selected list | Real account |
| Gmail reads/drafts/replies | MIME parsing, draft verification, transport send denylist | Draft-only; Google compose scope itself can send |
| Contacts | authorized People lookup | Real contact consent |
| Drive | authorized search and source links | No personal-file overwrite |
| Docs read/update/format | nested tabs, selected replacement, boolean styles, revision/readback | Full rich round-trip, images/charts/suggestions/export remain unsupported |
| Sheets read/create/update | existing RAW values, qualified ranges, exact cells/readback | Values contract; full rich-grid editing unsupported; non-atomic warning retained |
| Meet | authorized space/link and meet.google.com handoff | Browser open does not prove attendance |
| Maps / real location | core/location.py, signed foreground phone fix, approved paid routes | Real sensor permission/freshness/accuracy; no guessed fix |
| Gemini/ChatGPT Browser Agent | automation/provider_browser.py ledger, desktop worker/session | Signed-in provider, exact prompt, actual response/download |
| Windows PC Control | automation/windows.py/desktop_tasks.py, spoken approval | Actual Calculator/Notepad; no cloud substitute |
| CapCut / Video Editing | automation/capcut_export.py, desktop/capcut_voice.py, video_studio | Real editing/media/full decode/export hash, issue #138 |
| AI Coding Agent | core/coding_mission.py, coding_workspace.py, developer_studio | Separate approved disposable repo for a real draft PR |
| Research / News | news/briefing.py, knowledge/research workers, citations | Actual live sources/provider results |
| PDF / OCR / documents | desktop/documents.py, core/ocr.py/knowledge.py | Approved sample PDF/image and installed OCR |
| Memory / saved projects | memory/memory_service.py, developer_studio/projects.py/context.py | Owner project paths and resumed conversation |
| Mission Control | core/mission.py/tools, desktop/mission_controller.py | Actual short approved mission and Stop |
| Communication / Business | business/drafting.py, Gmail drafts, source-linked suggestions | Outbound sends intentionally excluded |
| Cybersecurity | scoped read-only diagnostics and redacted reports | No vulnerability-free claim from these diagnostics |
| iPhone Remote Control | remote/server.py/review.py/jobs.py + existing PWA | Foreground HTTPS, actual phone and authorized operation |
| Persistent queue / receipts / times | agents/queue.py, core/store.py/action_history.py | Old unknown timestamps stay unknown; no automatic replay |
| Output verification / CPU / RAM | owned bounded hash worker; no persisted flag trust | Slow filesystem reads are cooperatively cancellable, not forcibly interrupted; >128 MiB stays unverified by default |
| Background listening/network | existing consent and worker ownership, bounded HTTP | Physical idle/voice/network CPU/RAM measurements still needed |
| Robotics | existing robotics/simulation.py and safety boundary | Simulation-only; no hardware activation |
| Prohibited additions | No Mark LVII plugin, installer, EXE or APK | Source CMD operation only |

## Automated evidence and known failures

Starting master `dea35b0`: Desktop CI run 47076096360 completed successfully:
Windows 3242 passed / 39 skipped; Ubuntu 3247 passed / 34 skipped. Focused HUD/runtime
17 passed on each. Protocol run 47076096555 passed. Windows CMD startup passed.
These are baseline evidence, not the new candidate results.

New focused runs before full-suite freeze: security/hash/OAuth/Docs/Google/runtime
69 passed / 1 platform skip; additional security/hash/HUD/verifier/Cybersecurity
61 passed. Test invocation mistakes (wrong test filename and an incorrect parser
import in a new regression) were corrected; they are not reported as passes.
No test assertion was removed to accommodate a source failure. The receipt test
now checks the changed contract: record metadata without disk I/O, then verify.
The new CMD native regression is platform-gated to Windows; it is not a skipped
failure. The later Stop/credential-context focused suite passed 76 tests.

An additional optional sounddevice 0.5.3 experiment produced 9 passes / 1 failure:
its Python wrapper was installed but could not load the absent native PortAudio
library. The traceback and native-library inventory establish this environment
blocker; no test/skip was changed. The extra wrapper was removed to restore the
canonical requirements-dev environment. That optional real-library path remains
BLOCKED here, independently of the pinned pywebrtc synthetic AEC test and of
owner Windows audio acceptance. The full exact-head suite/CI results are attached to #152 after running.
An intermediate Windows job exposed the quoted-CMD test invocation (corrected)
and one cross-origin history verification failure. The original assertion stays
strict; verification reason/native identity/duration diagnostics and an early
critical-regression CI gate were added to investigate it without retries or
increasing the verification limits. Windows cache diagnostics subsequently proved the rejection came from the
path-versus-descriptor snapshot comparison while the path snapshot stayed
unchanged. Cross-API comparison now uses file identity/size, with complete
path and descriptor metadata each required to remain stable independently
through the read. A differing-timestamp-view regression and a descriptor-only
mutation regression preserve both portability and fail-closed change detection.
Final disposition still requires exact-final Windows CI.

The cloud venv contains the owner's approved pinned test dependencies and the
HTTPX SOCKS extra needed by this cloud proxy configuration. Nothing is installed
on the owner's Windows machine. No hardware/live opt-in flags are enabled in
local source-suite children. Full local execution uses bounded batches in two
isolated worktrees to avoid accumulating thousands of native Qt objects in one
process; hosted CI also runs the unbatched full suite on both OSes.

Previously reported AEC, local/Live review paging and Qt WebEngine failures must
be checked in the full new suite; missing physical audio is not an explanation
for synthetic AEC. Existing shutdown/socket tests remain unchanged: no blanket
retry, timeout increase or failure-hiding skip is added. A recurrence needs its
actual logs/process evidence. Source integrity must pass after restoring the
checked-in PWA icon sidecars; the manifest covers checked-out CMD CRLF bytes.

## Physical Windows handoff: all 30 targets

The complete existing [owner checklist](BLUEPRINT_COMPLETION_OWNER_ACCEPTANCE_2026_12_02.md)
retains targets 1–30, exactly matching `scripts/windows_live_acceptance.py`.
**All 30 are BLOCKED / NOT RUN in this cloud session.** The collector cannot
turn source fixtures, metadata or offscreen page sweeps into live PASS.
Use #151 for the operator's sanitized evidence; #138 covers native/voice/CapCut,
#147 Google/phone. Operator/channel confirmation is pending; no operator has
been represented as having performed or approved a test.

Use the existing approved clean Windows source checkout and approved venv. Check
`git status --short` first; do not overwrite local work or run setup/install.
Fetch the master branch, check out the exact final SHA published in #152, then:

```cmd
git rev-parse HEAD
.venv\Scripts\python.exe iphone-pwa\icons\restore-icons.py
.venv\Scripts\python.exe scripts\source_manifest.py --check
call VERIFY_JARVIS.cmd --phase1
echo %errorlevel%
call START_JARVIS_M.cmd --dev-data --smoke-test
echo %errorlevel%
call WINDOWS_LIVE_ACCEPTANCE.cmd --json windows-master-evidence.json
echo %errorlevel%
```

Use a fresh JSON filename. The default collector reads actual application
metadata read-only; `--data-dir` can select an existing approved profile. Metadata
is not proof of working OAuth credentials. Never upload tokens, vault contents,
mail bodies, personal file contents or unredacted logs/screenshots.

Additional operator checks: replay a captured *test* authenticated request after
restart (must be refused), revoke and pair a replacement key, Stop during file
hashing/sign-in, change/delete an output while its history is visible, test a
large output limit, local/Live Interrupt and F4 during an exact spoken review,
selected-tab Docs replacement/style readback, wrong/expired approvals, sheet
non-atomic disclosure, and one-hour CPU/RAM/worker/socket measurements. For the
Coding Agent draft-PR target, first obtain a separately approved disposable test
repository; do not create another JARVIS development PR.

## Remaining limits and release blockers

- All genuine Windows/audio/Google/provider/phone/CapCut/one-hour evidence remains
  owner/operator-only; daily-use release is not certified by automated CI.
- Supported language commands/styles are bounded. Unrestricted multilingual slot
  filling and arbitrary rich-document/grid round-trip fidelity are not complete.
- Maps billing/key restrictions/Cloud quotas and OAuth production verification
  are external owner settings. Cached routes are not continuous live traffic.
- Scheduling needs the app running, fresh snapshots and an awake PC. PWA location
  requires an authorized foreground page. A rendered/requested notification is
  not proof the owner heard/read it.
- SQLite replay persistence assumes the local history is not manually rolled
  back/tampered with and the paired secret stays in the OS vault. Standalone
  protocol fixtures can still explicitly use volatile ReplayGuard mode.
- Files exceeding verification limits remain visibly unverified; the existing
  agent's own export validation is separate. Disk I/O cannot be forcibly killed
  safely inside a Python thread; cancellation is checked between bounded reads.
- Main remains unchanged until explicit owner approval for this master PR.

API contract checked against the official [Docs request reference](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request):
explicit tab criteria, updateTextStyle field masks and UTF-16 ranges. This is
API contract research, not a live Google-account observation. The official
[TextStyle inheritance contract](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents#TextStyle)
explains why an omitted boolean cannot prove a requested reset.
