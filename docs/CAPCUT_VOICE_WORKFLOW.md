# CapCut editing and current-project export by voice

JARVIS M can prepare a visible CapCut action review from final speech in an
already enabled Live Voice or local listening session. The current card's
one-use spoken code approves that exact action. Visual editing and exporting
are separate requests, each with its own review.

**Physical Windows, microphone, speaker and CapCut export acceptance: NOT RUN
for this change.** Synthetic routing tests, filesystem tests and source CI are
separate evidence. This document does not report a dispatch to a Windows PC or
to a remote “dot” agent. Use [the Windows acceptance handoff](CAPCUT_WINDOWS_ACCEPTANCE.md)
to record a real run against the exact reviewed source.

## Start with the existing setup

Use Windows CMD and the already prepared source environment:

```cmd
call START_JARVIS_M.cmd --dev-data
```

The development profile needs its own already approved provider and device
settings. Do not silently switch profiles to bypass a missing setting. This
workflow does not run setup, install software, produce an EXE/APK, or merge to
main. Missing CapCut, runtime dependencies, FFmpeg/ffprobe or authorized settings
are blockers to record.

Open one CapCut editor window with the intended disposable test project already
loaded. Enable the required settings through the existing permission controls
only when authorized: CapCut, PC control, mouse/keyboard and microphone access.
Visual editing also requires the configured Gemini provider and approval to
share the visible CapCut client area and editing goal. This feature does not
enable microphone permission or continuous listening for you.

A spoken review brings the JARVIS window into view if it is hidden or minimized,
while preserving the current recognition session. It does not start a new
listener or reconnect Live Voice.

## Supported requests

Keywords are case-insensitive. An optional leading address may be `Jarvis`,
`Hey Jarvis`, `Jarvis M`, `Hey Jarvis M`, `ஜார்விஸ்` or `ஜார்விஸ் எம்`.
Commands inside a quotation, a negated statement or an embedded wake phrase are
not extracted into an action. Malformed explicit requests receive local guidance.

| Purpose | Example |
| --- | --- |
| Edit the open timeline | `Jarvis M, capcut visual trim this test clip to five seconds, preview it, then pause.` |
| Tanglish visual prefix | `capcut-la trim to five seconds and preview` |
| Existing slash prefix | `/capcut trim the current clip to five seconds` |
| Export to Videos, the default | `export current capcut project as Sunday clip.mp4` |
| Spoken extension and explicit folder | `Hey Jarvis, export current capcut project as Sunday clip dot mp4 in videos` |
| Export to Documents | `save open capcut export as Sunday clip.mp4 in documents` |
| Narrow Tanglish export alias | `capcut-la current project-a Sunday clip.mp4-nu export pannu documents-la` |

For the Tanglish export alias, omit the final folder to use Videos, or say
`videos-la` or `documents-la`. The English forms accept only `in videos` or
`in documents`. A visual goal may contain normal editing conjunctions such as
“trim and preview”; file, import/export, shell and external app operations do
not belong in that goal.

An export requires an explicit fresh MP4 basename. Names can contain letters,
numbers, spaces, dots, underscores and hyphens, including Tamil letters.
Filename case is retained. A single terminal `dot mp4` becomes `.mp4`; for
example, `Sunday Clip dot mp4` becomes `Sunday Clip.mp4`. Inspect the **full
resolved path** on the card before approving.

Paths, traversal, Windows reserved names, hidden basenames and compound export
requests are refused. Existing files, directories and destination links are not
overwritten. Videos and Documents must be existing regular Windows known
folders; the request does not create folders or fall back to a different one.
An explicit CapCut export without a filename asks for the supported phrase
instead of opening a save picker.

Voice export uses the project currently open in the reviewed CapCut window.
It does not import source media. Preparing/importing a clip remains a separate
existing UI flow; a manually prepared project must be recorded as test setup.

## Review, approve and stop

The Chat card shows the exact editing goal and image-sharing scope, or the
current-project export and full MP4 destination. Check the intended project in
CapCut as well. The adapter binds the editor window, but it does not fingerprint
the project or timeline contents. If the project changes while the card is
pending, decline that review and request a fresh one.

Long goals and paths wrap in the review's plain-text details area, including
long filenames without spaces. If the details overflow, say the exact phrase
`review down` or `review up` from the current trusted voice session. Repeat as
needed to inspect the full path before deciding. Only the current pending
spoken review can be paged; these phrases scroll JARVIS's details, never the
native CapCut window. The action code and Approve/Decline buttons remain
visible outside the scrolling area.

Paging does not approve, change the reviewed action or extend its lifetime.
The original **90-second** expiry continues from when the card was prepared.
If it expires before you finish reading, repeat the request for a fresh review.

The card displays a six-digit code. Say `approve action` followed by **the six
digits on the current card**, or `decline action` followed by that same code.
Individual English or Tamil digit words are also supported; see
[spoken action approval](VOICE_ACTION_APPROVAL.md). “Yes” and “okay” do not
approve the action. A wrong, consumed, stale or expired code cannot start it.

Each code expires after **90 seconds** and is consumed before the existing
approval gateway starts the worker. Explicit spoken CapCut requests still need
this review in automatic/full-control approval modes. The feature does not
change those preferences or speak the approval phrase into its own microphone.
This is voice input with a visible review, not an eyes-free workflow.

An existing Live Voice session remains available while a voice-reviewed CapCut
task runs. Configured local continuous listening can rearm using its existing
settings. Talk once does not become continuous listening. During a pending
review or running task, other actionable speech is refused; finish, decline or
stop the CapCut task before requesting another action.

- `stop CapCut` cancels the current CapCut review or requests interruption of its
  worker.
- `emergency stop` uses the existing global Emergency Stop behavior.

Wait for cancellation to settle before retrying. Check CapCut and any partial
output, preserve the diagnostic evidence, and use a fresh filename. Cancellation
does not promise to undo edits or erase a partially written file. Late progress
or completion from a cancelled or replaced worker cannot become a new success.

## Design and binding

| Stage | Required invariant |
| --- | --- |
| Final speech | A final result belongs to the current local recognizer, or a completed user turn belongs to the current Live socket. Raw model replies, partial transcripts and ordinary worker output provide no approval authority. |
| Visible review | The exact goal/sharing scope or full export path is reviewed. The action digest also binds the original CapCut editor and, for export, its canonical output ancestry. No native action starts merely from parsing the request. |
| One-use decision | The current six-digit code, action object, digest, visible card, conversation, policy ticket, microphone permission revision and voice origin must still match within 90 seconds. |
| Guarded worker | The existing CapCut worker rechecks cancellation and permissions. Export re-resolves the fresh output before dispatch and checks the reviewed parent identity at native checkpoints. Native input stays bound to the reviewed editor. |
| Observed result | Visual completion requires a final observation after the bounded actions. Export completion requires verified MP4 metadata, successful full media decoding and a stable file identity across verification. Cancelled or stale results are refused. |

The native binding is the original `(process_id, editor_handle)` pair, not a
snapshot of project contents. Export's action digest includes the canonical
path, the complete regular-parent ancestry identity and that editor pair.
Parent ancestry records each directory's path, device, inode and mode. It is
compared at dispatch, worker entry and later checkpoints, so replacement of a
regular folder at the same pathname is detected as well as symlink/junction
redirection. The ancestry helper does not reject the output file simply because
CapCut has begun writing it.

Mic revocation/mute, a changed conversation or voice connection, lost PC/input
permissions, disabled CapCut, cancellation and replacement of the reviewed
target invalidate the relevant work. Recovery requires a new review; it does
not restore an old code. Codes are not persisted across restart.

The current-project export has no independent expected timeline duration or
audio specification from the visual model. Full decode establishes a playable
file, while the physical acceptance run must separately establish the intended
five-second content and expected audio. A model's “done” message alone proves
neither the saved file nor its intended content.

## Automated evidence and remaining acceptance

The source tests cover parser boundaries and real temporary paths, trusted final
speech through the shared approval card, current worker ownership and
cancellation, native window binding with substituted Windows calls, and media
verification using generated/corrupt fixtures. Run these only in the existing
prepared environment:

```cmd
.venv\Scripts\python.exe -m pytest -q tests\test_capcut_voice_commands.py tests\test_capcut_voice_approval.py tests\test_capcut_voice_lifecycle.py tests\test_capcut_export_binding.py
.venv\Scripts\python.exe -m pytest -q tests\test_capcut_visual.py tests\test_capcut_visual_completion.py tests\test_capcut_visual_guards.py tests\test_capcut_export_verification.py tests\test_voice_approval_parser.py tests\test_voice_action_approval.py tests\test_voice_approval_lifecycle.py
```

Record the tested commit, command, counts, skips and logs separately from
physical evidence. A source CI pass or injected transcript does not establish
real Tamil/Tanglish microphone recognition, speaker output, a native CapCut
edit/export, or a voice-only end-to-end run. Those checks remain **NOT RUN**
until the [Windows handoff](CAPCUT_WINDOWS_ACCEPTANCE.md) is executed and recorded.
