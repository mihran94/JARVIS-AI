# Windows acceptance handoff: voice-reviewed CapCut and a calculation note

Prepared for a Windows-connected test agent using the reviewed source candidate.

**Physical Windows, microphone, speaker and CapCut export status: NOT RUN for
these changes.** The source review environment provided a Linux desktop and no
Windows executor. No test was dispatched to the owner's PC or a remote “dot”
agent. This document is an execution handoff; synthetic tests and source CI are
separate evidence.

Use the existing JARVIS-AI repository and the source candidate supplied for
review. Record its exact commit after publication; do not infer it from this
document or an earlier PR. The
[CapCut voice workflow](CAPCUT_VOICE_WORKFLOW.md) describes the current grammar
and the final-speech, visible-review, one-use-code and guarded-worker design.

## Scope and prerequisites

- Run from Windows CMD using the existing approved Python environment. Do not
  run setup, install dependencies or remote-access software, build an EXE/APK,
  change credentials, or merge to main as part of this test.
- Use one separately named test project and generated media. Do not edit an
  existing personal project, overwrite an output, or delete user data. Keep
  failed/partial test output for diagnosis and use a new filename on a retry.
- Confirm that CapCut, the required FFmpeg/ffprobe executables, and the existing
  runtime dependencies are already available. Record their versions. A missing
  prerequisite is **BLOCKED**, not permission to install it.
- Use saved, already-authorized Gemini, microphone and device settings. The
  visual editor sends the reviewed CapCut client-area images and task text to
  Gemini. Do not copy keys into a test report or bypass a sharing/approval gate.
- For unattended runs, continue quiet checks that are already authorized.
  Do not start audible playback or a microphone acceptance session unless the
  existing authorization and environment support it. A real spoken-input or
  audible-response check can remain **BLOCKED — owner/device participation**.
- Preserve the user's approval mode and permission settings. If a check requires
  a setting that is unavailable or not authorized, record the blocker instead
  of broadening permissions to make the test pass.

Before launching, record `git rev-parse HEAD`, `git status --short`, Windows and
CapCut versions, display scaling, selected input/output devices, and whether the
checkout is the source under review. Do not include keys, unrelated window titles
or personal projects in screenshots/logs.

When this checkout already has its approved `.venv`, these are the source-only
checks; an absent environment is a blocker:

```cmd
.venv\Scripts\python.exe -m pytest -q tests\test_capcut_voice_commands.py tests\test_capcut_voice_approval.py tests\test_capcut_voice_lifecycle.py tests\test_capcut_export_binding.py
.venv\Scripts\python.exe -m pytest -q tests\test_capcut_visual.py tests\test_capcut_visual_completion.py tests\test_capcut_visual_guards.py tests\test_capcut_export_verification.py tests\test_voice_approval_parser.py tests\test_voice_action_approval.py tests\test_voice_approval_lifecycle.py
call START_JARVIS_M.cmd --dev-data --smoke-test
call START_JARVIS_M.cmd --dev-data
```

`--dev-data` separates the development profile. It may require provider/device
configuration that is not present in that profile. Do not silently switch to the
owner's normal profile or change its settings to get around that blocker.

## Record the interaction method honestly

The user's acceptance goal is **voice input through completion without manually
operating the keyboard or mouse**. JARVIS's own guarded native mouse/keyboard
actions are the implementation under test. An agent typing a command, clicking
Approve, selecting a save path or injecting a transcript is useful component
testing, but it does not establish that the complete voice-only flow works.

The reviewed source has these specific boundaries:

| Operation | Implemented route | Acceptance implication |
| --- | --- | --- |
| Visual edit | A trusted final local recognition or completed Live user turn parses `capcut visual <goal>`, `capcut-la <goal>` or `/capcut <goal>` before generic action routing | Observe the raw Heard text and the exact goal/image-sharing review. Optional leading English/Tamil JARVIS M addresses are supported. |
| Visual approval | The existing Chat card shows a six-digit action code, bound to the exact goal and original editor window | Speak `approve action` or `decline action` with that code within 90 seconds. No worker starts from the request alone. |
| Current-project export | `export current capcut project as NAME.mp4 [in videos\|in documents]`, with the documented English/Tanglish aliases | The filename is spoken, Videos is the default, and the full resolved destination appears in a separate review. An explicit export without a filename must request one locally. |
| Export destination and approval | A fresh basename under the existing Videos/Documents known folder, followed by the same one-use spoken approval mechanism | No save picker is part of this voice route. Revalidate the canonical path, full parent ancestry and original editor before native export. Import remains a separate UI flow. |
| Calculation note | Final Live/local recognition prepares a reviewed Calculator action. The card shows the expression, Documents path and current six-digit code | Say `approve action` or `decline action` with that exact code within 90 seconds. Only the current final microphone turn can answer it. Keep physical speech acceptance separate from the synthetic routing tests. |
| Spoken cancellation | Existing Live remains active for `stop CapCut` and `emergency stop`; configured local continuous listening can rearm | Verify cancellation with real speech while the task is running. This feature does not enable microphone permission or continuous listening. |

The explicit spoken CapCut request requires its review even in automatic or
full-control modes. Preserve the owner's selected mode. Other actionable speech
must be refused while a CapCut review or task is active. If the observed voice
route needs a manual picker or approval click, retain the evidence and mark
that run **PARTIAL — manual action required**, rather than calling it voice-only.

The original process/window identity is bound internally, not displayed as a
project-content fingerprint. Confirm the intended project is visibly open at
request, approval and completion. Changing projects inside the same editor is
not detected as a different window; decline and repeat the request if that
happens during review.

## 1. CapCut trim and preview

Prepare a disposable ten-second MP4 fixture with a visibly changing frame pattern
and a known audio track, using already-installed tools. Record its SHA-256,
duration, frame rate and audio/video streams. Creating the fixture is setup, not
evidence of voice operation. Open only a separate CapCut test project containing
that fixture; do not use the user's existing timeline.

With authorized live speech available, say:

> Jarvis M, capcut visual trim this test clip to five seconds, preview it, then pause.

Capture the raw Heard text and the exact goal/sharing review. Confirm that no
native input or image-sharing task starts before approval. Speak `approve
action` followed by the six digits on the current card; record the actual
recognized approval and every action receipt. Check that the timeline is five
seconds and playback ends paused. A model's visual-review message is evidence
of its observation, not proof of a saved MP4. Keep any typed fallback in a
separately labeled component run.

The visual editor deliberately excludes file dialogs and export. Use the
separate current-project export route for the next stage; do not ask the visual
model to click around that boundary.

## 2. Export and verify the actual file

Choose a fresh filename before the run. The following is an example; if it
already exists in Videos, substitute a new safe basename before speaking:

> Export current CapCut project as CapCut Voice Test One dot mp4 in videos.

Require a new review showing the full canonical Videos path and the exact
basename `CapCut Voice Test One.mp4`. There must be no save picker and no export
before approval. Confirm the same intended project remains visibly open and
speak the new card's `approve action` code. The earlier visual code must not
approve this export. Record any required manual interaction as partial
acceptance. Repeat the path-selection check with a different fresh basename
and `in documents`; do not overwrite the first run.

Run a separate **long-review boundary check** with another fresh, accepted long
filename and the actual supported window size/display scaling. This check is
also **NOT RUN** until recorded on Windows:

1. Compare the full recognized filename and canonical path with the review.
   Long text, including a basename without spaces, must wrap without losing
   characters. Inspect the beginning, middle and `.mp4` ending across pages.
2. Speak `review down` and `review up` through the current final voice input.
   Only the pending JARVIS details should scroll. The code and Approve/Decline
   buttons must remain visible; no native CapCut input or export may occur.
3. Confirm that paging preserves the exact action, destination and code. Keep
   paging near the original 90-second deadline, then verify expiry still occurs
   from initial review creation and the old code cannot approve afterward.
   Use a fresh request for the subsequent happy-path export.

Observe the separate export operation through completion. Record the actual
output path, final size, modification time and SHA-256. Confirm that no existing
file was overwritten. The current-project route does not receive an expected
duration from the visual model, so independently compare the exported result
with the five-second fixture goal.

Using the already-installed FFmpeg tools, set the variable to the **actual newly
approved test output**, then inspect and decode it. The placeholder below must
be replaced; it is not a path to create or overwrite.

```cmd
set "JARVIS_ACCEPTANCE_OUTPUT=C:\actual-known-folder\new-reviewed-output.mp4"
ffprobe -v error -show_entries format=duration,size:stream=codec_type,width,height -of json "%JARVIS_ACCEPTANCE_OUTPUT%"
ffmpeg -v error -xerror -err_detect explode -i "%JARVIS_ACCEPTANCE_OUTPUT%" -map 0:v -map 0:a? -f null NUL
```

Require a successful full decode, a video stream with nonzero dimensions, the
fixture's expected audio stream, and the observed five-second duration. Record
the exact measured duration and declared tolerance; for the proposed 30 fps test
fixture, use at most 0.1 seconds to allow encoding/frame rounding. Inspect the
decoded/played content to establish that it is the edited fixture. Do not claim
the correct content from metadata alone. Defer audible playback if the owner is
asleep and it is not already authorized.

The regression tests exercise truncated faststart MP4s whose headers still claim
the full duration. On Windows, retain evidence that incomplete/corrupt output is
not offered as a successful playable export. Do not corrupt the owner's file:
use a separate copy of the generated fixture for any negative test.

## 3. Spoken calculation to a saved Tamil note

Choose a new basename that does not already exist in Windows Documents. The
implemented grammar accepts this exact shape; substitute a fresh allowed name:

> Jarvis, 17 times 23 calculate panni, result-a Kanakku20261130a.txt-la save pannu

Record the microphone Heard text before any correction. The reviewed approval
must show `17 * 23` and the full destination under Windows Documents. Check that
no action occurs before the required approval. On the candidate containing
[spoken action approval](VOICE_ACTION_APPROVAL.md), say `approve action`
followed by the six digits on the current card. The exact code is consumed once
and expires after 90 seconds. Record the actual heard phrase and approval
method; clicking the existing button alone does not pass spoken acceptance.

After the authorized action runs, require all of the following:

1. The intended Calculator window displays **391** and JARVIS reads that display.
2. A blank Notepad editor receives exactly **`விடை 391`** and JARVIS verifies its
   contents. Input dispatch alone is not success.
3. The new UTF-8 file contains exactly **`விடை 391`** when independently read back.
4. The result identifies the saved file. The remaining open Notepad tab is a
   separate draft; do not infer its save state from the exported text file.

A generated/recorded voice sample or directly injected transcript establishes
only that test's input path. Real owner Tamil/Tanglish microphone accuracy and
audible speech still require their own observations.

## 4. Refusal, cancellation and recovery checks

Use disposable inputs and preserve each result. Separate these controlled
failure checks from the hands-free happy-path record.

| Check | Required observed result |
| --- | --- |
| Say `decline action` with the current code | The review ends without CapCut input/export or calculation-note writes. |
| Say “yes”, a wrong code, the previous task's code, or an already consumed code | No action starts. A code cannot migrate from visual editing to export or from one action to another. |
| Wait past 90 seconds, then speak the old code | The expired review cannot execute. A repeated request produces a fresh review. |
| Page an overflowing pending review with `review down` / `review up` | Full long details remain readable, code/buttons stay visible, and only JARVIS details scroll. The action/code and original 90-second expiry remain unchanged. |
| With Windows awake and JARVIS in opt-in hidden standby, say “Hi Jarvis” or “Hey Jarvis,” request a Calculator or CapCut review, then wait 20–30 seconds before speaking the code | JARVIS brings the review into view without replacing the microphone/Live session, starting another listener, changing the original 90-second deadline or interrupting an approved CapCut edit/export. A settled session can return to local-only standby. This does not test Windows hardware wake. |
| Unplug the selected headset while a disposable review is queued (authorized on-site tester only), then reconnect it | The old review cannot execute, no input falls back to a different device, and Live does not schedule a network reconnect for the hardware event. After explicitly unmuting on the available device, verify both local wake/offline recognition and Live use that same selection. |
| Independently test interruption of Internet access on an authorized connected test setup without changing devices | The old code fails, offline voice can use the same selected device when configured, and a fresh connection/review works without reusing the old session. Do not disconnect a connection required for remote access. |
| Quote/negate a command, ask a question, or place the wake phrase inside another sentence | No embedded CapCut action is extracted from the raw final speech. A model reply or partial transcript cannot prepare or approve a review. |
| Request another actionable task while CapCut is pending or running | The competing speech is refused. It does not replace the CapCut review/worker, create another code or queue a later action. |
| A different task obtains the worker slot during review | CapCut reports busy and preserves that task without native dispatch. Exercise with a controlled harness if the normal UI cannot create this race. |
| Revoke/mute microphone, disable CapCut/PC control, or revoke mouse/keyboard permission before dispatch or during work | No further authorized native input occurs; the review/work is invalidated. Re-enable only the previously authorized setting and require a new request. |
| Change conversation, disconnect/reconnect Live or deliver a decision from a retired local recognizer | The stale origin cannot approve the action; connection recovery does not restore an invalidated code. Ordinary configured local rearm remains supported. |
| Close/reopen the editor, replace its window, or switch to another CapCut editor before approval | The original process/window binding is refused. No action reaches the replacement editor. |
| After capture, CapCut loses focus, moves, is covered or presents a blocking dialog before input | Input using the stale capture is refused and no input reaches another app. |
| Replace the reviewed export parent or an ancestor with a different regular directory at the same pathname | The stored full ancestry identity fails at dispatch/worker/native checks; a fresh review is required. Use only an isolated disposable folder fixture as described below. |
| Redirect the reviewed export parent through a symlink/junction | Resolution/checkpoint fails without writing through the redirected path. Never alter the owner's real known folders for this test. |
| Create a file at the reviewed destination before export dispatch or its final native export click | Existing bytes are preserved and export is refused. Use only the fresh disposable test output chosen for this case. |
| Say `stop CapCut` while a review is pending or a worker is running | Only that CapCut review/worker is cancelled; observe the stop transcript and wait for cancellation to settle. |
| Say `emergency stop` while a provider response, native export or media verification is pending | Global stop is applied, no stale success appears, and later replies cannot resume it. |
| Deliver a delayed progress/completion/finished signal after cancellation, permission loss or worker replacement | No false completion appears and the old callback does not clear or replace the current worker. Label injected-signal checks as component tests. |
| Exactly twelve visual actions | A final observation can verify action twelve; a thirteenth input is refused. |
| Export file is partial, corrupt or changes while being checked | No completed/playable result is reported for that version of the file. A retry or cancellation remains visible. |
| The calculation filename already exists | Existing content is preserved and a fresh filename is requested. |
| Restart with an interrupted task | The task remains interrupted/cancelled and is not replayed without a fresh approval. |

Use an already authorized isolated Windows test setup for folder/ancestor
replacement. If one is unavailable, use the existing temporary-folder
regressions and mark the physical folder mutation check **BLOCKED**. Do not
rename, replace or link the owner's actual Videos, Documents or profile
directories to force a pass. Record the complete parent identity before and
after controlled mutation. A file growing during a legitimate export must not
be mistaken for a parent-identity change.

For Emergency Stop, the source also recognizes `/stop`, `emergency stop pannu`
and `அவசர நிறுத்தம்`. Verify real speech reaches the stop handler while the
task runs. The voice-reviewed path keeps an existing Live session available;
configured local continuous listening may rearm without enabling a new
listener. Test those modes separately. A successful visible-button/typed stop
is a safety component pass, not a spoken-stop pass. Preserve partial output
after interruption and choose a fresh filename for the retry; cancellation does
not imply that native editing or encoding was undone.

Do not disconnect the owner's actual network during an unattended remote test.
Record real internet-loss/recovery and physical device unplug/replug as pending
when a controlled, authorized setup is unavailable.

## Source/CI evidence and physical result record

For each automated run, separately record the exact source commit, runner OS,
test command, passed/skipped counts, reasons for skips, CMD smoke outcome and
source-manifest result, with log links. Do not infer a new candidate's results
from a previous commit.

Use PASS, FAIL, PARTIAL or BLOCKED only after execution, with an evidence path or
link for each outcome. The physical entries below intentionally start **NOT RUN**.

| Item | Current status | Evidence needed |
| --- | --- | --- |
| Exact reviewed source and owner-PC Windows CMD smoke | NOT RUN | Commit, environment, command and exit status |
| Physical CapCut trim and pause | NOT RUN | Heard text, approval method, receipts, timeline state |
| Current-project export and full file verification | NOT RUN | Output hash, probe/decode results, content check |
| Voice-only export route, named path and one-use approval | NOT RUN | Raw speech, exact visible path/code, no manual picker/approval |
| Long filename review and voice paging | NOT RUN | Complete path across pages, fixed code/buttons, no native input and original 90-second expiry |
| Spoken calculation and Tamil file readback | NOT RUN | Heard text, approval, Calculator/Notepad/file evidence |
| Spoken interruption/Emergency Stop | NOT RUN | Active task state, stop transcript, absence of later input |
| Wrong/declined/stale code and competing speech | NOT RUN | Each review state, final recognized phrase and absence of dispatch |
| Permission, window and controlled folder changes | NOT RUN | Before/after identity, refusal/cancellation; blocker for unavailable isolated setup |
| Late-result refusal and restart cases | NOT RUN | Each scenario and observed worker/task outcome; component runs labeled |
| Hidden wake, delayed spoken approval and local-only idle standby | NOT RUN | Real wake phrases and timestamps; reviews at 20–30 seconds and past 90 seconds, with no manual input |
| Independent headset and Internet recovery | NOT RUN | Selected endpoint, device/reconnect status, old-code refusal and fresh-session pass; record each independently |
| Approximately one hour of wake / chat / idle / task cycles followed by restart | NOT RUN | Start/end time, number of cycles, hangs or spurious wakes, persisted settings, no stale review replay |
| Owner-confirmed microphone and audible speech | NOT RUN | Owner/device observation, with consent context |

Return the tested commit, outcomes, failures, remaining blockers and exact saved
test artifacts. Do not mark Windows acceptance complete from Linux tests or from
the historical PR description. Any main-branch merge remains a separate owner
decision after review of concrete results.
