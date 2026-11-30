# Spoken approval for Calculator tasks

JARVIS can accept a spoken decision for the exact Calculator action displayed
in its existing Chat approval card. This includes the supported calculation
note flow: read the actual Calculator result, insert `விடை` and that result into
an empty Notepad editor, and save a new UTF-8 text file in Documents.

This feature does not approve arbitrary app control, missions, browser work,
standalone Notepad typing, CapCut work, or software installation.

## Use the current review code

Keep the microphone permission enabled and use an already active Live Voice
or local listening session. For example, say:

> Jarvis, 17 times 23 calculate panni, ‘விடை’ன்னு போட்டு result-a Kanakku.txt-la save pannu

The Chat card shows the expression, the destination, and a six-digit action
code. Check that review, then speak the code **on that card**. If its example
code were `427619`, either of these would approve it:

- `Jarvis approve action 427619`
- `approve action four two seven six one nine`

To refuse it, say `decline action 427619`. Individual English or Tamil digit
words and six separately spoken digits are supported. The narrow aliases
`approve pannu action`, `decline pannu action`, `அனுமதி action`, and
`நிராகரி action` are also accepted. Ordinary agreement such as “yes” or “okay”
does not approve anything.

The code expires after **90 seconds**. Expiry declines the pending review.
Repeat the calculation request to obtain a fresh review. A consumed code
cannot be reused, and an old code cannot approve a later action.

An explicit spoken calculation always waits for this review, including when
routine actions are configured for automatic approval. That preference is
not changed. Existing typed-action approval behavior is preserved. A code is
prepared only while microphone permission is already enabled and the
microphone is not muted; this feature never grants microphone permission.

The action and code are shown visually. JARVIS does not read the acceptance
phrase into its microphone. This is voice input with a visible review, not an
eyes-free approval flow. A completed Talk-once recognition can prepare or
answer a review, but this change does not turn on continuous listening. Use
an already enabled Live or local continuous listening session for successive
utterances without another Talk-once interaction.

## What is bound to the decision

The in-memory review holds the exact pending action object, its content
fingerprint, its conversation, its approval-policy ticket, the microphone
permission revision, and the current voice origin. The visible card must
still show that same review. A matching code is consumed before calling the
existing `finish_chat_launch` and approval gateway.

Only a final result from the current local recognizer, or a completed user
turn from the current Live socket, may supply a spoken decision. Partial Live
transcripts, assistant replies, ordinary worker results, and unbound signal
emissions cannot grant approval. The code is an action reference; it is not
speaker identity authentication.

Emergency Stop, review completion, microphone revocation or mute,
conversation changes, and voice disconnection invalidate the applicable
review. Reconnecting, unmuting, or resuming does not restore an old code.
Pending codes are never persisted or restored after restart. Existing
Approve and Decline controls continue to use the same gateway.

The calculation execution remains unchanged: the target foreground window
must be verified; the result must be read from Calculator; the Notepad
insertion must be verified; saving uses a new filename and reads the written
bytes back. A decline, unverified insertion, existing destination file, or
cancellation must not be reported as a successfully saved note.

## Automated coverage

Focused tests cover strict phrase parsing, the full final-transcript → review
card → matching decision → gateway → verified-file flow with native actions
substituted, both local and Live final input, explicit review in automatic
mode, refusal, expiry, replay, revoked permissions, conversation and action
replacement, retired recognizers, reconnected sockets, partial transcripts,
and model/worker output that resembles an approval.

From an existing prepared source environment:

```bat
python -m pytest -q tests\test_voice_approval_parser.py tests\test_voice_action_approval.py tests\test_voice_approval_lifecycle.py
python -m pytest -q tests\test_voice_tasks.py tests\test_conversation_requests.py tests\test_desktop_tasks.py tests\test_live_voice.py tests\test_voice_panel.py tests\test_voice.py
```

These checks use synthetic voice and Windows boundaries. They do not prove
physical speech recognition, speaker behavior, or native Windows acceptance.

## Physical Windows acceptance — not yet run for this change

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
from a run completed using speech alone.
