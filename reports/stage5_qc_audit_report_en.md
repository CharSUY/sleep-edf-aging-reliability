# Stage 5: Night-level QC audit and sample lock

Lock and publication audit date: 4 December 2026.

The locked primary sample contains 153 nights from 78 participants. The paired sample contains 150 nights from 75 participants. No whole night was excluded. This is a technical sample-lock result, not evidence that every retained epoch is artefact-free.

## Selection and review provenance

All 151 non-SUCCESS nights required review. No night exceeded the predefined 20% target-NREM rejection threshold. With frozen seed 20261022, one of the two remaining nights, SC4482F, was selected for review; SC4481F was retained by the default rule. The random sample size was rounded up from 10% of the remaining nights.

The final ledger distinguishes 84 nights marked `project_user_review`, 68 marked `Codex_delegated_technical_review`, and one default retention. The local audit records that the owner confirmed the first 84 recommendations and delegated technical adjudication of the remaining 68. These are not 152 independently completed expert visual reviews. The pre-adjudication ledger is preserved locally: 65 pending decisions and three exclusions without documented reasons were changed to retention through the delegated review.

Review figures omit age and sex. Demographics were used separately for technical selection summaries, so this is not a claim that the entire workflow was blinded. Initial evidence figures used deterministic epoch selection; supplemental review examined representative raw segments. Numerical recomputation across epochs does not constitute visual inspection of every epoch.

## Technical evidence and limitations

The saved assisted-review report describes checks of all 152 required-review nights: valid windows, epoch alignment, no clipped epochs within the main window, and 83.5–468.5 minutes of valid NREM. The maximum target-NREM rejection fraction was 4.1056%. Unknown and movement labels remained outside target NREM. Retained epochs lacking a median absolute deviation (MAD) reference were flagged under the frozen rule.

For the 68 delegated nights, the saved diagnostic audit reports raw-signal checks and recomputation of retained-epoch slow-wave activity (SWA). Omitting missing-reference epochs as a diagnostic changed nightly median log10(SWA) by at most 0.00447 in absolute value. Low-pass checks were diagnostic only; the frozen measurement inputs were not filtered or replaced.

Three adjudications require explicit qualification:

| Record | Decision and remaining limitation |
| --- | --- |
| SC4191E | Retained under the frozen 12-hour window. The boundary cuts through N2; another 1.5 minutes of annotated sleep occurs in the next hour. Valid NREM is 468.5 minutes. |
| SC4721E | Retained with 163.5 minutes of valid NREM and 14 rejected target epochs. Removing the five largest retained peak-to-peak epochs in a diagnostic changed nightly median log10(SWA) by 0.00079. This does not prove that all retained bursts are physiological. |
| SC4762E | Retained with 83.5 minutes of valid NREM despite primary-channel narrow-band interference near 49.75 Hz. Diagnostic 15, 25 and 35 Hz low-pass comparisons changed individual retained-epoch log10(SWA) by at most 0.00129. Removing the five largest peak-to-peak epochs reduced the nightly median by 0.04748 log10 units, approximately 10.4% on the power scale. This flags amplitude sensitivity without establishing an artefact cause. |

These diagnostic results come from the saved delegated-review evidence; the publication audit did not repeat the raw-signal diagnostic analysis or expert visual review. No frozen window, QC threshold, SWA band or aggregation rule was changed for publication.

## Sample flow

| Step | Participants | Nights |
| --- | ---: | ---: |
| Stage 4 input | 78 | 153 |
| Technically eligible | 78 | 153 |
| Primary sample | 78 | 153 |
| Paired sample | 75 | 150 |

Three participants contribute only one available night and remain in the primary sample. Every paired participant has nights 1 and 2. Retention is 100% in each observed age-band and sex-by-night group; this does not establish absence of epoch-level selection effects or population sampling bias. Nights are repeated measurements, not 153 independent participants.

## Publication verification

The publication audit verified the locked provenance input and source hashes, ledger decisions and reviewer counts, unique participant-night keys, and the primary and paired denominators. The existing project tests passed with the real Sleep-EDF data root: 70 passed, no skips. Five synthetic regression cases were then added for pending decisions, missing evidence, changed feature hashes, invalid exclusion reasons and exclusion reasons attached to kept nights. The final suite passed: **75 passed, no skips**. The sample-lock command was rerun in a separate temporary directory; all seven substantive artifacts matched the existing lock byte-for-byte. Review-image hashes and demographic-omission flags in their context files were also verified. The original lock and review evidence were not overwritten.

The Stage 5 lock provenance records `major_age_results_computed=false`. Stage 6 files exist locally at publication time but are outside this release and were not used to alter Stage 5 decisions. This release does not claim that age modelling has never subsequently occurred.

| Artifact | SHA-256 |
| --- | --- |
| Frozen configuration | `181b670415eb7d3a710f0e8028d3275190e816a6413811f64eb4074b4b34cb15` |
| Stage 4 nightly input | `75666b6be3f36a205d07b31d40a0fdcdbab67480a81f02e52ff0f212eb27ec4d` |
| Final review ledger | `0bf288cd0f617f2da329231c79e78dccb7065a39970c7b5516a984f7420f27d7` |
| Delegated diagnostics | `d436b474199895a17fab40d12b3298bca1e69f669732f187edda2d251f80a656` |
| Primary input / inclusion audit | `3d74f45b0d049186e926b6556bd1b7ad77bb2fa5d7e927d66ad6e642456904e4` |
| Paired input | `545ca5c590a22f8e0af331c9d24474b0f512013cbc82159f12bd1a9be28ea125` |
| Sample flow CSV | `0fe54775c09419f7e21eedac57d8acceffea769ef85538b7ada1cb74161152a6` |
| Original lock provenance | `497a9d3615eb87786487a005f899c0429fb24451392ff4d861fb82c06cdf30a2` |

## Release contents and reproduction limits

This release publishes the Stage 5 audit and review-rendering scripts, review module, tests and this English report. Chinese reports, individual-level tables, review images and ledgers, detailed diagnostic outputs, and machine-local provenance remain local and ignored by Git. Historical handoff reports describe earlier pending states, not the final lock.

The public repository does not contain the original decision ledger or the supplemental diagnostic scripts archived with local evidence. It therefore does not independently reproduce adjudication from a fresh clone. Reproducing the sample-lock outputs requires the exact Stage 4 nightly table, frozen configuration and completed review ledger identified above. With those files available, run from the repository root in the project environment, using a new output directory:

```bash
python scripts/05_qc_audit.py lock \
  --features outputs/stage4_full_v1_2026-11-07 \
  --config configs/analysis.yaml \
  --review outputs/stage5_audit_v1_2026-11-08/review.csv \
  --output outputs/stage5_lock_reproduction
```

Full upstream reproduction also retains the prerequisites documented in the [Stage 3 report](stage3_protocol_freeze_report_en.md). Any later change to the locked sample requires an explicit deviation record and a new version, not replacement of this lock.
