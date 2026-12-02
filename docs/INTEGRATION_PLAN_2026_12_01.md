> Current mission status and source comparison are in
> [BLUEPRINT_COMPLETION_MASTER_2026_12_02.md](BLUEPRINT_COMPLETION_MASTER_2026_12_02.md).
> Historical counts below retain their original scope. Do not merge old branches
> or port the prohibited Mark LVII plugin. The new runtime is in PR #150.

# PR integration inventory and integration plan — 1 December 2026

Author: M. Mihran (owner) · Prepared by the JARVIS M-CORE integration manager

Baseline audited: `main` at `ffbff552c101c4b98a09df3affb185ac26bc84d5`
(the merge commit of PR #141, merged 2026-12-01T13:08:29Z by `mihran94`).

Open pull requests at the time of the audit: **35**. Open issue #138 was read
in full.

## How this audit was made

Titles were not trusted. Every open pull request was fetched into a local
clone, its head was compared with `main`, and for every file the pull
request touched, three facts were recorded:

1. whether the pull request's head is an ancestor of `main` (`git merge-base
   --is-ancestor`), which means its content is already in `main`;
2. whether its commits are patch-equivalent to commits already in `main`
   (`git cherry main <head>`);
3. which side is **newer** for every file that still differs, by comparing
   the commit date of each side's version of that file.

That last point is what settled the question for the old branches: several
pull requests look "missing" by file count, but `main` already carries a
*newer* implementation of the same file, written later, with more of the
requested behaviour in it. Those branches are superseded, not missing.

A correction to the earlier note in this project: the local clone's `main`
branch was still the **pre-merge** commit `8204043a`. Every statement below
is against the true merged `main`, `ffbff552`, which was re-verified with
`git merge-base --is-ancestor`, `git cherry` and per-file diffs.

## Classification of all 35 open pull requests

| PR | Title (short) | Commits ahead of `main` | Files still differing | Classification | Why |
| --- | --- | --- | --- | --- | --- |
| 140 | Keep spoken approvals and recover voice and coding sessions | 11 | 8 | **Superseded** | `main` is newer on every differing file (`voice/local_stt.py` on `main` has real language detection; `main`'s `voice_approval.py` has French verbs, review paging and `supported_decision_words()`; `main`'s `capcut_export.py` has the window-binding guards). |
| 139 | Spoken CapCut reviews and named exports | 6 | 8 | **Superseded** | Same chain; `main` is newer on all of them. |
| 137 | Exact spoken approval for reviewed Calculator tasks | 2 | 9 | **Superseded** | `main`'s `desktop/voice_approval.py` is the richer version of this work. |
| 136 | Fix CapCut task guards and complete export verification | 1 | 3 | **Superseded** | `main`'s `automation/capcut_export.py` carries `_reviewed_mp4`, `_check_binding` and `expected_target`, which PR #136 does not have. |
| 125 | Keep Emergency Stop responsive during an approved action | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 124 | Bind mission scrolling to the approved Notepad editor | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 123 | Redact mission Activity details | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 121 | Require same-window readback after M-CORE mission input | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 120 | Keep M-CORE mission limits and evidence labels accurate | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 108 | Build a native M-CORE cockpit from the desktop reference | 13 | 26 | **Partially integrated** | The implementation is superseded: `main` carries the newer HUD v2 architecture (`desktop/mcore_contract.py`, `mcore_design.py`, `mcore_hud_state.py`, `mcore_binding.py`) and `main` is newer on 21 of the differing files. The branch's `desktop/mcore_cockpit.py` duplicates that architecture. Its `tests/test_mcore_controls.py` covers keyboard shortcuts (F4, Escape, F11) that `main`'s contract tests do not cover — a **candidate port for milestone 2**. |
| 106 | Exercise PC Control through the visible Automation menu | 2 | 2 | **Superseded** | The branch adds one test file and the manifest hash. `main` carries the same test file with the same nineteen tests, and covers the same behaviour through the Settings route (`test_automation_route_closes_settings_and_opens_the_existing_chat_panel`). The one route the branch exercised on its own — the visible Automation menu — has no test in `main`; that gap is named in the equivalence section below and listed as a milestone-2 candidate. |
| 105 | Restore generated iPhone icon entries in the source manifest | 1 | 1 | **Already integrated** | The only difference is `docs/SOURCE_INTEGRITY.sha256`, and `main` carries the regenerated manifest (793 files, `python scripts/source_manifest.py --check` matches on `main`). |
| 103 | Add Phase 1 Windows CMD source verification | 5 | 13 | **Partially integrated** | The HUD work is superseded by HUD v2. The Phase 1 verifier (`scripts/verify_windows.py --phase1`) and its test set are not in `main`, but they reference test files (`tests/test_mcore_hud.py`, `tests/test_settings_views.py`) that are themselves superseded, so the `--phase1` mode cannot be ported as it stands. **Candidate for a rewritten milestone 2 port.** |
| 101 | Simplify M-CORE Settings with Essentials and Advanced views | 3 | 10 | **Partially integrated** | `main` already has the Settings disclosure (`desktop/app.py`, "Advanced settings (optional)"). The branch's `tests/test_mcore_hud.py` and `tests/test_settings_views.py` are missing from `main` but test a `prime_ui.py` HUD that `main` replaced. **Candidate for a rewritten milestone 2 port.** |
| 100 | Integrate the native M-CORE HUD (Windows CMD source) | 1 | 6 | **Partially integrated** | Superseded by HUD v2; same two test files are the only missing part. |
| 91 | Fix and verify Windows CMD source startup | 8 | 22 | **Missing** | The Mark LVII plugin bridge is genuinely absent from `main`: `integrations/mark/` (7 files), `scripts/mark_bridge.py` (154 lines), `licenses/Mark-LVII.CC-BY-NC-4.0.txt`, `tests/test_mark_bridge.py`, `tests/test_mark_spoken.py`, and a newer `desktop/mark_reactor.py`. `main` keeps `docs/MARK_LVII_ASSISTANT.md` and `tests/test_mark_lvii_assistant.py`, so the feature is half-present. **Port candidate for milestone 2.** |
| 88 | Verify Windows app launches in the Mission Runtime | 0 | 8 | **Already integrated** | `git cherry main pr-88` reports 6 commits as patch-equivalent to commits already in `main`; `main` is newer on all 8 differing files. |
| 82 | Draft bilingual Editopro client replies | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 74 | Polish JARVIS AI Activity and restore saved conversations | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 72 | Add opt-in Azure neural speech | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 68 | Stabilize Windows assistant task verification and main HUD | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 66 | Replace visible legacy Chat UI with JARVIS PRIME MARK LVII shell | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 63 | One command to merge the stack, and a CI | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 62 | Give JARVIS a key that brings it up from anywhere | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 61 | Pin the bridge certificate on the phone | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 60 | Read a page the owner names | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 59 | Search a folder the owner chose | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 58 | Make the approval boundary visible | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 56 | Answer the owner in their own language | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 55 | Look at the project before anything is changed | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 54 | Show the state of every step of a job | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 53 | Give the bridge a certificate the phone can pin | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 49 | Read documents properly: PDF, DOCX | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 47 | Show what a request costs | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |
| 46 | Give JARVIS the conversation memory it was missing | 0 | 0 | **Already integrated** | Head is an ancestor of `main`. |

**Totals** — Already integrated **25** (23 with an ancestor head, plus #88
patch-equivalent and #105 manifest-only); Superseded **5** (#106, #136, #137,
#139, #140); Partially integrated **4** (#100, #101, #103, #108); Missing **1**
(#91). 25 + 5 + 4 + 1 = **35**.

## Functional equivalence of the superseded pull requests

A commit date is not evidence. For each superseded pull request, every
symbol it introduced was extracted from its own commits and looked for in
the merged tree, symbol by symbol:

| PR | Symbols the PR introduced | Absent from `main` | Verdict |
| --- | --- | --- | --- |
| #136 | 48 | 0 | the merged tree has every one of them |
| #137 | 99 | 0 | the merged tree has every one of them |
| #139 | 270 | 0 | the merged tree has every one of them |
| #140 | 308 | 0 | the merged tree has every one of them |
| #106 | 6 | 4 | the merged tree has the implementation; one route has no test |

The check is kept in the repository as
`tests/test_superseded_pr_equivalence.py`, so the claim is re-checked on
every run: the CapCut export guards, the exact six-digit spoken approval,
the spoken CapCut review, the offline language detection, the reply-language
switch, the isolated coding worktrees and the PC Control route are all
checked against the merged tree, and the missing Automation-menu route is
recorded as a gap rather than left out.

**What #106 is missing, exactly.** The branch adds
`test_menu_automation_opens_the_existing_pc_control_page`, which opens PC
Control through the visible Automation menu and asserts the panel is the
PC Control widget. The merged tree covers the same behaviour through the
Settings route instead, and has no test for the Automation-menu route.
That single test is a milestone-2 candidate.

## What this means for the old branches

Do not merge them. Every one of the 35 is either already in `main`, older
than what `main` already carries, or a duplicate of an architecture `main`
has replaced. Merging any of them would either change nothing or overwrite
newer working code — which is exactly what the owner's rules forbid.

Four pull requests carry something `main` does not have. None of them is
worth porting before the browser milestone, and each is a milestone-2
candidate:

1. **#91 — excluded.** The third-party Mark LVII plugin is not part of this
   project. Its absence is intentional; do not port its bridge or license payload.
2. **#108 — the keyboard-shortcut coverage** (F4 microphone, Escape
   interrupt, F11 full screen) for the cockpit. `main`'s contract tests do
   not cover these. The cockpit *implementation* is not ported; only the
   expectations are, rewritten against HUD v2.
3. **#106 — the Automation-menu route test.** The one thing that pull
   request has that the merged tree does not. It is a single test, and it
   belongs with the #108 keyboard coverage.
4. **#103 — the Phase 1 Windows CMD verifier.** Its `--phase1` mode needs
   the superseded test files, so it has to be rewritten, not copied.
5. **#100, #101 — `tests/test_mcore_hud.py` and
   `tests/test_settings_views.py`.** Same: rewritten against HUD v2.

## Issue #138

Issue #138 is the execution handoff for the **physical** Windows
acceptance of the CapCut voice workflow and the Calculator-to-Tamil-note
flow. Its status statement is still accurate: physical acceptance is
**NOT RUN**, and its named candidate (`1c0823d`, PR #139) is now superseded
by `main`. Its checklist remains the right checklist; only the candidate
commit is stale, and the run should use `main` plus the approved Windows
environment instead.

The spoken Calculator flow the issue asks for is present on `main`:
`desktop/app.py::prepare_spoken_calculation` ("A bounded calculation may
create a review, never execute itself"), the spoken approval review, and
the step `calculate <task>, type விடை and the displayed result in blank
Notepad, save to <destination>`. What is missing is the machine to run it
on.

## The plan that was followed

1. Audit everything, against the true merged `main`. — **done**
2. Write the plan before editing. — **this document**
3. Create a fresh development branch on current `main`. —
   `feat/browser-agent-provider-workflow-m1`, from `ffbff552`
4. Build the first functional milestone: the browser agent. — **done, in
   this branch**
5. Port the missing pieces from the old branches, one small draft pull
   request at a time, each with its own commit SHA. — **milestone 2**
6. Do not merge anything to `main` without the owner's explicit approval.

## Rollback

This branch adds files and makes four small edits to `desktop/app.py`.

* **The whole milestone** — `git revert` the branch's merge commit, or
  delete `feat/browser-agent-provider-workflow-m1` and close pull request
  #142. Nothing is merged to `main`, so `main` is untouched until the owner
  approves it.
* **Only the voice hook** — remove `or self.prepare_spoken_provider(text)`
  from `on_voice_transcript` in `desktop/app.py`. Every other spoken
  command then behaves exactly as before.
* **Only the emergency-stop hook** — remove the
  `self.browser_provider.stop()` line from the stop block.
* **Only the control object** — remove `self.browser_provider =
  ProviderControl(self)` and the `from desktop.provider_browser import
  ProviderControl` import.
* **After the source manifest is regenerated** — run
  `python scripts/source_manifest.py` so `docs/SOURCE_INTEGRITY.sha256`
  matches the tree again, or `tests/test_source_manifest.py` fails.
