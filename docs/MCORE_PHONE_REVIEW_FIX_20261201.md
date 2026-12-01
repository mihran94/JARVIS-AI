# Phone review integration fix — candidate patch

The attached patch is for the uploaded JARVIS_M_CORE_FINAL_COMPLETE_M_Mihran.zip candidate, not an already integrated change to PR #140.

Original ZIP SHA-256: 65cffb707ee273186a3e8b20c78e1021f70faa4a74c8b9b5f0e7a2f2de72f7cb
Uncompressed code patch SHA-256: 200018532f97a79f13c34f90fb6c895eac3459b292ce5127802cf97a11a4689e

Fixes unique task/version IDs, exact pending proposal identity, mandatory version, one-use approval, expiry/revocation/retirement checks, Stop/Resume and shutdown handling. Adds actual desktop-method regression tests with synthetic UI/OS calls.

Validation on the candidate: 128 targeted tests passed; 443 Python files parsed without syntax errors; regenerated source manifest matches 802 files. Windows GUI, physical phone, live provider and full suite NOT RUN. PySide6 unavailable. Direct git connection unavailable. Remote draft #140 does not contain the candidate phone-review modules, so this is a staged patch, not a direct app source merge.

After extracting the original verified candidate, enter 01_SOURCE, decompress the patch and run git apply --check before applying. Regenerate docs/SOURCE_INTEGRITY.sha256 using python scripts/source_manifest.py. Reconcile the candidate with the actual current remote tree before importing, retain all existing changes, then run full GUI/Windows tests. Do not merge main or install software without approval.
