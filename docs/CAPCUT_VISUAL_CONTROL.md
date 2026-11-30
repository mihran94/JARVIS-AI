# CapCut visual editing

Open one CapCut Desktop project and describe one edit in JARVIS Chat:

`/capcut Trim this test clip to five seconds, preview it, then pause.`

`capcut visual ...` and `capcut-la ...` also work as text commands.

Review the initial action describing the goal and the CapCut images sent to
Gemini. The editor uses the saved Gemini API key and model. It captures the
CapCut client area, chooses one bounded action, sends native mouse/keyboard
input, and captures a new frame before deciding what to do next. Each action
appears in Chat. The final message is a visual review, not an exported-file
verification.

Supported actions are click, timeline drag, short literal captions, playback,
navigation, split (`Ctrl+B`), undo and redo. Use the existing local media-import
and export flows for file dialogs and MP4 delivery. Account, purchase, publish,
script and project-deletion actions are outside this editor's scope.

Each task is limited to 12 actions and three minutes. Emergency Stop cancels
the task. A process change, covered target, moved window, stale frame or focus
change stops input. Mouse and keyboard settings apply to the visual editor.
Images are sent only while a reviewed task is running and are not saved by
this feature. A blocked or unverified result is reported as a failure.

The Gemini connection uses the existing OpenAI-compatible image input format:
[Google's API documentation](https://ai.google.dev/gemini-api/docs/openai).

## Windows acceptance test

On 30 November 2026, CapCut Desktop 9.9 was tested with a generated ten-second
color-pattern MP4 in a separate test project. A reviewed JARVIS visual task
dragged the timeline end handle to five seconds. Both the displayed timecode
and the saved draft segment duration (5,000,000 microseconds) confirmed the edit.
A subsequent task sent Space twice to preview and pause; the playhead reached
five seconds and the final frame showed playback stopped. Chat recorded both
keyboard actions and the model's final visual review. Export was not tested.

An earlier attempt stopped on an incomplete Gemini response after the trim;
the successful playback verification used a separate task. Provider errors
remain visible and are not treated as successful completion.
