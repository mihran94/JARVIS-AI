# Episode upgrade validation — 3 December 2026

This adds episode records, season-pack import, credit quotes and bounded
production, verified media reuse, and native CapCut title editing/export to the
existing M-CORE development candidate. Original source archives are read as
creative data and never authorize operations. Project history, external-step
claims and credit ceilings are retained across restart.

## Branch review

Main at `724ab7704a20342494ba9af96a16979c7e35ea07` is an ancestor of the starting
candidate `aa54c96af458718cac3ffde61b3b16d77441039a` (ten candidate commits ahead).
Development at `c055fa2e9aba2788db6bdd51163f695ff23c3ea4` diverges from main: its
fourteen unique commits add review packets under `develop/` and an inventory
change. They are proposals, not a newer executable application. They were
inspected without blindly applying their patch files or replacing current code.
The existing `dev/mcore-master-release` branch and PR #152 retain this work.

## Owner-PC acceptance

One eight-second portrait Flow scene was generated with an approved character
reference using Codex browser control: 24 credits from a starting 52, with the
remaining 28 verified on the live account. No additional generation or purchase
was needed for the local native editing passes.

The actual JARVIS Window/EpisodeWorker then reused that verified media, assembled
its audio and English captions, controlled CapCut Desktop 9.9, edited a native
opening title, and exported that same project. Final saved title: KAAVALAN AI,
first three seconds, size 18, free blue fill #008EFF with white outline. Native
title timing/color and unchanged video/audio tracks/duration were independently
checked before export. The final H.264/AAC MP4 is 720x1280 and 8.010998 seconds;
the exporter decoded the full file and an exported frame was visually inspected.

The controller needed several inspected recovery passes. Window activation,
Qt thread ownership, worker-local bounded capture, visible settings scrolling,
JSON decisions and one read-only repair were corrected and tested. This is a
successful local native edit/export acceptance, not proof of reliable unattended
visual editing or of the complete JARVIS ChatGPT/Flow account chain.

## Tests and limits

The PC's pinned PySide6 6.8 interpreter passed 133 focused episode, native,
CapCut and provider tests with two skips. The subsequent stricter cyan/blue
color regressions passed 22 focused tests, including rejection of green and
monochrome styles. Hosted checks on the pushed commit are recorded in PR #152;
older candidate-wide test counts do not represent this new commit.

The seven source episodes form one 315-second, 42-scene project. The full season
video was not generated: observed costs exceeded the starting credit ceiling.
Owner continuity requires the approved battle suit, consistent character,
clothing and locations. A single ordinary-clothes opening shot does not establish
cross-scene continuity or correct Tamil narration. Cuts/captions are assembled
before CapCut import; the title is editable natively. This is not a completely
editable multi-track scene/caption timeline. See `EPISODE_PROJECTS.md`.

PC source updates retain a source backup and a consistent history backup.
Credentials, browser profiles, episode databases, character images and generated
videos remain local and are not included in the repository push.
