# Stage 1 Audit Work Log — 22 October 2026

This human-written record summarises today's verification. It is separate from the original 20 October batch runtime log.

1. Inspected the batch script, single-record validator, existing tests, saved manifest, checkpoint and original log. Verified that original input/output hashes still match.
2. Ran the existing test suite with `PYTHONDONTWRITEBYTECODE=1`, `EEG_SLEEP_DATA_ROOT` set to the local dataset root, and `python -m pytest -p no:cacheprovider -q`. Result: **14 passed in 0.63 seconds**, including the real SC4001E integration test; no skipped tests.
3. Added `scripts/audit_stage1_manifest.py`. Its first audit attempt stopped because Excel time objects and CSV time strings had different dtypes. Normalised the newly reconstructed table through its CSV representation before comparison. This changed only the new audit code; no source data or saved manifest was changed.
4. Re-ran the audit successfully: all 153 original records and every saved validation field reproduced. Structured evidence was saved at `outputs/logs/stage1_audit_2026-10-22.json` (UTC timestamp 2026-10-22T10:53:17.365881+00:00).
5. Executed the user's batch script with new output/log names at 18:53:37–18:53:38 UTC+08:00. Compared regenerated and original CSV files with `cmp`; exit code 0 confirmed byte equality. Original files were not overwritten.
6. Inspected all annotation boundaries and documented five crossing intervals and the Wake overrun in SC4362F. Accepted the structural gate with documented warnings and explicit pilot handoff requirements; no scientific result was calculated.
7. Updated local Protocol/Instruction progress notes and prepared the English audit report, this work log, the batch script and reusable audit script for a selective local Git commit. Existing local teaching manuals and older untracked reports were left outside this commit.

Environment used for this audit: Python from the project `eeg-sleep` environment; MNE 1.13.2, Pandas 3.0.5, NumPy 2.4.6. The full environment declaration remains in `environment.yml`.

At pre-commit review, `main` pointed to `2aa7835` and no remote was configured. A local commit is therefore the available delivery; GitHub synchronisation requires the user's target repository URL. Raw data, generated CSVs, machine-specific JSON and runtime logs remain excluded by `.gitignore`; the shareable report preserves their checksums and findings.
