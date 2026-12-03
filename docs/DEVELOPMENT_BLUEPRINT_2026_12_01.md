> Current requirement-by-requirement implementation and evidence:
> [Blueprint completion master](BLUEPRINT_COMPLETION_MASTER_2026_12_02.md).
> The older test counts below are historical, not evidence for the new head.
> The Mark LVII plugin is prohibited and is not a porting candidate.

# JARVIS M-CORE — development blueprint, test matrix and blockers

Author: M. Mihran (owner) · 1 December 2026
Branch: `feat/browser-agent-provider-workflow-m1` · Base `main` `ffbff552`
Pull request: **#142** (draft, not merged)

This document is the working plan. It says what is done, what is proved,
what is only planned, and what is blocked. Nothing here is claimed as
working unless a test ran and passed.

---

## 1. The prioritized development plan

| # | Milestone | State | Acceptance evidence |
| --- | --- | --- | --- |
| 1 | **Repository audit and integration comparison** | **DONE** | 35 open pull requests classified against merged `main`, with per-file evidence (`docs/INTEGRATION_PLAN_2026_12_01.md`) |
| 2 | **Browser agent, first provider workflow** | **BUILT AND HARDENED — physical acceptance NOT RUN** | 106 automated checks pass, 5 of them driving a real Chromium. The spoken approval uses the existing trusted six-digit review. The real Gemini/ChatGPT run is BLOCKED on an authorized Windows machine |
| 3 | **Voice Agent** | **PARTIALLY INTEGRATED — physical acceptance NOT RUN** | The stack and Gemini Live are on `main`; wake words, three-language replies, continuous and background listening, Interrupt and Emergency Stop, spoken approval codes, disconnect recovery and session recovery are implemented but **not physically verified** since the merge |
| 4 | **Windows PC Agent** | **IMPLEMENTED ON MAIN — physical acceptance NOT RUN** | `desktop/app.py::prepare_spoken_calculation` builds a review instead of executing; the step is `calculate <task>, type விடை and the displayed result in blank Notepad, save to <destination>`. BLOCKED on an authorized Windows connection |
| 5 | **CapCut Agent** | **IMPLEMENTED ON MAIN — physical acceptance NOT RUN** | `automation/capcut_export.py` carries the window-binding guards and the export verification; `desktop/capcut_voice.py` and the spoken approval path are on `main`. The issue #138 checklist is the acceptance list. BLOCKED on Windows with CapCut and disposable test media |
| 6 | **AI Coding Agent** | **IMPLEMENTED ON MAIN — draft-PR flow unverified here** | `core/coding_mission.py`, `core/coding_tools.py`, `core/coding_agent.py`, `core/development.py`, `developer_studio/` — isolated worktrees, reviewable diffs, separately approved test commands, draft pull requests |
| 7 | **Phone and remote control** | **BRIDGE ON MAIN — real-device acceptance NOT RUN** | `remote/bridge_reviews.py`, `remote/review.py`, the pairing code and the pinned certificate. A real iPhone interaction is **not** claimed from protocol tests |
| 8 | **Remaining capabilities** (research, PDF/DOCX, file and folder tools, conversation memory, saved projects, task queue, retry, communication, news) | **ON MAIN** | `core/knowledge.py`, `core/conversation.py`, `providers/router.py`, `core/store.py`, the task queue and the document readers are all present in the merged tree |
| 9 | **Robotics** | **ARCHITECTURE AND SIMULATION ONLY** | `robotics/contracts.py`, `safety.py`, `gateway.py`, `simulation.py`. No hardware, no movement, no owner approval for hardware |
| 10 | **M-CORE interface and performance** | **PRESERVED, NOT REDESIGNED** | The Sci-Fi HUD v2 (`desktop/mcore_design.py`, `mcore_contract.py`, `mcore_hud_state.py`, `mcore_binding.py`) is the current interface. CPU/RAM figures are in section 3 |
| 11 | **Porting the remaining pull requests** | **NEXT** | #91 is excluded; #149 covers current keyboard controls. This mission selectively ports #145 HUD v2/Settings and Phase 1 verifier coverage; see current master matrix |
| 12 | **One-hour stability and restart test** | **NOT RUN** | Needs the approved Windows environment and an hour of runtime |

---

## 2. The test matrix

Every row says which kind of evidence it is, and its honest result.
**PASS**, **FAIL**, **PARTIAL**, **NOT RUN** and **BLOCKED** are used
strictly.

### 2.1 Automated (source level, this environment)

Every row below was run **from the repository itself**, with the command
that is shown, and the exit code is the command's own.

| Check | Command | Result |
| --- | --- | --- |
| `tests/test_provider_browser.py` | `pytest tests/test_provider_browser.py -q` | **PASS** — 38 passed |
| `tests/test_provider_workflow.py` | `pytest tests/test_provider_workflow.py -q` | **PASS** — 14 passed |
| `tests/test_provider_session_live.py` | `pytest tests/test_provider_session_live.py -q` | **PASS** — 5 passed, **real Chromium** |
| `tests/test_provider_approval.py` | `pytest tests/test_provider_approval.py -q` | **PASS** — 23 passed |
| `tests/test_provider_artifact.py` | `pytest tests/test_provider_artifact.py -q` | **PASS** — 11 passed |
| `tests/test_superseded_pr_equivalence.py` | `pytest tests/test_superseded_pr_equivalence.py -q` | **PASS** — 15 passed |
| The six new files together | `pytest <the six files> -q` | **PASS** — **106 passed**, exit code 0 |
| The whole repository, on this branch | `pytest tests -q --noconftest --continue-on-collection-errors` | **PARTIAL** — see below |
| The whole repository, on pristine `main` | the same command, in a clean worktree at `ffbff552` | **PARTIAL** — see below |

The whole-repository run, measured in the repository and not in a copy:

| | Pristine `main` | This branch |
| --- | --- | --- |
| Passed | 1669 | **1775** |
| Failed | 38 | **38** |
| Skipped | 10 | 10 |
| Collection errors | 78 | 78 |
| Exit code | 1 | 1 |

**PARTIAL, not PASS.** The 38 failures and the 78 collection errors are the
same on both sides, and every one of them is environmental: those modules
need PySide6, which cannot be installed on this box because PyPI is
unreachable. The failure lists were compared file by file and the sets are
identical — the only entries that ever differed were the three
`tests/test_source_manifest.py` checks, and those failed only while the
manifest was being regenerated during a run. 1775 − 1669 = 106, exactly
the new checks.

The Qt suite is verified by the project's own CI, which installs PySide6.

| The project's CI on the reviewed head | Result |
| --- | --- |
| Desktop and core tests (ubuntu + windows) — run `46661871257` | **PASS** |
| Windows monorepo integration installer — run `46661871180` | **PASS** |
| JARVIS Unified Protocol CI — run `46661871069` | **PASS** |

### 2.2 Synthetic (a transcript, not a voice)

| Check | Kind | Result |
| --- | --- | --- |
| Tamil request parsing (`ஜெமினி ல் …`) | Synthetic transcript | **PASS** |
| Tanglish request parsing (`gemini la oru report ezhuthunga`) | Synthetic transcript | **PASS** |
| English request parsing | Synthetic transcript | **PASS** |
| A quoted prompt used exactly as written | Synthetic transcript | **PASS** |
| A request that names no provider is refused | Synthetic transcript | **PASS** |
| The approval review names the exact website, prompt and file path | Synthetic transcript | **PASS** |
| The single-submission ledger refuses a second sending | Synthetic | **PASS** |
| Cancellation, timeout and recovery rules | Synthetic | **PASS** |
| The artifact is staged, verified, and never overwrites | Synthetic | **PASS** |
| The spoken approval accepts English, Tamil and spoken number words | Synthetic | **PASS** |
| A revoked microphone permission refuses the spoken approval | Synthetic | **PASS** |
| A changed conversation refuses the spoken approval | Synthetic | **PASS** |
| A different voice session refuses the spoken approval | Synthetic | **PASS** |
| An expired review refuses the spoken approval | Synthetic | **PASS** |
| A changed plan or a changed review refuses the spoken approval | Synthetic | **PASS** |
| An Emergency Stop refuses the spoken approval | Synthetic | **PASS** |
| A result for a retired request is dropped | Synthetic | **PASS** |
| A sending of unknown outcome is never retried on its own | Synthetic | **PASS** |
| The dispatch evidence survives a restart | Synthetic | **PASS** |
| A file that appears between the review and the save is never replaced | Synthetic | **PASS** |
| A staged file that changed after the review is refused | Synthetic | **PASS** |
| The four superseded pull requests still have their behaviour | Synthetic | **PASS** |

### 2.3 Manually assisted (a person helped)

None in this milestone. Nothing here was driven by a person clicking through
a provider.

### 2.4 Physical voice-only (a person, a microphone, a speaker)

**Everything in this section is NOT RUN.** It needs an authorized Windows
machine.

| Check | Result | Blocker |
| --- | --- | --- |
| Spoken Tamil request → Gemini → answer | **NOT RUN** | No authorized Windows connection; no provider session |
| Spoken Tanglish request → answer | **NOT RUN** | as above |
| Spoken English request → answer | **NOT RUN** | as above |
| Spoken approval of the exact prompt | **NOT RUN** | as above |
| Spoken artifact request → verified file at the exact path | **NOT RUN** | as above |
| "17 × 23" → Calculator shows 391 → Notepad contains விடை 391 → UTF-8 file | **NOT RUN** | as above |
| CapCut five-second trim, preview, pause, MP4 export, hash, duration, streams | **NOT RUN** | as above; also needs CapCut and disposable media |
| iPhone pairing, authenticated command, remote Stop, revocation, reconnection | **NOT RUN** | as above; also needs a real iPhone |
| Microphone input and speaker output | **NOT RUN** | as above |
| One-hour stability and restart | **NOT RUN** | as above |

---

## 3. CPU and RAM

Measured on the owner's machine (`DESKTOP-FBUUEC1`, Windows 10.0.19045 x64),
with the real window, the real microphone and the owner's Gemini Live key.
The figures are from PR #141's evidence file
(`04_EVIDENCE/jarvis-cpu-measurements.json`), not from this environment.

| State | Before PR #141 | On `main` after PR #141 |
| --- | --- | --- |
| Idle | 30.8 % of one core, 276.4 MB working set | **30.1 %**, 277.2 MB |
| Continuous voice (listening) | 94.3 % of one core, 295.6 MB | **50.5 %**, 292.0 MB |
| Hidden / background listening | — | **11.6 %**, 292.4 MB |

**Not measured on `main` since the merge:** an active task (a browser
request, a coding mission, a CapCut export). That is a gap, and it is on the
next list for the owner's machine.

**The rule that goes with these numbers:** Stop responsiveness is never
traded for CPU. The motion modes (Normal, Economy, Reduced) reduce
decoration, never the Emergency Stop path.

---

## 4. The M-CORE interface — what must not change

Preserved as it is on `main`. No redesign was made in this milestone.

System · Status · Task · Voice · News · Communication · Command ·
file and folder staging · clock · settings · microphone indicator ·
Interrupt · Stop · the three motion modes (Normal, Economy, Reduced) ·
the Sci-Fi HUD v2 design · the English interface.

The browser agent adds one reviewed action to the existing path. It does not
add a panel, a tab or a new visual language.

---

## 5. Blockers

| # | Blocker | What it stops | What it needs |
| --- | --- | --- | --- |
| 1 | **No authorized Windows connection** | every physical acceptance row, the CMD smoke test, the one-hour stability run | the owner's approved Windows environment, with its microphone and speaker |
| 2 | **No provider account in this environment** | the real Gemini and ChatGPT workflow | the owner's signed-in browser session on the owner's machine |
| 3 | **PySide6 is not installable here** (no PyPI access) | the Qt suite locally | the project's CI, which already installs PySide6 — or a Windows box |
| 4 | **Chromium in this container cancels downloads** | a live artifact download test here | a browser that can fetch a file, as the owner's can |
| 5 | **The connector cannot delete a branch and has a ~600 KB request limit** | tidying one stray branch; pushing large files in one commit | the owner deletes `feat/browser-agent-provider-workflow` (see below); large files are pushed in separate commits |
| 6 | **No microphone and no speaker here** | physical voice-only acceptance | the owner's machine |

### The stray branch

A branch `feat/browser-agent-provider-workflow` was created while measuring
the connector's payload limit. It holds one commit, `c82dbaca`, with only
`desktop/app.py`, and its CI run is red because the rest of the branch was
never pushed. It has **no pull request** and is not referenced by anything.

The connector has no branch-delete tool and no raw API tool, so it could not
be removed from here. **The owner should delete it**; it is safe to delete,
because everything it contains is already on
`feat/browser-agent-provider-workflow-m1` in a better form. No branch is
deleted without the owner's approval.

---

## 6. Rollback

Nothing is merged, so `main` is untouched until the owner approves it.

* The whole milestone — close pull request #142 and delete the branch.
* Only the voice hook — remove `or self.prepare_spoken_provider(text)` from
  `on_voice_transcript` in `desktop/app.py`.
* Only the Emergency Stop hook — remove the `self.browser_provider.stop()`
  line from the stop block.
* Only the window-close hook — remove the `self.browser_provider.shutdown()`
  line from `closeEvent`.
* Only the control object — remove `self.browser_provider =
  ProviderControl(self)` and its import.
* After any revert — run `python scripts/source_manifest.py` so
  `docs/SOURCE_INTEGRITY.sha256` matches the tree again, or
  `tests/test_source_manifest.py` fails.

---

## 7. The next task

1. The owner runs the live checklist in
   `docs/BROWSER_AGENT_PROVIDER_WORKFLOW.md` and the Windows handoff in
   `docs/WINDOWS_ACCEPTANCE_HANDOFF_2026_12_01.md` on the approved
   Windows machine, with a microphone and a speaker, and reports the result
   of each line as PASS, FAIL, PARTIAL, NOT RUN or BLOCKED.
2. Continue through consolidated PR #150. The Mark LVII plugin is excluded.
   Keyboard guards are already merged as #149; missing HUD v2/Settings verifier
   coverage is selectively ported from #145, without restoring an old interface.
3. The owner deletes the stray branch and decides whether pull request #142
   may be merged.

---

Author: M. Mihran
