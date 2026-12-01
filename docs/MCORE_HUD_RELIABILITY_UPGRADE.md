# M-CORE source upgrade — M. Mihran

30 November 2026 | Local source candidate | Runtime version remains 0.3.0.

This is an incremental upgrade of the MiniMax candidate archive
`JARVIS_MINIMAX_SOURCE_4c5edca2f16b.zip`, not a replacement application.
The delivered review metadata identifies its candidate as
`4c5edca2f16b349a80504e601777389f598d662f`, based on draft #140. The
original archive passed the source-manifest check before modification.
The archive does not contain Git history; no new commit or PR is claimed.

## Changes

* Existing M-Core theme now uses shared navy/cyan/blue design tokens in
  `desktop/mcore_design.py`. The existing vector M mark gains two
  instrument rings and graduated tick marks; no fake readings or progress
  are added. The existing controls and default theme name are retained.
* The hologram uses approximately 12 fps for idle/standby/approval and
  30 fps for active states; reduced motion, hidden widgets and stopped/error
  states stop the animation timer. Wake pulses cannot restart a stopped
  or reduced-motion hologram. Audio samples expire after 300 ms without a
  new level; motion mode smooths the falloff. Listening and speaking do not
  share stale level data. The meter displays derived audio amplitude, not
  a recording or a literal reconstructed audio waveform.
* M. Mihran credit is visible at suitable widths, and the M logo tooltip
  identifies the author at every width. Footer labels now truthfully call
  Escape Stop (Escape closes open settings/side panels first), rather than
  calling the existing emergency-stop route an interruption.
* Browser navigation revokes the previous document authority before any
  asynchronous operation, grants new authority only on successful
  navigation to the reviewed origin, and invalidates the old revision.
  The worker rechecks document identity after field validation and stop
  state after async verification or dispatch. A previously dispatched
  action cannot be undone by this change; the owner still checks the site
  before retrying uncertain outcomes.

## Tests and limitations

See the ZIP's `review/UPGRADE_START_HERE.md` and `review/upgrade/` evidence.
The test environment did not have the pinned PySide6 or keyring packages;
no full-suite or UI render pass is claimed. The dedicated real-browser
integration was blocked by the local Chromium administrator policy. This
is not provider or Windows acceptance. New Qt-level tests are supplied for
an environment with the existing dependencies.

The full voice-to-provider submission, artifact download approval and
verification, phone approval, CapCut, knowledge expansion and robot
milestones remain open as applicable. Existing MiniMax functionality and
review files are retained unchanged except for the source changes listed
in the upgrade review. No installation, main merge, GitHub push, release,
EXE, APK, installer, live provider request, or owner's PC access occurred.
