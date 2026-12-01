# JARVIS M-CORE — development blueprint, test matrix and blockers

Author: M. Mihran (owner) · 2 December 2026
Branch: `feat/browser-agent-provider-workflow-m1` · Base `main` `ffbff552`

This document is the working plan. It says what is done, what is proved,
what is only planned, and what is blocked. Nothing here is claimed as
working unless a test ran and passed.

---

## 1. The prioritized development plan

| # | Milestone | State | Acceptance evidence |
| --- | --- | --- | --- |
| 1 | **Repository audit and integration comparison** | **DONE** | 35 open pull requests classified against merged `main`, with per-file evidence (`docs/INTEGRATION_PLAN_2026_12_01.md`) |
| 2 | **Browser agent, first provider workflow** | **BUILT — physical acceptance NOT RUN** | 40 automated checks pass; 2 of them drive a real Chromium. The real Gemini/ChatGPT run is BLOCKED on an authorized Windows machine |
| 3 | **Voice Agent** | **PARTIALLY INTEGRATED — physical acceptance NOT RUN** | The stack and Gemini Live are on `main`; wake words, three-language replies, continuous and background listening, Interrupt and Emergency Stop, spoken approval codes, disconnect recovery and session recovery are implemented but **not physically verified** since the merge |
| 4 | **Windows PC Agent** | **IMPLEMENTED ON MAIN — physical acceptance NOT RUN** | `desktop/app.py::prepare_spoken_calculation` builds a review instead of executing; the step is `calculate <task>, type விடை and the displayed result in blank Notepad, save to <destination>`. BLOCKED on an authorized Windows connection |
| 5 | **CapCut Agent** | **IMPLEMENTED ON MAIN — physical acceptance NOT RUN** | `automation/capcut_export.py` carries the window-binding guards and the export verification; `desktop/capcut_voice.py` and the spoken approval path are on `main`. The issue #138 checklist is the acceptance list. BLOCKED on Windows with CapCut and disposable test media |
| 6 | **AI Coding Agent** | **IMPLEMENTED ON MAIN — draft-PR flow unverified here** | `core/coding_mission.py`, `core/coding_tools.py`, `core/coding_agent.py`, `core/development.py`, `developer_studio/` — isolated worktrees, reviewable diffs, separately approved test commands, draft pull requests |
| 7 | **Phone and remote control** | **BRIDGE ON MAIN — real-device acceptance NOT RUN** | `remote/bridge_reviews.py`, `remote/review.py`, the pairing code and the pinned certificate. A real iPhone interaction is **not** claimed from protocol tests |
| 8 | **Remaining capabilities** (research, PDF/DOCX, file and folder tools, conversation memory, saved projects, task queue, retry, communication, news) | **ON MAIN** | `core/knowledge.py`, `core/conversation.py`, `providers/router.py`, `core/store.py`, the task queue and the document readers are all present in the merged tree |
| 9 | **Robotics** | **ARCHITECTURE AND SIMULATION ONLY** | `robotics/contracts.py`, `safety.py`, `gateway.py`, `simulation.py`. No hardware, no movement, no owner approval for hardware |
| 10 | **M-CORE interface and performance** | **PRESERVED, NOT REDESIGNED** | The Sci-Fi HUD v2 (`desktop/mcore_design.py`, `mcore_contract.py`, `mcore_hud_state.py`, `mcore_binding.py`) is the current interface. CPU/RAM figures are in section 3 |
| 11 | **Porting the remaining pull requests** | **NEXT** | #91 (Mark LVII bridge) is the only genuine gap; #108/#103/#100/#101 need their tests rewritten against HUD v2 |
| 12 | **One-hour stability and restart test** | **NOT RUN** | Needs the approved Windows environment and an hour of runtime |

---

## 2. The test matrix

Every row says which kind of evidence it is, and its honest result.
**PASS**, **FAIL**, **PARTIAL**, **NOT RUN** and **BLOCKED** are used
strictly.

### 2.1 Automated (source level, this environment)

| Check | Kind | Result |
| --- | --- | --- |
| `tests/test_provider_browser.py` — 32 checks | Automated, Qt-free | **PASS** |
| `tests/test_provider_workflow.py` — 6 checks | Automated, Qt-free | **PASS** |
| `tests/test_provider_session_live.py` — 2 checks | Automated, **real Chromium** | **PASS** |
| Existing Qt-free suite, 93 of 194 test files | Automated | **PASS** — 1188 passed |
| The same suite on pristine `main`, for comparison | Automated | 1150 passed, **the same 22 failures** |
| `tests/test_source_manifest.py`, in the repository | Automated | **PASS** — 3 passed |
| `python scripts/source_manifest.py --check` | Automated | **PASS** — "matches the tree" (801 files) |
| The 101 remaining test files (the Qt suite) | Automated | **BLOCKED** — `ModuleNotFoundError: No module named 'PySide6'`; PyPI is unreachable from this box. The project's CI installs PySide6 and runs them |
| The project's CI on this branch | Automated | Run on GitHub; see the pull request |

The 22 failures are identical on the branch and on pristine `main`. All 22
are environmental: the tests were run from a copy outside the repository,
so they look for repository files relative to their own directory. They are
not caused by this change. 1188 − 1150 = 38, exactly the new tests.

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
`feat/browser-agent-provider-workflow-m1` in a better form.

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
   `docs/BROWSER_AGENT_PROVIDER_WORKFLOW.md` on the approved Windows
   machine, with a microphone and a speaker, and reports the result of each
   line as PASS, FAIL, PARTIAL, NOT RUN or BLOCKED.
2. In parallel, milestone 2 starts with **#91**, the Mark LVII bridge — the
   only genuine gap among the 35 open pull requests — as its own small
   draft pull request.
3. The owner deletes the stray branch and decides whether pull request #142
   may be merged.

---

Author: M. Mihran
