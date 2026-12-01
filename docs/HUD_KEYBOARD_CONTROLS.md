# The keyboard controls of the HUD v2 window

The window that the owner uses has three keyboard controls. They are
shortcuts on the main window, so they work in every page, and they are the
same in the running application and in the tests.

| Key | What it does |
| --- | --- |
| `F4` | Mute and unmute the microphone. |
| `Escape` | Close the Settings dialog, or the side drawer. With neither open, it is the Emergency Stop. |
| `F11` | Put the window into full screen and back. |

## What each key is not allowed to do

`F4` mutes and unmutes the microphone. It never takes the microphone
consent, and it never starts Gemini Live on its own. When it mutes, it
drops a pending one-use spoken approval, because an approval that was
given while the microphone was open is not valid once it is closed.

`Escape` is the Emergency Stop when the Settings dialog and the side
drawer are both closed. Stopping the run is a deliberate action, and the
HUD keeps it separate from the speech interrupt.

The speech interrupt is the `Interrupt` control in the top bar. It stops
the playback only. It does not cancel a task that was already submitted,
and it does not stop the run. It is disabled when nothing is playing, and
it says why.

## The difference from PR #108

PR #108 wrote the same three keys against the M-CORE cockpit, which the
Sci-Fi HUD v2 replaced. There, `Escape` interrupted the live playback.
In the HUD v2 window `Escape` closes a dialog, closes a drawer, and
otherwise stops the run; the playback interrupt is its own control, with
its own name and its own tooltip. The behaviour of the HUD v2 window is
the behaviour that is kept, and the coverage was written again against it.

## The tests

`tests/test_hud_keyboard_controls.py` presses the keys for real, the way
the owner presses them.

`tests/test_prime_interface.py` already covered F4 muting the microphone
and Escape stopping the run. The new file adds what was still open: F11,
Escape with the side drawer open, the guarantees of F4 (no consent, no
Gemini Live, no standing approval), and the Interrupt control.

These are desktop tests, so they need PySide6. They run in CI, where
PySide6 is installed.
