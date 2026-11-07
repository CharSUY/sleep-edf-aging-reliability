# Stage 2: Results-Blind Pilot and Measurement-Pipeline Validation

Initial pilot: 22 October 2026. Window correction and rerun: 24 October 2026.
Human review completed and recommendations approved: 7 November 2026.

**Conclusion: Stage 2 passed.** All 650 selected channel–epoch review items have a final decision: 621 pass, 29 fail, and none unresolved. The project owner approved the parameter recommendations below on 7 November. Their prospective implementation and configuration freeze belong to Stage 3 and are excluded from this release.

This English report accompanies the local Chinese report without replacing it. Historical run and test results are identified separately from release verification.

## 1. Scope and results blinding

The pilot evaluated the chain from annotations to sleep stages, EEG epochs, quality control (QC), power spectral density (PSD), slow-wave activity (SWA), and nightly summaries. It compared prespecified technical alternatives without accessing age, sex, or the primary age-model results. Results blinding refers to the primary association analysis; reviewers could see automated QC labels.

The fixed participant IDs were 00, 09, 10, 12, 20, 31, 52, and 63, comprising 15 nights. Selection used `numpy.default_rng(20261022)` to sample eight IDs without replacement from the sorted list of 78 participants, retaining all available nights. The roster was saved before SWA computation and was not changed in response to signal quality or SWA results. Participant 52 contributed one available night.

## 2. Main-sleep-window correction

The project owner reviewed SC4121E and determined that sleep immediately before LightsOff was continuous with the main sleep episode. Window v2 therefore applies a uniform rule: 12 hours defines the right-hand search limit after LightsOff; if the epoch containing LightsOff is already sleep, the search extends backwards through contiguous sleep to preceding wake or recording start. It stops at movement, unknown or unmapped labels, or a time gap, and flags the boundary for review.

This restored 94 consecutive 30-second epochs in SC4121E: 47.0 minutes of sleep, including 45.0 minutes of target NREM. The other 14 nights were unchanged. Original and corrected runs remain in separate local directories:

- Original: `outputs/stage2_pilot/instruction_full_pilot/`
- Corrected: `outputs/stage2_pilot/instruction_full_pilot_window_v2/`

## 3. Automated processing and software checks

All 15 corrected-run nights reached `PROCESSED_PENDING_REVIEW`; none failed processing. That status describes successful automated processing, not completion of human QC.

| Item | Recorded result |
| --- | ---: |
| Nights | 15 |
| Channel–epoch rows | 27,888 |
| Target-NREM channel–epoch rows | 16,764 |
| Automated rejections reviewed | 50 |
| Fixed-random automated acceptances reviewed | 600 |
| Review-image pages | 92 |
| Automated runtime | Approximately 97.7 seconds |

Tests covered window boundaries, annotation continuity, epoch length, hard QC, MAD scoring, Welch power scaling, and nightly aggregation. The Stage 2 record reported **52 passed, 1 skipped**; the skipped integration test required explicitly setting `EEG_SLEEP_DATA_ROOT`. The saved 15-night run provides separate real-data execution evidence. Release verification is documented below and does not include Stage 3 tests.

Linear extrapolation from the pilot gives approximately 16.6 minutes for 153 nights on the same machine. This is a rough estimate excluding human review and variable I/O costs.

## 4. Human review and adjudication

The local source ledger is `reports/stage2_manual_eeg_qc_review_ledger.csv`. The owner first completed individual review entries for all 50 automated rejections, then explicitly confirmed that the remaining 600 fixed-random automated acceptances had been reviewed and passed. A completion script filled only those 600 blank rows with the confirmed pass decision, reviewer, date, and batch-entry explanation. The original 50 entries were preserved.

Before/after snapshots, final decisions, cross-tabulations, adjusted nightly metrics and the completion summary are retained under `outputs/stage2_pilot/manual_review_completion_2026-11-07/`.

| Review state | Count |
| --- | ---: |
| Initial HUMAN_PASS | 621 |
| Initial HUMAN_FAIL | 28 |
| Initial HUMAN_UNCERTAIN | 1 |
| Separately adjudicated as HUMAN_FAIL | 1 |
| Final pass / fail / unresolved | 621 / 29 / 0 |

Ledger SHA-256 before completion:
`8bd751b7a22485aa3ef432dc52f771b9898686a8fcc5659bed223af02468bf35`

Ledger SHA-256 after completion:
`b5bb261cc69844dca308669001c631d5d77e53523926c86330193c70f38e8e3a`

## 5. Automated–human comparison

| Automated category | Human pass | Human fail | Total |
| --- | ---: | ---: | ---: |
| Fixed-random automated acceptances | 600 | 0 | 600 |
| high_log_ptp | 5 | 29 | 34 |
| qc_reference_unavailable | 16 | 0 | 16 |
| Total | 621 | 29 | 650 |

Raw agreement was 629/650 (96.77%). Because the review set deliberately included every automated rejection but only a sample of automated acceptances, this percentage is not an estimate of overall accuracy, sensitivity, or specificity.

Of 34 `high_log_ptp` flags, 29 (85.29%) were judged to contain measurement-relevant artefacts and five (14.71%) were judged acceptable physiological slow activity. No failures were found in the 600 sampled acceptances; this does not establish that every unreviewed accepted epoch was artefact-free.

All 16 `qc_reference_unavailable` items passed human review. An insufficient within-night × channel × stage reference is a computational limitation, not direct evidence of artefact.

## 6. Effect on nightly measurements

Restoring the 21 automated rejections that passed human review changed eight of 30 night × channel summaries. Across these channel-specific measurements, 10.5 minutes of target NREM were restored; each combination gained 0–2.0 minutes. This sum across channels must not be interpreted as 10.5 additional minutes of independent sleep time.

Relative to automated 6-MAD summaries, the median change in nightly log-SWA was zero and the largest absolute change was 0.004465 log10 units. All 30 combinations met each candidate minimum of 30, 60, and 90 minutes. At the 60-minute criterion, retained NREM ranged from 183.0 to 365.5 minutes.

The small effect on nightly medians does not invalidate the 21 specific false rejections. Final decisions still require traceable reasons.

## 7. Approved recommendations for Stage 3

**Main-sleep window.** Retain window v2, with right limit `min(LightsOff + 12 hours, recording duration)` and backwards extension through continuous sleep when LightsOff occurs within sleep. Stop at unknown/movement/unmapped labels or discontinuities and request boundary review. The identified left truncation was corrected without changing the other 14 nights.

**Amplitude QC.** Retain the upper-tail threshold of six raw MADs on log10 peak-to-peak amplitude within each night × channel × stage as a candidate artefact flag. Preserve auditable human override before final exclusion: five physiological epochs were incorrectly flagged in this pilot. Raw MAD here is the unscaled median absolute deviation.

**Unavailable MAD reference.** Prospectively retain target-NREM epochs that pass hard QC but lack an adequate MAD reference, preserve `qc_reference_unavailable`, and include the affected night in the full QC audit. This is a recommendation from the completed review. The released Stage 2 code retains its original screening behaviour so that the historical pilot remains reproducible; the prospective change is reserved for Stage 3.

**Minimum valid NREM.** Retain 60 minutes per night × channel. This is an analysis-eligibility rule, not a clinical definition of sufficient sleep.

**Welch estimator.** Retain four-second Hamming segments, two-second overlap, four-second FFT, constant detrending, density scaling, mean averaging, and integration over 0.75–4.5 Hz. The median nightly back-transformed SWA differences for two- and eight-second alternatives relative to four seconds were approximately +2.09% and −1.97%. The choice reflects the prespecified technical comparison and does not use an age-effect result.

## 8. Deviations and limitations

- No night failed automated processing. The window correction was recorded and old outputs were preserved.
- One uncertain human decision received a separate second review and fail adjudication; none remain unresolved.
- Human review is fallible research QC, not clinical EEG diagnosis or an error-free reference standard.
- Most sampled acceptance entries were recorded under the owner's explicit batch confirmation; they were not independently re-reviewed during publication preparation.
- Review pages exposed automated classifications, and there was no independent full double-blind review. Population classifier performance cannot be inferred from this design.
- Recommendations were based on waveform/PSD review, measurement checks, and prespecified technical comparisons while primary age results remained unavailable.

## 9. Exit gate and release contents

Stage 2 passed its documented requirements for alignment, units, band power, aggregation, corrected window boundaries, complete selected-epoch review, resolved uncertainty, and evidence-based parameter recommendations. The owner approved these recommendations on 7 November 2026. This stage did not run all 153 nights or fit the primary age model.

This release includes the pilot runner, four measurement modules and tests, window-comparison and review-ledger utilities, the original pilot configuration, the blinded roster, and this English report. Detailed local review records and waveform images remain local. Stage 3 configuration, freeze certificates, workflow validation and implementation changes are not part of this release. Chinese reports are retained for personal use.

### Release verification on 7 November 2026

The staged files were exported into a separate directory and tested with imports explicitly pointing to that release, rather than to the working directory containing Stage 3 edits. Result: **52 passed, 1 skipped in 1.45 seconds**. The skipped test requires the explicit real-data environment variable.

Stage 3 edits already existed in the local QC and aggregation modules and their tests. The release excludes those edits while leaving the working files intact. The released aggregation, staging, and spectral modules match the historical window-v2 source hashes exactly. The QC module was reconstructed to restore the historical missing-reference screening behaviour; its byte hash differs from the historical file. Its QC scores, centres, MADs, reference counts, pass flags, and reasons were compared against all **27,888** saved channel–epoch rows and matched. This verifies behaviour on the saved pilot, not byte identity or equivalence on all possible inputs. A new full raw-data pilot was not run for this publication step.

The final ledger hash and effective decision counts were checked against the completion summary. Machine-derived ledger fields matched the immutable review tables, and every referenced review image existed. This was a provenance check, not a new human interpretation of the EEG.

## 10. Reproduction

From the repository root, activate the environment defined in `environment.yml`, install the package with `python -m pip install -e . --no-deps`, and obtain Sleep-EDF Expanded 1.0.0 separately. Use a new output directory:

```bash
python scripts/03_run_pilot.py \
  --data-root "/path/to/sleep-edfx/1.0.0" \
  --manifest configs/pilot_manifest.csv \
  --selection configs/pilot_selection.json \
  --config configs/pilot.json \
  --output outputs/stage2_pilot/reproduction
python -m pytest -q -p no:cacheprovider
```

`pilot.json` intentionally retains `frozen: false` and `pilot_reviewed: false`, matching the historical run configuration. It is not the Stage 3 frozen analysis configuration. The roster and selection files were copied without changing their bytes; their hashes match the original provenance.

To create a new blank ledger for a new run, use `scripts/build_stage2_review_ledger.py`. Review the images and enter explicit decisions before using `scripts/finalize_stage2_manual_review.py`. The finalisation script can record a user-confirmed batch pass for blank entries; it must not be interpreted as performing human review automatically. Reproducing the historical adjusted summaries requires the original locally retained decisions.
