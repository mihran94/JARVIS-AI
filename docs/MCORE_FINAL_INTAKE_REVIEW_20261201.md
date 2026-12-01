# M-CORE final delivery intake — 2026-12-01

Project owner and author: M. Mihran.

**Disposition: source import BLOCKED pending integration fixes and validation.** This commit records review evidence only; it is not the final source import or release approval.

## Reviewed inputs and repository base

- Uploaded package: `JARVIS_M_CORE_FINAL_COMPLETE_M_Mihran.zip`.
- Reviewed source directory: `01_SOURCE/`.
- Existing GitHub main: `8204043a3294b925834488a8cb51af6a73edd646`.
- Draft PR #140: `3d1b4215400fe621a77fea8469265b7b96cb8afc` (stacked on #139). This review branch starts at that known remote commit, not main.
- The previous package's baseline metadata identifies candidate `4c5edca2f16b349a80504e601777389f598d662f`; the GitHub commit lookup did not resolve that candidate. Reconstruct the intended delta against #140 and preserve newer work; do not copy the full archive over the live tree.
- The separate Windows live-tree report concerns `acceptance/pr117-121` at `6f10cd1`, with additional working-tree changes. Its 2,014 reported passing tests are not evidence that this uploaded archive passes on Windows.

## Direct checks on the final archive

| Check | Result |
|---|---|
| ZIP CRC, traversal/symlink and case-folded duplicate-path checks | Pass; 879 archive members |
| Source tree files | 802 |
| Python/pyw AST syntax | 442 parsed; 0 syntax errors |
| SHA-256 manifest | All 801 listed source files matched |
| Delta vs previous complete upgraded ZIP | 15 new, 13 modified, 0 removed source files |
| Delta vs initial MiniMax source ZIP | 47 new, 13 modified, 0 removed source files |
| Limited credential-pattern/filename screening | Hits were test fixtures/markers; no candidate private-key/database/.env filenames found; not a comprehensive secret audit |
| Six new, Qt-free test modules | 79 passed, 0 failed (independently run) |
| Full GUI / Windows / provider / physical phone acceptance | NOT RUN in this review |

Independent test command (isolated temporary home, plugin auto-loading disabled):
```sh
python -m pytest --noconftest -q -p no:cacheprovider tests/test_mcore_control_binding.py tests/test_mcore_integration.py tests/test_security_audit_log.py tests/test_session_marker.py tests/test_phone_task_review.py tests/test_robotics_sensors_navigation.py
```

The package's own report states 1,710 passed, 38 failures, 75 collection errors and 10 skipped. It attributes the failures/errors to missing PySide6. PySide6 is also unavailable in this review environment. The full report was not independently reproduced; a missing dependency is not proof that the blocked GUI tests would pass.

## Release-blocking findings reproduced independently

1. **Phone approval cannot open for some ordinary desktop launches.** `security/policy.py` defines `Action.digest` with an empty default. `desktop/app.py` passes that digest as `task_id` when opening a phone review. `remote/review.py` requires a nonblank task id, and `open_phone_review` catches the resulting exception and returns None. Reproduced with the actual extracted app method, real ReviewStore, paired synthetic device and a standard launch Action. No actual application was opened.
2. **Approved phone action is not applied.** `remote/review.py:digest_of` derives a separate digest from destination, prompt, attachments and output path; `desktop/app.py:apply_phone_review_decisions` compares that digest against the unrelated desktop Action.digest. Using the actual app methods and real review store with a synthetic CapCut action, the phone approval was accepted but the desktop applied count was 0 and the execution callback was never called. Fix the explicit mapping between unique pending task ID, action version, policy ticket, exact action identity and review ID. Do not remove the identity guard to make the test pass.
3. **Missing version accepted.** `ReviewStore.decide` checks the version only when it is nonempty. The server defaults a missing version to an empty string. A synthetic request for version v9 accepted an approve with no version supplied. Require explicit matching version and revalidate the current review, expiry, peer revocation and one-use authority at dispatch; test duplicate/replaced/stale/expired approvals, stop and resume.

The six new test modules pass but do not prove these real app integration paths. Add regression tests using the actual desktop wiring, not just stand-in widget contracts and review stores.

## Next acceptance gates

- Reconcile the candidate delta with the actual remote draft and the separately reported Windows live-tree work. Preserve the existing source and launcher changes. No merge to main.
- Fix the review wiring and exact authority/version behavior; rerun the six modules plus new regression tests, then the full approved Python 3.12/PySide6 suite.
- Check all 38 actual HUD controls, real microphone/speaker state, same-profile continuous-listening CPU measurements, one complete approved Gemini or ChatGPT browser task, verified artifact download and actual paired-phone review/Stop.
- Review workflow changes and secret scan before source push. Keep private user data, credentials, local history and machine-specific launcher paths out of the public repository.
- Prepare the source import on a separate development branch and draft PR once the blockers are addressed; no installer, EXE, APK, PC installation or physical robot movement without owner approval.

This review environment could not resolve github.com from the shell, so no direct git clone/push or full archive import was performed. The GitHub connector published this review record only.
