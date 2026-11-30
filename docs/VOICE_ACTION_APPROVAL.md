# Spoken approval for Calculator and bounded CapCut tasks

JARVIS can accept a spoken decision for an explicitly supported action displayed
in its existing Chat approval card. Calculator tasks include the supported
calculation-note flow: read the actual Calculator result, insert `விடை` and that
result into an empty Notepad editor, and save a new UTF-8 text file in Documents.
CapCut supports a bounded visual edit or export of the current project to a
fresh named MP4 in Videos or Documents, with a separate review for each action.

The eligibility list is limited to those action types. It does not approve
generic CapCut launch/control, source imports, arbitrary app control, missions,
browser work, standalone Notepad typing or software installation. See
[CapCut voice workflow](CAPCUT_VOICE_WORKFLOW.md) for its exact grammar and limits.

**Physical Windows, microphone, speaker and CapCut export acceptance: NOT RUN
for the CapCut extension.** Synthetic voice and CI evidence are separate from a
real PC run. No Windows/dot dispatch is claimed by this document.

## Use the current review code

Keep the microphone permission enabled and use an already active Live Voice
or local listening session. For example, say:

> Jarvis, 17 times 23 calculate panni, ‘விடை’ன்னு போட்டு result-a Kanakku.txt-la save pannu

The review brings the JARVIS window into view without restarting its current
microphone session. The Chat card shows the expression, the destination, and a
six-digit action code. Check that review, then speak the code **on that card**. If its example
code were `427619`, either of these would approve it:

- `Jarvis approve action 427619`
- `approve action four two seven six one nine`

To refuse it, say `decline action 427619`. Individual English or Tamil digit
words and six separately spoken digits are supported. The narrow aliases
`approve pannu action`, `decline pannu action`, `அனுமதி action`, and
`நிராகரி action` are also accepted. Ordinary agreement such as “yes” or “okay”
does not approve anything.

The code expires after **90 seconds**. Expiry declines the pending review.
Repeat the action request to obtain a fresh review. A consumed code
cannot be reused, and an old code cannot approve a later action.

An explicit spoken calculation or supported CapCut action always waits for this
review, including in automatic/full-control approval modes. That preference is
not changed. Existing typed-action approval behavior is preserved. A code is
prepared only while microphone permission is already enabled and the
microphone is not muted; this feature never grants microphone permission.

The action and code are shown visually. JARVIS does not read the acceptance
phrase into its microphone. This is voice input with a visible review, not an
eyes-free approval flow. A completed Talk-once recognition can prepare or
answer a review, but this change does not turn on continuous listening. Use
an already enabled Live or local continuous listening session for successive
utterances without another Talk-once interaction. CapCut keeps that existing
Live session available for `stop CapCut` or `emergency stop`, and retains
configured local continuous rearm. It does not enable an unconfigured listener.

## Read a long review by voice

Long details are plain text and wrap inside a bounded scrolling area. The full
goal or destination remains available, including an unbroken long filename.
For the current pending spoken review, say exactly `review down` or `review up`
through its trusted final local/Live input. The action code and Approve/Decline
buttons stay visible while the details scroll.

These phrases page only the JARVIS review, never CapCut or another app. They do
not approve, change the pending action or reset its original 90-second expiry.
If the review expires, repeat the action request; paging cannot revive it.

## CapCut reviews

With the intended project already open in one CapCut editor, say:

> Jarvis M, capcut visual trim this test clip to five seconds, preview it, then pause.

The card describes the exact goal, sharing the visible CapCut client area with
Gemini, and the bounded edit. Review it and answer with the current action code.
After completion, export through a new reviewed request with a fresh filename:

> export current capcut project as CapCut Voice Test One dot mp4 in videos

The export card shows the full canonical path. Videos is the default;
`in documents` selects Documents. Safe filename spaces and case are preserved,
and one terminal `dot mp4` becomes `.mp4`. Existing output files are refused.
An explicit export without a filename gets local guidance, not a save picker.
Importing media remains a separate UI flow.

The review binds the original CapCut window internally. It does not fingerprint
project contents; confirm that the intended project is visibly open and do not
switch projects while approval is pending. Other actionable speech is refused
while a CapCut review or worker is active. Finish, decline or stop it first.

## What is bound to the decision

The in-memory review holds the exact pending action object, its content
fingerprint, its conversation, its approval-policy ticket, the microphone
permission revision, and the current voice origin. The visible card must
still show that same review. A matching code is consumed before calling the
existing `finish_chat_launch` and approval gateway.

For CapCut, the action digest also includes the original editor's process ID and
window handle. An export additionally binds the full canonical destination and
the identity of every regular directory in its parent ancestry. Before dispatch,
the destination is resolved again and must still be fresh. Parent identity is
checked at worker entry and native checkpoints without treating the expected
output's creation/growth as a parent change. A replacement folder at the same
pathname or a link/junction redirect requires a fresh review.

Only a final result from the current local recognizer, or a completed user
turn from the current Live socket, may supply a spoken decision. Partial Live
transcripts, assistant replies, ordinary worker results, and unbound signal
emissions cannot grant approval. The code is an action reference; it is not
speaker identity authentication.

Emergency Stop, review completion, microphone revocation or mute,
conversation changes, and voice disconnection invalidate the applicable
review. Reconnecting, unmuting, or resuming does not restore an old code.
Pending codes are never persisted or restored after restart. Existing
Approve and Decline controls continue to use the same gateway. CapCut also
rechecks PC control, plugin and mouse/keyboard permissions during work, and
refuses late success from a cancelled, invalidated or replaced worker.

The calculation execution remains unchanged: the target foreground window
must be verified; the result must be read from Calculator; the Notepad
insertion must be verified; saving uses a new filename and reads the written
bytes back. A decline, unverified insertion, existing destination file, or
cancellation must not be reported as a successfully saved note. For CapCut,
visual completion requires a final observation; MP4 completion requires a full
decode and a stable file across verification. The expected five-second content
and audio still need the independent Windows acceptance checks.

## Automated coverage

Focused tests cover strict phrase parsing, the full final-transcript → review
card → matching decision → gateway → verified-file flow with native actions
substituted, both local and Live final input, explicit review in automatic
mode, refusal, expiry, replay, revoked permissions, conversation and action
replacement, retired recognizers, reconnected sockets, partial transcripts,
and model/worker output that resembles an approval. The CapCut extension adds
whole-command parsing, current-project path selection, complete parent identity,
reviewed native window binding, permitted cancellation while Live remains
active, and competing-action/late-result refusal.

From an existing prepared source environment:

```bat
python -m pytest -q tests\test_voice_approval_parser.py tests\test_voice_action_approval.py tests\test_voice_approval_lifecycle.py
python -m pytest -q tests\test_capcut_voice_commands.py tests\test_capcut_voice_approval.py tests\test_capcut_voice_lifecycle.py tests\test_capcut_export_binding.py
python -m pytest -q tests\test_voice_tasks.py tests\test_conversation_requests.py tests\test_desktop_tasks.py tests\test_live_voice.py tests\test_voice_panel.py tests\test_voice.py
```

These checks use synthetic voice and Windows boundaries. They do not prove
physical speech recognition, speaker behavior, or native Windows acceptance.

## Physical Windows acceptance — NOT RUN for this change

Use the existing Windows CMD source workflow and a disposable new filename.
Do not change approval mode to make a test pass.

1. With the microphone already allowed, speak the calculation-note request.
   Confirm that the card shows `17 * 23` and the intended Documents path,
   and that no app input or file write occurs before approval.
2. Say “yes” and an incorrect code. Confirm that neither executes the task.
3. Say the displayed `approve action` code. Check Calculator displays `391`,
   Notepad contains `விடை 391`, and the saved UTF-8 file has those exact bytes.
4. Repeat the consumed code and confirm no second execution.
5. Repeat with a fresh request and an explicit decline, an expired review,
   Emergency Stop, mute/revoke, a changed conversation, and a disconnected
   Live session. Confirm that the old code cannot execute after recovery.
6. Repeat with an existing destination and with Notepad readback unavailable.
   Confirm that JARVIS reports the failed verification and preserves the
   existing file.

Record the exact source commit, the final recognized phrases, the visible
review, and the verified output. Classify a manually assisted run separately
from a run completed using speech alone. Use the
[CapCut and calculation-note Windows checklist](CAPCUT_WINDOWS_ACCEPTANCE.md)
for the full trim, current-project export, wrong/declined/stale code,
permission/window/folder change, cancellation and late-result cases. Keep
Windows CMD as the launch route; this acceptance work does not install
software, build an EXE/APK or merge to main.
