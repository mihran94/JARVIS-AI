# Final engineering review — 3 December 2026

Release decision: **development candidate; daily-use physical acceptance remains pending**.
Existing PR #150, branch `dev/live-acceptance-integration-20261202`. Main is
unchanged at `d8473d726080e35c02ae7e525711774227b5ebe6`. Starting head verified
against the remote: `f66a6c81a7dcac64afe3677709050801d3e0f08a`; no newer work was
present. The final candidate SHA and observed CI links are recorded in PR #150
so evidence can be attached without changing the commit being tested.

## Completed repairs

- Acceptance collector reads the actual runtime profile's `history.sqlite3`,
  or an explicit `--data-dir`, using SQLite `mode=ro` and `query_only`.
  It never constructs Store on the owner's database: Store performs startup
  recovery writes. Missing/unreadable metadata is UNKNOWN, not disconnected.
  Only allowlisted service names leave the metadata boundary; no vault access,
  account identifiers, tokens or consent identifiers. The offscreen page sweep
  substitutes an inert vault: normal Window construction checks provider keys,
  which must not reach the owner credential backend during collection. Metadata is explicitly
  distinguished from valid credentials and successful live service access.
- All 30 acceptance targets have stable IDs, explicit reasons and no live PASS.
  Synthetic smoke facts are separately labelled. Actual output checks are
  aggregated without exporting file paths or receipt bodies.
- Pytest failed/error/skip summaries and process failures propagate to collector
  exit status; the CMD wrapper preserves it across echo/pause. The source suite
  receives disposable app data, a development credential namespace and pytest
  temporary directory, separate from the metadata being inspected. Inherited
  JARVIS live-PC/audio/browser/container and external measurement flags are
  removed from the child, along with GITHUB_ACTIONS; Qt is forced offscreen.
  A previous live test cannot silently opt this diagnostic run into hardware.
- FFmpeg/ffprobe/Tesseract executable/version results are included alongside
  Python dependency detection (including native AEC) and the existing named-zone
  capability inventory. Tesseract detection shares the application fallback for
  approved Windows install folders when PATH does not include it.
- Unified history rehashes outputs for actions, jobs, tasks and receipts rather
  than trusting persisted flags. Repeated references are hashed once per read.
  UNC/device paths are refused to avoid automatic SMB authentication. Missing,
  modified and hashless files never acquire a verified flag.
- Newly finished generic tasks (including verified browser/PC actions) and queued launches record observed completion
  timestamps transactionally. Failed/running/cancelled rows do not count as
  completed today. Reconciliation records its own decision timestamp without
  pretending it knows when the original external action completed. Old records
  without a completion time remain unknown. Startup recovery also changes linked
  running action-history rows to interrupted, so history cannot hide recovery
  behind its previous status.
- Partial OAuth consent is refused before storing a token or connection.
  Explicit scope reduction on refresh invalidates the grant. An atomic enqueue
  guard prevents two identical reviews prepared concurrently from admitting
  duplicate in-flight Google writes. Existing exact reviews, consent revision,
  one-use execution claim, stop checks and unknown-outcome reconciliation remain.
- Docs reads request all tabs, recursively retaining child-tab identity and text.
  Replacements bind the reviewed revision and explicit reviewed tab IDs, refuse
  missing old text/tab identity, and verify per-tab readback. A text match across
  two tab boundaries is not accepted. The initial text and revision must agree.
  Qualified Sheets ranges retain their sheet name when narrowed to written cells.
- Local priority validation/labels are shared across task replies, overdue UI,
  briefing and scheduler reminders. Invalid stored priorities cannot crash reads.
  Google Tasks still has no invented cloud priority field.
- Coding-agent enumeration and search now enforce the workspace guard on every
  candidate and again when reading. A reproduced outside-file symlink leak is
  blocked; reads apply the character limit before allocating an entire large file.
- Browser worker shutdown no longer waits up to three seconds per worker on Qt's
  thread or drops live worker references. Window close retains the parent and
  polls until workers exit. Replaced workers are retained in a retired registry
  until they really finish, including Stop/resume/replacement sequences. A blocked-browser regression exercises that contract.
- Action-review text explicitly positions its cursor before delayed Qt layout,
  addressing the reported small initial scroll offset while preserving voice
  paging and the always-visible approval code.

## Audit scope and source map

The December 1 development blueprint, personal assistant blueprint, integration
master matrix, readiness/live reports, issues #138/#147 and PR #150 were read.
Earlier reports are historical evidence, not proof of the current source.

| Feature family | Existing implementation / verification focus | Remaining physical gate |
| --- | --- | --- |
| English Sci-Fi HUD v2 | desktop/app.py, prime shell/chat, HUD and layout tests; only command/close integration changed | Windows display/scaling and voice-only navigation |
| Gemini Live and local voice | desktop/live_voice.py, audio_aec.py, voice_panel.py, voice shutdown/approval tests | Actual mic, speaker, latency, interruption and Tamil/Tanglish/English recognition |
| Personal Assistant and alarms | core/personal_runtime.py, reminders, timezones, personal language/commands; selected lists, durable claims, freshness, missed/uncertain states | Observed timed wake, briefing, task and departure notifications |
| Google services | core/google accounts/services/operations/maps, desktop connection wizard; scoped vault, exact review, conditional writes/readback | Owner OAuth and each real read/write round trip |
| Location and phone | core/location.py, remote pairing/listener/server, foreground iPhone PWA | HTTPS pairing, permission/revocation, fresh real fix, phone controls |
| ChatGPT/Gemini browser | automation/provider_session.py, provider ledger/approval, desktop/provider_browser.py | Authorized provider sessions and one real task per provider |
| Windows and CapCut | automation/windows.py, capcut_export.py, desktop/capcut_voice.py | Calculator/note and disposable CapCut export from issue #138 |
| Coding | core/coding_mission.py, coding agent/workspace/tools and task queue | One approved provider-backed isolated mission and output review |
| Video, PDF/OCR, documents | video_studio, desktop/documents.py, core/ocr.py and knowledge | Native playback, representative PDFs/OCR and edit/export fidelity |
| News/research and memory | news, desktop research, core/store.py, saved projects/knowledge | Network/provider observation and saved-project restart |
| Queue/Stop/restart | agents/queue.py, workflows, security/policy.py, reconciliation, Window close | Interrupt during real work, restart recovery, one-hour observation |

This is a risk-directed module audit, not a proof of absence of defects in every
line or third-party dependency. Source/build/import tests do not establish
functional acceptance. The full suite must be evaluated on the exact candidate.

## Actual local validation

- 171 available unittest cases passed, zero skipped: protocol/read-only security,
  Google reviewed operations/readback, scheduler, language parsing, history,
  collector metadata privacy, duplicate admission, source import and metrics.
  Raw log: `docs/evidence/final-engineering/available-source-tests.txt`.
- `python -m compileall -q core desktop automation agents remote voice news
  security video_studio jarvis_unified scripts` passed.
- Full pytest was attempted and could not start: `No module named pytest`.
  The initial broad unittest selection also reported one import error in
  `test_speech` because PySide6 is absent; the available subset excludes that
  unavailable dependency. No full local-suite PASS is claimed.
- This executor initially has no pytest, PySide6, keyring or native AEC package.
  Permission for isolated cloud test dependencies was requested separately;
  nothing was installed without that permission. Windows PC installation is
  outside this work.
- Existing FFmpeg 7.1.5, ffprobe 7.1.5 and Tesseract 5.5.0 responded successfully.
  Named zones were available (599); this describes the Linux executor only.
- Source manifest is regenerated after final edits, restoring existing PWA icons
  from their checked-in sidecars first. The exact candidate is checked again.
- Windows/Ubuntu/Protocol results must be read from PR #150's exact-head checks;
  the old 3210/3215 totals must not be presented as this candidate's results.

## The earlier four local failures and Windows intermittency

1. AEC: the test feeds synthetic PCM arrays and does not open an audio device.
   Missing native `pywebrtc_audio.AudioProcessor` explains unavailability on this
   executor; the prior “no audio device” explanation was inaccurate. Do not skip
   or weaken this test. Run with the pinned AEC package in CI.
2. Voice review paging (local and Live): both cases assert initial scrollbar zero
   after delayed offscreen layout. Cursor initialization is repaired in source;
   both GUI cases must pass on final CI before calling the repair verified.
3. Built-in web panel: its child process uses Qt WebEngine, not a separately
   installed Playwright browser. The prior generic “no browser installed” reason
   is insufficient. PySide6 absence currently prevents reproducing this test
   locally. Preserve the test and inspect exact-head CI diagnostics.
4. Windows close timing: finding an identical commit passed elsewhere proves
   intermittency, not that the path cannot block. The browser shutdown path did
   contain bounded waits and dropped references. It is now asynchronous and has
   a worker-retention/event-loop regression. The original timing test remains.
5. Browser `ERR_NO_BUFFER_SPACE`: resource exhaustion is plausible, but two CI
   jobs on separate hosted runners do not by themselves prove shared socket
   exhaustion. No blanket retry, broad skip or increased timeout was introduced.
   A recurrence needs the failing runner's browser/process/socket evidence.

## Security and practical limitations

- Tokens remain in explicit OS credential backends (Windows Credential Manager /
  macOS Keychain), never a plaintext fallback. The collector does not validate
  those tokens. Live disconnect/revoke/expired-token behavior remains to observe.
- Existing approval gates and grant identity checks are preserved; unknown
  external outcomes require owner reconciliation. Queued claims cannot replay.
- Sheets values updates cannot provide compare-and-swap; another editor can race
  between the final read and write. The disclosure remains in plans/receipts.
- Docs tab text is now complete for supported text runs. Full rich formatting,
  charts, images, suggested edits and round-trip rich-document export are not
  implemented or certified by this change. Sheets uses the existing value-based
  contract; rich grid formatting fidelity remains a gap.
- Rehashing large local exports performs real disk I/O. It is deduplicated within
  a history read but is not a measured performance guarantee; workload CPU/RAM,
  network timeout behavior and one-hour stability require observations.
- Scheduling needs the application running and fresh cloud snapshots. There is
  no promise of delivery while Windows is asleep or the iPhone PWA is suspended.
- No new Google account, provider, Windows, phone, native editing, voice or
  one-hour live acceptance was performed in this environment.
- No main merge, installer/EXE/APK build, Mark LVII plugin, credential exposure or
  destructive operation is part of this mission.

## Windows CMD physical acceptance

Use the reviewed PR branch in the existing approved source environment. Do not
merge main or run a setup/install script as part of this acceptance.

```cmd
git status --short
git rev-parse HEAD
.venv\Scripts\python.exe scripts\source_manifest.py --check
call START_JARVIS_M.cmd --dev-data --smoke-test
call WINDOWS_LIVE_ACCEPTANCE.cmd --json windows-final-evidence.json
echo %errorlevel%
```

The JSON filename must be fresh. For metadata from a particular existing profile:

```cmd
call WINDOWS_LIVE_ACCEPTANCE.cmd --no-suite --data-dir "C:\path\to\existing\JarvisM-profile" --json windows-profile-evidence.json
```

Do not infer production connections from a development profile or vice versa.
First connect Calendar/Tasks/Gmail read-only in the owner's browser. For every
write inspect exact recipient/resource/time/content and approve that action.
Never send credentials or the database. Review evidence JSON before sharing.

Use all 30 rows in `BLUEPRINT_COMPLETION_OWNER_ACCEPTANCE_2026_12_02.md`, with
PASS/FAIL/PARTIAL/BLOCKED/NOT RUN and the exact SHA. Record recognized speech,
review and one-use code outcome, timestamps, output hash/readback, restart and
Stop behavior. For CapCut/Calculator follow issue #138 with disposable outputs.
A real microphone/speaker and paired foreground phone are required for their
rows. Missing prerequisites are blockers, never fabricated PASS results.

For an already running approved JARVIS PID (replace 1234):

```cmd
.venv\Scripts\python.exe scripts\personal_acceptance_preflight.py --pid 1234 --activity one_hour --seconds 3600 --json windows-hour-evidence.json
```

Repeat measurements for idle, voice, browser, Google sync, coding and CapCut as
those workloads actually run. The activity label is owner-attested; samples
alone do not prove that the labelled feature worked.
