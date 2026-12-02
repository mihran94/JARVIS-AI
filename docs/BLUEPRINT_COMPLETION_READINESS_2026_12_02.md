# Blueprint completion readiness — 2 December 2026

**Development implemented; physical release acceptance is not complete.**
Existing project only, consolidated PR #150, source operation via Windows CMD.
Main remains `d8473d7`; no merge, EXE, APK, installer, hardware activation or
software installation was performed by this mission.

## Completed development

- Automatic durable notification runtime in the existing reminder store and
  persistent queue: optional wake, morning/evening Google briefings,
  appointments, deadlines/overdue tasks, filtered email notifications and
  departure notices using only an explicitly approved matching route cache.
- Real existing QTimer/AssistantWorker wiring; configurable per-category opt-in,
  times, timezone, selected calendar/list, sync/late limits and speech request.
  No hidden Maps polling. UI presentation and requested speech are distinct
  from proof that the owner heard/read anything. Missed/uncertain are retained.
- Snooze/dismiss/reschedule/cancel, persistent attempts, deduplication, atomic
  claim, cancellation reconciliation, fresh-snapshot recovery and no replay
  after an interrupted presentation without an explicit notification retry.
- Actual voice intake and existing exact-review/one-use spoken code extended
  for Calendar create/move/cancel, task create/update/complete/priority,
  Unicode email draft/reply, document/sheet operations and one paid route.
  No sensitive action is executed just because an utterance matched.
- Exact Google reviews bind a non-secret per-service consent revision; revoke,
  reconnect or changed grants invalidate them before later HTTP dispatches.
  Token refresh under the same grant remains possible. Vault/metadata revision
  disagreement during a partial reconnect refuses dispatch.
- Startup callbacks are QObject-context-bound so immediate close cancels them.
- Restart preserves reviewed ambiguous Google identities, cancels unapproved
  reviews, and blocks writes if a legacy interrupted identity is unrecoverable.
- Stop checkpoints apply to every reviewed HTTP subrequest, including
  multi-step creates and rejected-token refresh; other worker syncs stay separate.
- Sheets creates explicitly use RAW values before numeric readback.
- Legacy 24-hour reminder/alarm syntax and custom labels remain usable.
  Appointment timing requires both endpoints for conflict/duration review.
  Reply drafts include original-message RFC headers and verify their thread.
- Conditional Calendar/Tasks writes, Docs required revision, exact readback,
  durable unknown-outcome refusal and no automatic external retry.
- Existing Personal Assistant panel now shows scheduling, merged task history,
  sources, details, verified receipts and untrusted email suggestions. HUD v2
  design and English controls remain; common conversational replies are
  localized but unrestricted multilingual slot filling remains PARTIAL.
- Scheduled and on-demand reads share the selected calendar/list; explicit
  appointment IDs do not require a separate upcoming event. Local priority
  sorts Tasks and is shown in pending-task replies.
- Calendar/Tasks pagination and all-day/cancelled handling hardened; authorized
  plain-text email bodies and nested Docs table text can be read.
- Only necessary HUD v2/Settings and --phase1 verifier coverage selectively
  ported from old #145. --acceptance / --runtime remain. Mark LVII excluded.
- Read-only dependency preflight and owner-attested existing-process CPU/RAM
  sampler; neither launches a mission nor installs dependencies.

## Actual validation

Baseline f41438e was independently verified green on Windows, Ubuntu and
Protocol before editing. The new tests are separate from that baseline:

```text
python -m unittest tests.test_personal_scheduler tests.test_google_reviewed_operations tests.test_personal_task_commands tests.test_google_reviewed_readback tests.test_personal_runtime_window tests.test_blueprint_verifier -v
Ran 65 tests
OK (skipped=7)
```

**57 passed; 8 GUI tests skipped locally because PySide6 is unavailable.**
This is not 65 passed. pytest/keyring are also absent here; nothing was installed.
All changed Python files compiled successfully. The new GUI cases exercise a
real Qt timer and existing voice-review/queue flow with synthetic boundaries
when run in Windows/Ubuntu CI. A focused GUI integration step has a
five-minute timeout before the full suite, so stalled native tests fail visibly. They are not microphone acceptance.

The manifest is regenerated and checked before publishing. The exact final
head's full Windows/Ubuntu/Protocol checks are at PR #150; the final response
and PR description record the observed result. A pending/red run is not
replaced by the baseline green result.

The first candidate `90345e3` failed full Ubuntu CI: 312 failed, 2558 passed,
34 skipped and 279 setup errors. The shared cause was scheduling widgets reading
PersonalRuntime before it existed. Runtime initialization was moved before
view construction; no failing tests were disabled. The original safe excerpt
is retained as `evidence/blueprint-completion/ci-startup-regression.txt`. Only
corrected-head checks count toward readiness.

Candidate `547e476` then passed both focused real-Qt steps but full Ubuntu
reported 3157 passed, 1 failed and 34 skipped. A late activation event accessed
a temporary test database after its directory was removed. The new Qt tests
now flush DeferredDelete and assert native destruction before cleanup; the
existing video-handoff regression is also in focused CI. Both OS jobs finish
independently, bounded to 45 minutes. This failed result is retained in the
same safe evidence file, never relabeled a pass.

The strict teardown then exposed queued startup voice-model callbacks executing
after native QLabel deletion (candidate `6b74488`: focused Ubuntu 5 failed,
12 passed). Startup maintenance/model/first-run callbacks are now bound to the
window QObject context; no runtime callback is suppressed by the test. Corrected
focused and full exact-head CI must pass before source readiness.

Candidate `342a7e7` subsequently had 3150 passed, 3 failed, 34 skipped and
8 setup errors: the archived fail-fast repair patch could not apply after the
setting was integrated into the workflow. That patch now documents the existing
setting without duplicating it. All five repair patches pass individual forward
checks and ordered application on a disposable copy. The actual APK/installer
workflows were not modified/applied or built during this verification. See
`evidence/blueprint-completion/patch-checks.txt`; final exact-head CI still gates
readiness.

Safe logs and source inventory: `evidence/blueprint-completion/`.
Dependency versions here are Linux observations; they do not prove the owner's
Windows requirements. No new GUI screenshot could be taken here without Qt.
The prior empty-field setup screenshot is baseline evidence only. No generated
or synthetic screenshot is substituted for Windows acceptance.

## Remaining implementation gaps

The master matrix names every requirement and next action. Main unresolved
implementation work is unrestricted multilingual slot filling/notification
translation, multilingual/HTML-only email suggestions, atomic collaborative
Sheets updates, unified legacy completion timestamps/path schema and a guided
owner reconciliation UI for ambiguous external writes. Replays are refused
rather than guessed. Named IANA zones need tzdata where the OS lacks it;
system/UTC work without adding a package.

## Genuine live evidence

**No new Windows, Google-account, provider, iPhone, CapCut, microphone/speaker,
real coding mission or one-hour run was performed.** No such executor/session
is exposed here. Fixtures, source CI and this development PR do not prove those
observations. Every row is BLOCKED/NOT RUN in the master matrix, with its exact
blocker. The owner-only acceptance document uses the actual existing CMD paths.

## Owner-only actions

1. Review the final source diff/checks in #150; do not merge yet.
2. Provide the authorized Windows session or run the read-only preflight on that
   machine. Approve an installation only if that Windows report proves it missing.
3. Complete per-service Google login/consent locally; never send credentials.
4. Pair the actual foreground iPhone PWA and consent to location; then observe
   real scheduled notifications and each provider/native workflow.
5. Measure each actual workload and one full hour; record the exact commit,
   recognized speech, review, output/readback, timestamps and safe logs.

Robotics stays simulation-only. Current readiness is **source integration
candidate, not final physically accepted JARVIS**.
