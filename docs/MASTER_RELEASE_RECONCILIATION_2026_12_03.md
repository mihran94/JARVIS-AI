# M-CORE master release — legacy PR reconciliation
Baseline: main `724ab7704a20342494ba9af96a16979c7e35ea07` (merged #150). Tracking: #151. One consolidated draft for all remaining development. No legacy branch is merged or deleted. The owner's English Sci-Fi HUD v2, Tamil/Tanglish/English voice, CMD-only operation and approval policy remain. Mark LVII plugin is excluded.

## Legacy disposition
The 24 earlier closed PRs are recorded in #151 (23 ancestor heads, #105 exact icon entries). The following 14 old heads were reviewed for required behavior. Closure means superseded review record, not a claim that every physical function passed. Original branches and CI evidence remain available.

| PR | Old head | Disposition and current evidence |
| --- | --- | --- |
| #148 | 882151985c82386f1a8a25abec9602ef58e95e57 | Consolidated by #150; current core/google, core/location.py, core/personal_runtime.py, Personal Assistant panel, remote jobs/server/PWA; test_google_accounts, test_location, test_personal_assistant. Real account/device acceptance remains #147. |
| #91 | 257553576ed5416eb5721c20dc13840c428e9343 | Independent CMD/runtime improvements already in setup.cmd, scripts/verify_windows.py, core/runtime_profile.py, voice/windows_stt.py (fully qualified assembly) and test_runtime_profile/test_packaged_voice_smoke. Older HUD and Mark bridge intentionally not ported. |
| #145 | 31a25b6cec6d61bf91db47e6c712cf7488af5848 | Current --phase1 and test_mcore_hud/test_settings_views/test_phase1_verifier retained from #150. Raw failure annotation hook not copied; existing CI logs retain diagnostics without another raw error channel. Owner checklist below replaces old HUD document. |
| #144 | b4bf4f8afae880bf5a2e62c2657d19326e71dc3e | Existing HUD v2 key tests retained, supplemented with F4 pending review invalidation and Interrupt tests. |
| #140 | 3d1b4215400fe621a77fea8469265b7b96cb8afc | Current hidden-wake/headset loss tests, selected coding agent and isolated worktree tests, test_superseded_pr_equivalence.py; no older voice/coding stack restored. |
| #139 | 1c0823db5c782410609b864f6c926b578e216571 | Current CapCut spoken review, exact code, fresh named export, export binding, review navigation and lifecycle tests; physical export #138. |
| #137 | 27e533d1caf49a17283f333ffc5f3a8ae95d2126 | Current exact spoken Calculator review and lifecycle/parser tests; actual voice/native Calculator #138. |
| #136 | d91d58dba600c945272a7e4613516f1dfbcefa12 | Current test_capcut_export_verification (truncation, full decode, changed file, cancellation), visual guards/completion. |
| #108 | 4bf193b39cdfc40a0cbe1dea19c1b7222f8f1f31 | Legacy cockpit superseded by HUD v2. Retain its local speech-only Interrupt behavior: current HUD previously checked Live playback only; this draft restores queued/local playback interruption without touching consent or tasks. Keep Escape's current Emergency Stop behavior. |
| #106 | e68df7f314a615d3f1f7debe27a7cf29c70cca69 | Visible Automation route already present. Strengthen current picker test with the old exact event ordering through current chat route. |
| #103 | fc15ad4db8003045a0d563e2ea6895dab7cd8610 | Current verifier and explicit missing-pytest failure present; port the CMD-equivalent argument/startup/exit propagation test to current suite. |
| #101 | 2c5aff511610a498fed94aa8f0d395cbcd88a27c | Old settings UI superseded by current category/advanced disclosure and consent tests. |
| #100 | 8ca2372bc94ed9ab0b809740c7e9e7243fd34867 | Old native HUD superseded by HUD v2 with real state, approval, mic and stop tests. |
| #88 | 4805851dd5b465820c60caedbd7c16fc68f093db | Current test_mission_tools.py covers foreground evidence, native Calculator, Tamil export/no overwrite, path guard, cancelled browser and editor discovery; test_mission_runtime.py covers expiry/readback. |

## New draft changes
- Speech-only Interrupt works for active/queued local replies as well as Live speech. It does not change persistent mute, microphone grant, recognition, or pending action approval; Escape remains distinct.
- Current HUD F4/Interrupt regressions, combined Automation menu picker/approval sequence and phase1 command exit propagation coverage.
- Incrementally update source manifest for exactly the changed text files and this report. Full manifest verification and CI remain required.

## Remaining master work (do not create separate PRs)
- Review current exact main and draft Windows, Ubuntu and Protocol CI; investigate current failures only. Do not equate older CI failures with current source bugs.
- Durable phone request nonce/replay protection across restart; measure/background large file rehash I/O; rich document fidelity only as required. Keep Sheets non-atomic disclosure, Gmail draft-only and approved permission boundaries.
- Complete all 30 genuine Windows acceptance targets using the existing CMD launchers and owner checklist; Google/voice/iPhone/CapCut/coding/restart and one-hour active measurements are not certified by source CI.
- Record actual evidence and owner-only blockers in #151, #138, #147. No extra PRs, no installation/packaging, no branch deletion, no force push, no main merge without owner approval.

## Windows owner steps
Run from the approved clean checkout through CMD: `git rev-parse HEAD`, `VERIFY_JARVIS.cmd --phase1`, `START_JARVIS_M.cmd --dev-data --smoke-test`, then `WINDOWS_LIVE_ACCEPTANCE.cmd --json windows-final-evidence.json` using a fresh filename. Follow BLUEPRINT_COMPLETION_OWNER_ACCEPTANCE_2026_12_02.md and FINAL_ENGINEERING_READINESS_2026_12_03.md. Confirm real HUD scaling and Tamil rendering, mic/Interrupt/Emergency Stop, approved Calculator/Notepad, Google consent, phone and native provider workflows. Never infer live PASS from a synthetic source check.

## Evidence limitations
The review uses the GitHub connector, current source files, exact PR diffs/metadata and existing coverage. A local Git clone was unavailable in this session, so no complete patch-equivalence scan or full suite was executed here. The draft's new tests must run in CI. The older heads are preserved for follow-up if an uncovered requirement is found. All release hardening and physical acceptance remain on this same master review.

## Master implementation follow-through
Durable replay, off-UI bounded verification, supported Docs styles/tab selection, OAuth race protection, CMD exit status and current source gates are recorded in [the master readiness record](MASTER_RELEASE_READINESS_2026_12_03.md). All subsequent work stays in #152. Historical limitations above describe the initial consolidation session.
