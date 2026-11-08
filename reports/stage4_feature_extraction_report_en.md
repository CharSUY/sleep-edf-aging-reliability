# Stage 4: Full-Cohort Feature Extraction and Measurement Audit

Execution date: 7 November 2026. Owner review and publication verification: 8 November 2026.
Status: **PASS for the Stage 4 extraction gate; Stage 5 QC and sample locking remain pending.**

## Scope

The frozen Protocol v1.0 configuration was applied to all 153 Sleep Cassette nights from 78 participants. The pipeline generated measurements for both EEG channels and primary-channel (Fpz–Cz) nightly summaries. It did not fit an age model, calculate age coefficients or significance, or lock the analysis sample. Night-level output contains age and sex metadata for later analysis; this does not imply that an age effect was estimated.

Two full runs were written to separate directories without overwriting the pilot or original data:

- `outputs/stage4_full_v1_2026-11-07/`
- `outputs/stage4_full_v1_rerun_2026-11-07/`

`scripts/04_extract_features.py` calls `pipeline.py`, which uses the approved staging, QC, spectral and aggregation modules. Window v2 and retention of hard-pass epochs lacking a MAD reference are implemented consistently with the frozen configuration. Older instructional examples were not treated as overriding that configuration.

## Extraction results

| Item | Result |
| --- | ---: |
| Nights / participants | 153 / 78 |
| Unique record and participant–night keys | 153 each |
| Epoch CSV files | 153 |
| Channel–epoch rows | 290,120 |
| SUCCESS / WARNING / EXCLUDED / FAIL | 2 / 151 / 0 / 0 |
| Nights meeting primary-channel 60-minute criterion | 153 / 153 |
| Valid primary-channel NREM range | 83.5–468.5 minutes |
| First-run time | 313.268 seconds, approximately 5.22 minutes |

Every saved epoch has 3,000 samples. Hard-QC-passing epochs have finite positive SWA, and the composite record/channel/epoch/onset keys are unique. Record, participant and night identities agree between epoch files and the nightly table. These checks establish technical consistency, not final artefact-free data or final inclusion.

## QC findings

| Automated reason across both channels | Rows |
| --- | ---: |
| accepted | 160,135 |
| outside_target_nrem | 129,050 |
| high_log_ptp | 837 |
| qc_reference_unavailable | 98 |
| hard_failure | 0 |

The following night-level warning counts overlap:

| Warning | Nights |
| --- | ---: |
| Stage 1 annotation endpoint overrun | 150 |
| Unknown or movement stage in main window | 47 |
| Unavailable primary-channel MAD reference | 24 |
| Sleep reaches the 12-hour right limit | 1 |

Annotation overrun warnings were retained from Stage 1. The pipeline uses complete epochs within the recording and does not invent signal outside it. Unknown and movement stages retain their identities and are not target NREM. Missing-reference epochs are retained with flags under the approved rule. All 151 WARNING nights require Stage 5 audit; WARNING is not an automatic exclusion.

### Right-boundary case: SC4191E

SC4191E is the sole record with `sleep_at_right_boundary=true`. Its annotations contain another 1.5 minutes of sleep during the hour after the 12-hour limit. It has 468.5 minutes of valid primary-channel NREM and meets the numerical threshold, but the truncation must be reviewed separately in Stage 5. Stage 4 did not change the frozen window or silently exclude this night.

### Continuous-sleep backtracking

Seven nights used the frozen left-backtracking rule: SC4121E, SC4332F, SC4482F, SC4612E, SC4621E, SC4651E, and SC4811G. Backtracking ranged from 2.0 to 49.0 minutes; SC4121E recovered 47.0 minutes. No night raised `left_boundary_review_required`.

## Pilot comparison and rerun evidence

The saved Stage 4 audit compared all 15 window-v2 pilot nights at the epoch level. Row identities, stages, SWA, log-SWA, peak-to-peak amplitude, maximum adjacent-sample difference, QC centre, MAD, score and reason matched exactly. Sixteen `qc_pass` values in SC4092E and SC4201E changed from false to true, all corresponding to the approved missing-reference retention rule. This was the intended Stage 3 change, not signal or threshold drift.

Both full runs produced the same nightly CSV SHA-256 and identical hashes for all 153 epoch CSVs. Status, eligibility, warning reasons and measurements therefore agreed byte-for-byte in those files.

| First-run artifact | SHA-256 |
| --- | --- |
| night_metrics.csv | `75666b6be3f36a205d07b31d40a0fdcdbab67480a81f02e52ff0f212eb27ec4d` |
| provenance.json | `e86750b2d51cb45756dd42ec871d7175aedd521aa6a6166025864b19fb93b915` |
| stage4_audit.json | `31464f9fdcdb5280ad45698ab13cd6730a9dc6569c0805406e6b5fa8fda9bacd` |
| epoch_file_hashes.csv | `e1107201ee8944ee46db78a933be3eb3a945c3f7e75b9fcd7fb2c0486b3beb0b` |
| rerun_comparison.json | `08a6644c9b6d5185eaf22d05285583a78f4b6263ad3026ebe482c6c0e43bf4e8` |
| rerun_epoch_hash_comparison.csv | `dc8bd172658eca95dcb8b457afac6a6f4baf087bd3a411c9e3777f6ec7882da1` |

## Publication verification on 8 November

The project environment passed **66 tests in 2.93 seconds**, with no skips, after explicitly setting the real-data root. Current frozen inputs and every source hash recorded in the full-run provenance matched. All 153 saved epoch hashes were recomputed and matched both the audit inventory and the second run. Nightly CSV hashes also matched. Epoch sample counts, identity, key uniqueness, positive finite power, QC counts and summary eligibility were independently rechecked from the saved outputs.

This publication check did not execute a third full extraction or repeat manual waveform review. The saved pilot comparison and historical runtime remain evidence from the original audit, not new observations from this check.

The exact staged release was also exported to a separate directory, with Python imports explicitly pointing to that copy. All **66 tests passed in 2.09 seconds** there, including the real-data check. This confirms that the tests do not depend on untracked local code or the unpublished approval documents; it does not remove the historical extraction prerequisites described below.

## Release contents and reproduction

Published artifacts include source code, tests, the original frozen configuration and certificate, the English change log, and English stage reports. Chinese reports remain local. Participant-level nightly tables, detailed epoch measurements, raw data, runtime logs and machine-local provenance remain excluded from Git. The aggregate findings and hashes above provide a public record without uploading those tables.

The exact historical extraction requires the local approval documents referenced by the frozen configuration as well as the source data and formal manifest. See the [Stage 3 report](stage3_protocol_freeze_report_en.md) for this reproducibility limitation. With those prerequisites available, use the project environment and a new output directory:

```bash
python scripts/04_extract_features.py \
  --manifest outputs/derived/manifest.csv \
  --data-root "/path/to/sleep-edfx/1.0.0" \
  --config configs/analysis.yaml \
  --output outputs/stage4_reproduction
```

All nights have explicit status and no FAIL remains. The owner has approved Stage 4. The next task is Stage 5 full-cohort QC, including all warning categories and SC4191E's right-boundary case, before sample locking or age/reliability inference.
