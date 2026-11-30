# Windows acceptance handoff: CapCut and a spoken calculation note

Prepared on 30 November 2026 (Europe/Paris) for a Windows-connected test agent.

**Physical execution status: NOT RUN for these review changes.** The source
review environment provided a Linux desktop and no Windows executor. This
document is an execution handoff, not evidence that a PC test ran.

Use the existing JARVIS-AI repository and the reviewed source for
[PR #135](https://github.com/mihran94/JARVIS-AI/pull/135), together with its
subsequent review fixes. Record the exact tested commit. The earlier PR records
a ten-to-five-second trim and preview/pause; it explicitly does not record an
export test. This handoff closes that remaining acceptance gap.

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
.venv\Scripts\python.exe -m pytest -q tests\test_capcut_visual.py tests\test_capcut_visual_completion.py tests\test_capcut_visual_guards.py tests\test_capcut_export_verification.py tests\test_desktop_tasks.py tests\test_voice_tasks.py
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
| Visual edit | `capcut visual <goal>`, `capcut-la <goal>` and `/capcut <goal>` in `Window.route_interface_command`; Gemini Live transcripts reach that method | Observe the actual Heard text and whether the local review starts. A typed command proves only text routing. |
| Visual approval | `Window.start_capcut_visual` calls the existing `self.confirm` dialog | No dedicated spoken approval route was found in the inspected command handlers. Do not invent an `approve` command or click the dialog and label the run voice-only. |
| Current-project export | `export current capcut project` or `save open capcut export` through `route_video_brief`/`route_task` | The one-shot/typed path exists. Gemini Live's completed-turn handler does not call `route_task`; its spoken export routing needs a real check. |
| Export destination and approval | `QFileDialog.getSaveFileName`, then `self.confirm` | A manual file selection or confirmation makes this stage a component test. Record a missing spoken path/approval as a voice-only blocker. |
| Calculation note | Final Live/local recognition prepares a reviewed Calculator action. The card shows the expression, Documents path and current six-digit code | Say `approve action` or `decline action` with that exact code within 90 seconds. Only the current final microphone turn can answer it. Keep physical speech acceptance separate from the synthetic routing tests. |

Do not enable automatic/full-control mode as a substitute for implementing and
testing the requested voice approval. If a voice-only stage stops at a dialog,
retain the evidence and report **PARTIAL — voice approval/path selection missing**.

## 1. CapCut trim and preview

Prepare a disposable ten-second MP4 fixture with a visibly changing frame pattern
and a known audio track, using already-installed tools. Record its SHA-256,
duration, frame rate and audio/video streams. Creating the fixture is setup, not
evidence of voice operation. Open only a separate CapCut test project containing
that fixture; do not use the user's existing timeline.

With authorized live speech available, say this complete command without an
additional leading name, because the visual prefix matcher is exact:

> CapCut visual trim this test clip to five seconds, preview it, then pause.

Capture the Heard text, the proposed goal/sharing review, the interaction used for
approval, every action receipt, and the final CapCut timecode/playback state.
Check that the timeline is five seconds and playback ends paused. A model's
visual-review message is evidence of its observation, not proof of a saved MP4.
If the spoken route cannot reach approval, use the exact typed command only in
a separately labeled component run.

The visual editor deliberately excludes file dialogs and export. Use the
separate current-project export route for the next stage; do not ask the visual
model to click around that boundary.

## 2. Export and verify the actual file

Attempt the exact supported request:

> Export current CapCut project.

Record whether the chosen speech mode reaches the local export UI. Review a new,
absolute `.mp4` path inside the disposable test folder. If choosing that path or
approving it needs manual UI operation, mark the export as a component test and
the end-to-end voice requirement as partial.

Observe the separate export operation through completion. Record the actual
output path, final size, modification time and SHA-256. Confirm that no existing
file was overwritten. The current-project route does not receive an expected
duration from the visual model, so independently compare the exported result
with the five-second fixture goal.

Using the already-installed FFmpeg tools, set the variable to the **actual newly
approved test output**, then inspect and decode it. The placeholder below must
be replaced; it is not a path to create or overwrite.

```cmd
set "JARVIS_ACCEPTANCE_OUTPUT=C:\actual-test-folder\new-reviewed-output.mp4"
ffprobe -v error -show_entries format=duration,size:stream=codec_type,width,height -of json "%JARVIS_ACCEPTANCE_OUTPUT%"
ffmpeg -v error -xerror -err_detect explode -i "%JARVIS_ACCEPTANCE_OUTPUT%" -map 0:v:0 -map 0:a? -f null NUL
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
[spoken Calculator approval](VOICE_ACTION_APPROVAL.md), say `approve action`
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
| Decline initial review | No CapCut input/export or calculation-note write occurs. |
| Another task starts while visual approval is open | CapCut reports busy; it preserves the other worker and does not activate/replace it. |
| Revoke the relevant mouse/keyboard permission before native dispatch | No corresponding input reaches CapCut. Run only in an authorized test configuration; restore its prior value afterward. |
| CapCut loses focus, moves, is covered or presents a blocking dialog | The stale target is refused and no input reaches another app. |
| Emergency Stop while provider response/export verification is pending | Task becomes cancelled, no stale success appears, and later replies cannot resume it. |
| Exactly twelve visual actions | A final observation can verify action twelve; a thirteenth input is refused. |
| Export file is partial, corrupt or changes while being checked | No completed/playable result is reported for that version of the file. A retry or cancellation remains visible. |
| The calculation filename already exists | Existing content is preserved and a fresh filename is requested. |
| Restart with an interrupted task | The task remains interrupted/cancelled and is not replayed without a fresh approval. |

For Emergency Stop, the source recognizes `/stop`, `emergency stop`,
`emergency stop pannu` and `அவசர நிறுத்தம்` in its command handler. Verify the
actual speech route instead of assuming that a recognized transcript reaches it
while another task runs. Starting a visual edit stops an active Gemini Live
session in the current implementation; record whether a working voice stop path
remains. A successful visible-button/typed stop is a safety component pass, not
a spoken-stop pass.

Do not disconnect the owner's actual network during an unattended remote test.
Record real internet-loss/recovery and physical device unplug/replug as pending
when a controlled, authorized setup is unavailable.

## Result record to return

Use PASS, FAIL, PARTIAL or BLOCKED only after execution, with an evidence path or
link for each outcome. All entries below intentionally start **NOT RUN**.

| Item | Current status | Evidence needed |
| --- | --- | --- |
| Exact source commit and clean Windows CMD smoke | NOT RUN | Commit, environment, command and exit status |
| Focused automated regressions on Windows | NOT RUN | Test command, counts, skip reasons, log |
| Physical CapCut trim and pause | NOT RUN | Heard text, approval method, receipts, timeline state |
| Current-project export and full file verification | NOT RUN | Output hash, probe/decode results, content check |
| Voice-only export route, path and approval | NOT RUN | Actual speech-to-UI transitions; blocker if manual step needed |
| Spoken calculation and Tamil file readback | NOT RUN | Heard text, approval, Calculator/Notepad/file evidence |
| Spoken interruption/Emergency Stop | NOT RUN | Active task state, stop transcript, absence of later input |
| Controlled failure/restart cases | NOT RUN | Each scenario and observed refusal/cancellation |
| Owner-confirmed microphone and audible speech | NOT RUN | Owner/device observation, with consent context |

Return the tested commit, outcomes, failures, remaining blockers and exact saved
test artifacts. Do not mark Windows acceptance complete from Linux tests or from
the historical PR description. Any main-branch merge remains a separate owner
decision after review of concrete results.
