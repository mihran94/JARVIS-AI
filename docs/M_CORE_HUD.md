# The M-CORE HUD: Windows CMD acceptance

The HUD is the native desktop presentation of the running JARVIS
application. It does not run the HTML mock-up, start a second server, or
store credentials in a browser. Chat, the work tools, the projects, the
microphone and the Emergency Stop all use the existing application and the
existing approval policy.

The Sci-Fi HUD v2 replaced the M-CORE cockpit. The cockpit is not coming
back, so this checklist, the source tests and the verifier all describe
the window the owner has now.

## Verify from source

From CMD in a separate checkout of the review branch, using the existing
Python 3.12 x64 development environment:

```bat
git rev-parse --short HEAD
VERIFY_JARVIS.cmd --phase1
START_JARVIS.cmd --dev-data
```

The first command identifies the revision. The second checks the runtime,
starts a disposable offscreen session, and then runs the HUD, the Settings,
the layout and the approval source tests. A missing pytest or a failing
check gives a nonzero exit. **Do not count a skipped or failed suite as a
pass.** The third command opens an interactive development profile; do the
live checks below separately and note pass, fail, or not run for each.

If this checkout does not have its own `.venv`, `setup.cmd` is the
existing dependency setup. Run it only if you intend to install
dependencies in the checkout. Do not copy provider keys into the HUD, and
do not share keys in test evidence.

## The live checks

1. **The window.** Check the state chip in the top bar, the HUD strip and
   the footer. The state chip reads one of: READY, LISTENING, THINKING,
   SPEAKING, ANSWERING, WORKING, APPROVAL REQUIRED, STOPPED, WAKE
   STANDBY. The footer reads the engine, the microphone state and the
   control state. Resize the window and check readability, including
   Windows display scaling and Tamil text such as `வணக்கம் ஜார்விஸ்`. Note
   the display scaling used; check that Settings and the Emergency Stop
   stay usable.

2. **The microphone reads off before consent.** The footer reads
   `● MIC · OFF` until the owner allows the microphone in the Voice
   section. Turning the microphone on there does not start Gemini Live:
   that needs its own cloud-audio confirmation. After consent the readout
   moves to ACTIVE, STANDBY or LIVE, and to MUTED when the microphone is
   muted. Muting spoken replies is a separate thing.

3. **The three keys.** `F4` mutes and unmutes the microphone and never
   takes the consent. `Escape` closes the Settings dialog, or the side
   drawer; with neither open it is the Emergency Stop. `F11` puts the
   window into full screen and back. The `Interrupt` control in the top
   bar stops the speech playback only, and it does not cancel a task that
   was already submitted.

4. **A typed request needs its approval.** In Chat, type
   `Open Calculator and calculate: 17 * 23`. In the default approval
   mode, decline once and check that nothing opened. Submit again,
   approve, and confirm that the actual Calculator display shows 391. If
   the readback cannot be verified, do not treat the dispatch as a
   success.

5. **The Emergency Stop.** Queue the same request and use the Emergency
   Stop before approving. Check the stopped status, and confirm that
   Resume does not retry the action.

6. **The Settings.** Open Settings and check that the category chooser
   shows one category at a time, and that the approval mode, the reply
   language, the reply tone and the theme are visible without opening
   anything advanced. Open **Advanced voice and automation** and check
   that the advanced controls appear only then. Choosing **Full access**
   asks for a confirmation; declining it changes nothing at all — the
   approval mode, the stored setting and the microphone consent all stay
   as they were.

## What a source test cannot certify

Local models, cloud providers, remote pairing, wake-word recognition,
devices and external applications are not certified by a visual or
offscreen smoke test. No EXE, installer or APK is needed for this
checklist. A source test proves that the code says what it should; only
the owner's machine proves that the window does.

## The source tests behind this checklist

- `tests/test_mcore_hud.py` — the HUD reports the real state, a waiting
  approval is visible, the Emergency Stop cancels it, the HUD does not
  claim a connected Live Voice, and a typed message never opens the
  microphone.
- `tests/test_settings_views.py` — one category at a time, the advanced
  voice controls only when they are asked for, full access only with a
  confirmation, and no permission granted by opening the page.
- `tests/test_mcore_hud_contract.py` — the design tokens, the motion
  modes and the truthful state model. No Qt, so it runs anywhere.
- `tests/test_phase1_verifier.py` — the Phase 1 suite points at files
  that exist, and a requested suite is never quietly skipped.
