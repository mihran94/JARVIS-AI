# JARVIS M-CORE — live acceptance report, 3 December 2026

**Repository:** https://github.com/mihran94/JARVIS-AI
**Pull request:** #150 (draft, not merged)
**Branch:** dev/live-acceptance-integration-20261202
**Exact published commit:** see the "Exact commit" line in the pull request body.
**Main:** d8473d726080e35c02ae7e525711774227b5ebe6 — untouched.

## The honest headline

**No live Windows acceptance was performed. Every row that needs the owner's
machine, a Google account, a phone, a microphone or a speaker is BLOCKED or
NOT RUN, and it is marked that way below.** Nothing in this report is a
fabricated observation, and no live row is claimed as PASS.

This was established by checking the environment rather than assuming it:

- The only connected services in the development session were cloudflare,
  email, workbench, credentials, github and matrix. There is no remote
  execution tool, no desktop connector and no Windows host.
- The desktop bridge is deliberately loopback-only.
  remote/server.py does not bind a socket, remote/listener.py refuses a
  non-loopback address, and remote/private_tunnel.py expects the owner's own
  Tailscale Serve route. So the owner's PC is not reachable from the
  development executor.
- The owner confirmed on 3 December 2026 that the physical items available at
  the test time are **the PC only**: no paired iPhone, no microphone and no
  speaker. The rows that need those are therefore BLOCKED by the owner's own
  answer, not merely by scheduling.

What *was* observed is source evidence, and it is real: the application was
built and run, its screens were rendered and captured, the Tamil command path
was exercised end to end, and the source suite was run to completion.

## The six implementation gaps, and how each was checked

| Gap | How it was checked | Result |
| --- | --- | --- |
| Natural Tamil, Tanglish and English voice commands | The real application was run and a Tamil command was sent through the real command path | The reminder was scheduled for the next morning at 09:00 and the answer came back in Tamil with its identifier. See the capture below |
| Notifications and spoken answers in three languages | The language table is exercised for every notification kind in all three languages | Every scheduled notification, clarification and answer follows the chosen language |
| HTML and multilingual email | An HTML-only body and Tamil, Tanglish and English messages were read through the real assistant | The HTML body became readable text, and the appointment and task words were found in all three languages |
| Collaborative Sheets without a false atomicity claim | The plan was built with the real plan builder | The plan carries the disclosure that Sheets has no compare-and-swap, the write covers exactly the approved cells, and a range that changed since the review is refused |
| One history across every agent | The unified history was read with rows from the queue, the task table and the receipts | A row with no completion time says its time is unknown; an output path is verified only when its content matches the recorded hash |
| Owner-guided reconciliation | An action was put into the unknown-outcome state and settled | "It happened" keeps a duplicate away, "it did not happen" frees a fresh request, and no HTTP request was made while reconciling |
| Windows time zone compatibility | The zone module was exercised with a zone that cannot resolve and with a spring-forward gap and an autumn fold | A missing zone is refused with the exact command and never a guessed offset; the gap rolls forward once and the fold takes the first instant |

The source checks live in tests/test_blueprint_gaps.py and
tests/test_personal_panel_gaps.py. The window file desktop/app.py is
**byte-identical to the reviewed base**: the history and the reconciliation
were wired into the receipt and the panel instead, so the file the owner
edits in parallel is untouched.

## The source suite on this machine

The suite was run in memory-bounded batches, because one process with the
whole Qt suite exhausted the memory of this container and killed the run
before it printed a result.

    Suite result: 3233 passed, 4 failed, 12 skipped, 7 subtests passed

All four failures were run against the reviewed base commit
12d42a522fca96fc626eb5ef50032dcfe0ce76c8 and **fail there in exactly the same
way**, so none of them is a regression from this work. They are limits of
this Linux container:

| Failing test | Why it fails here | On the base commit |
| --- | --- | --- |
| test_audio_aec.py::test_native_echo_cancellation_reduces_delayed_echo_and_keeps_double_talk | There is no audio device, so the native echo canceller is not available | Fails the same way |
| test_voice_review_navigation.py::test_voice_pages_actual_overflowing_review_with_code_still_visible[local] | The offscreen platform scrolls the review box to position 2 instead of 0 | Fails the same way |
| test_voice_review_navigation.py::test_voice_pages_actual_overflowing_review_with_code_still_visible[live] | The same offscreen scroll position | Fails the same way |
| test_web_panel.py::test_real_browser_navigation_and_return_to_hologram | No browser is installed in this container | Fails the same way |

The first suite run also reported three failures in test_source_manifest.py,
because the new evidence files were added to the tree before the manifest
was regenerated for them. The manifest was then regenerated, the check
reports that it matches the tree, and those three cases pass.

The full per-batch log is
docs/evidence/blueprint-completion/local-tests-2026-12-03.txt.

## The continuous integration on the published commit

| Check | Run | Result |
| --- | --- | --- |
| Desktop and core tests, Windows | 47020257501 | **3210 passed, 39 skipped** in 25:59, no failure |
| Desktop and core tests, Ubuntu | 47020257501 | **3215 passed, 34 skipped** in 11:12, no failure |
| JARVIS Unified Protocol CI | 47020257530 | success |
| Smoke-test the Windows CMD source launcher | 47020257501 | success: START_JARVIS_M.cmd --dev-data --smoke-test |
| Verify personal runtime and preserved HUD integration | both OS jobs | success on both |
| Windows monorepo integration installer | 47020257498 | skipped, as it is for every source change; no installer is built |

The second run of the same commit, 47020247498, is green on both operating
systems as well. The published head is this document and the CI results file
on top of the tree that run 47016536809 measured on commit 503189a, which is
green on both operating systems with the same numbers. The code is identical
between them.

Two Windows runs during this work reported one failure each, and in both cases
the same tree passed the same job on another runner:

- Run 47008232034 failed the window close timing test. The close took 4.03
  seconds against a half second budget, on a runner that was running the whole
  suite 2.5 times slower than the Ubuntu runner.
- Run 47016530085 failed a browser test with net::ERR_NO_BUFFER_SPACE: that
  Windows runner ran out of sockets while the browser opened the local test
  server. Two Windows runners were running the full suite at the same moment,
  which is what makes the socket exhaustion likely.

Neither is a regression, and every run of every commit pushed during this work
is listed in docs/evidence/blueprint-completion/ci-results-2026-12-03.txt.

A second run of the same commit, 47008232034, reported the same Ubuntu and
protocol results and one Windows failure:
tests/test_personal_assistant_runtime.py::test_close_waits_for_network_worker_without_blocking_qt,
which asserts that closing the window returns in under half a second while a
network worker is still running. On that runner the close took 4.03 seconds,
on a runner that was running the whole suite 2.5 times slower than the Ubuntu
one.

**This is a flake and not a regression, and the evidence is the run itself:
the identical commit 47008226730 passed the same Windows job with the same
tree.** The failure was not reproduced on the other runner. The test passes
five times out of five on the development machine. The close path itself is
untouched: desktop/app.py is byte-identical to the reviewed base, and the
close sequence never reaches the panel refresh or the history.

The other commits pushed during this work were checked the same way. The
first one, 11c314e, failed on both operating systems because the source
manifest had been written before the new batch file was checked out with its
Windows line endings; the manifest was regenerated and every commit after it
is green on both.

The protocol run and the source runs are separate jobs, and each OS job is
bounded, so one failing OS cannot cancel the other.

## The 30 acceptance targets, row by row

Source is what this development machine observed. Live is what only the
owner's machine can observe.

| # | Target | Source | Live | Why / next action |
| --- | --- | --- | --- | --- |
| 1 | PC Control | PASS | NOT RUN | The page builds and the backend imports. The owner runs one harmless local action |
| 2 | Coding Assistant | PASS | NOT RUN | The page builds. The owner reads one file |
| 3 | Voice / Hey Jarvis | PASS | NOT RUN | The page builds. The owner speaks one command with the microphone live |
| 4 | Phone Remote | PASS | BLOCKED | The page builds, but there is no paired phone. The owner confirmed the PC only |
| 5 | Video Editor | PASS | NOT RUN | The page builds. The owner plays one clip |
| 6 | Business | PASS | NOT RUN | The page builds. The owner reads one draft |
| 7 | Memory | PASS | NOT RUN | The page builds. The owner saves and reads one note |
| 8 | Mission Control | PASS | NOT RUN | The page builds. The owner runs one short mission |
| 9 | Cybersecurity | PASS | NOT RUN | The page builds. The owner runs the read-only check |
| 10 | Quantum Visual Player | PASS | NOT RUN | The page builds. The owner plays one local video |
| 11 | Command Center | PASS | NOT RUN | The page builds. The owner opens the dashboard |
| 12 | Task Queue, Step Workflows, Task History | PASS | NOT RUN | The pages build. The owner queues one step and one workflow |
| 13 | Review changes | PASS | NOT RUN | The page builds. The owner reviews one change |
| 14 | AI Providers, System & Usage | PASS | NOT RUN | The pages build. The owner opens both |
| 15 | Google Calendar | PASS | NOT RUN | The plan, the version check and the readback are exercised with a local fixture. The owner connects Calendar read-only, then reviews a create, a move and a cancel |
| 16 | Google Tasks | PASS | NOT RUN | Same. The owner connects Tasks, then reviews a create and a complete |
| 17 | Google Gmail | PASS | NOT RUN | The HTML body extraction and the draft readback are exercised with a local fixture. The owner connects Gmail read-only, then prepares one draft and one reply |
| 18 | Google Contacts | PASS | NOT RUN | The owner searches one contact |
| 19 | Google Drive | PASS | NOT RUN | The owner searches for one file. No personal file is overwritten |
| 20 | Google Docs | PASS | NOT RUN | The required revision and the exact replacement are exercised with a local fixture. The owner reviews one update |
| 21 | Google Sheets | PASS | NOT RUN | The plan disclosure, the effective range and the refused-changed-range path are exercised. The owner reviews one update in a range only they are working in |
| 22 | Google Meet | PASS | NOT RUN | The owner reads one space and opens the link |
| 23 | Google Maps | PASS | NOT RUN | The one reviewed route and the cache match are exercised. The owner approves one route |
| 24 | Automatic scheduled reminder | PASS | NOT RUN | The scheduler, the claim, the duplicate prevention and the missed and uncertain states are exercised. The owner enables the wake and the morning briefing and waits past the clock |
| 25 | Real phone location | PASS | BLOCKED | The bridge and the foreground position are exercised with a local fixture. There is no paired phone |
| 26 | Voice approval | PASS | BLOCKED | The one-use code, the session and the consent binding are exercised. There is no microphone to speak the code |
| 27 | Browser workflow, ChatGPT and Gemini | PASS | NOT RUN | The provider routing is exercised. The owner makes one real request per provider |
| 28 | CapCut export | PASS | NOT RUN | The export path and the output identity are exercised. The owner runs the disposable export from issue 138 |
| 29 | AI Coding Agent | PASS | NOT RUN | The worktree, the approved tests and the draft PR path are exercised. The owner runs one isolated mission |
| 30 | Restart recovery, Emergency Stop, one hour | PASS | NOT RUN | The interrupted state and the no-replay rule are exercised. The owner restarts around a due time and samples the process for an hour |

**Rows 1 to 30 are NOT live. No row is a live PASS.**

## The one command the owner runs

The owner approved a single read-only collector. It gathers everything that
can be observed without a person in the loop and writes one safe JSON file.
It never installs anything, never launches the application for the owner,
never reads a credential and never overwrites an existing file.

    WINDOWS_LIVE_ACCEPTANCE.cmd

It reports the platform, the commit, the dependency inventory, the time zone
facts, the source suite as it actually runs on that machine, every agent
page as it builds, every backend as it imports, the language table, the
unified history, which Google services hold a local grant (by name only, with
no token and no account name), and one explicit entry per live row that says
BLOCKED or NOT RUN with the reason.

The interactive rows stay with the owner. The collector never claims them.

## The captures

The three captures are stored as base64 sidecars, because a picture cannot
be carried through the publishing path as text without being corrupted. They
are lossless and they are in the repository, with the SHA-256 of each image
recorded next to them.

    docs/evidence/blueprint-completion/hud-v2-offscreen.png.b64
    docs/evidence/blueprint-completion/tamil-command-and-reply.png.b64
    docs/evidence/blueprint-completion/personal-assistant-panel-full.png.b64

To restore a picture on the owner's machine:

    python -c "import base64,pathlib; p=pathlib.Path('docs/evidence/blueprint-completion'); [(p/(n+'.png')).write_bytes(base64.b64decode((p/(n+'.png.b64')).read_text())) for n in ['hud-v2-offscreen','tamil-command-and-reply','personal-assistant-panel-full']]"

What each one shows:

- **hud-v2-offscreen** — the M-CORE HUD v2 running: the holographic reactor,
  the system, status, time and weather panels, the voice interface, the
  communications panel, the command panel and the emergency stop. The HUD is
  unchanged by this work.
- **tamil-command-and-reply** — the real application, the real command path.
  The utterance "நாளை காலை 9 மணிக்கு clinic கு call பண்ண" was sent, and the
  answer came back in Tamil: the reminder was recorded for the next morning
  at 09:00 with its identifier. The Tamil renders as Tamil, with no missing
  glyphs and no overlapping runs.
- **personal-assistant-panel-full** — the Personal Assistant panel with the
  notification and answer language choice, and the reconciliation control:
  "An action with an unknown outcome is never run again on its own. Look at
  the service, then say what happened", with the two decisions the owner can
  make.

These were rendered in this Linux development container with the real
application under the offscreen platform. They are **not** Windows
screenshots and they are not presented as such.

## Remaining blockers

1. **The owner's Windows session.** Every live row waits for it. The
   collector and the checklist are ready for it.
2. **Google account consent.** The owner approved read-only first: Calendar,
   Tasks and Gmail read, and a write scope only when a reviewed write is
   tested. Consent happens in the owner's own browser.
3. **No paired phone, no microphone, no speaker.** The owner confirmed the
   PC only, so rows 4, 25 and 26 cannot be observed at all on that day.
4. **Named IANA time zones on Windows.** The owner approved the tzdata
   package, which is now a dependency. Until it is installed on the owner's
   machine, the named zones are refused with the exact command and the
   system clock and UTC keep working.
5. **Sheets cannot be atomic.** Not a blocker but a permanent limit, and the
   plan, the review and the receipt all say so.

## What was deliberately not done

- No main merge. The pull request stays a draft.
- No EXE, no APK, no installer and no packaging.
- No Mark LVII plugin.
- No automatic replay of an ambiguous external action, and no external write
  that was not reviewed and approved by the owner.
- No credential in this repository, in this report, in a log or in a capture.
