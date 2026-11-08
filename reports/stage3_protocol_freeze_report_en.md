# Stage 3: Protocol v1.0 and Configuration Freeze

Freeze date: 7 November 2026. Publication verification: 8 November 2026.
Status: **PASS, reviewed and approved by the project owner.**

## Scope and approval

Stage 3 converted the approved Stage 2 recommendations into one configuration and consistent implementation contracts before the primary age analysis. It did not itself run full-cohort extraction. The owner subsequently authorised Stage 4 and confirmed review of both stages on 8 November.

`configs/analysis.yaml` declares Protocol v1.0, `frozen: true`, `pilot_reviewed: true`, and reviewer identifier `user_manual_review`. The original draft is retained as `configs/analysis.draft.yaml`; `configs/analysis.freeze.json` records configuration and supporting-evidence hashes and `primary_results_visible_at_freeze: false`.

## Frozen specification

| Component | Specification |
| --- | --- |
| Sampling / epoch | 100 Hz; 30 seconds; 3,000 samples |
| EEG channels | Fpz–Cz and Pz–Oz; Fpz–Cz is primary |
| Target stages | N2, source R&K S3 and S4 |
| SWA band | 0.75–4.5 Hz |
| Main-sleep search | LightsOff + 12-hour right limit, bounded by recording duration; contiguous pre-LightsOff sleep backtracking |
| Backtracking stops | Wake, unknown/movement/unmapped stage, time gap, or recording start |
| Amplitude QC | Upper six raw MADs of log10 peak-to-peak amplitude within night × channel × stage; at least five reference epochs |
| High-amplitude flags | Exclude pending auditable human override |
| Unavailable MAD reference | Retain hard-QC-passing target-NREM epochs; preserve the flag for full QC audit |
| Minimum valid NREM | 60 minutes per night × channel |
| Welch | Four-second Hamming segments, two-second overlap, four-second FFT; constant detrend, density scaling, mean averaging |
| Nightly SWA | Median log10 SWA across accepted target-NREM epochs |
| SWS percentage | 100 × (S3 + S4) / (S1 + N2 + S3 + S4 + REM), independent of EEG QC |
| Random seed / planned bootstrap draws | 20261022 / 5,000 |

The missing-reference rule differs deliberately from the original Stage 2 automated screen: all 16 affected pilot channel–epochs passed human review. `qc.py` implements retention with a flag, and `aggregate.py` respects the resulting `qc_pass` field. `workflow.py` checks the configuration contract; corresponding tests protect the approved rules. The original `configs/pilot.json` remains unchanged.

## Freeze evidence and validation

| Artifact | SHA-256 at freeze |
| --- | --- |
| Draft configuration | `cd949fc52c71493396b7003659c976b3b3d4480e112d5192ee7728e5244cdfde` |
| Frozen configuration | `181b670415eb7d3a710f0e8028d3275190e816a6413811f64eb4074b4b34cb15` |
| Local Protocol v1.0 | `5252c203e67c37b9a0472ae9e75a8a45b0e4dd0e36f177ada8a3742162c3fcd1` |
| Local pilot report | `e9f8f82847f09763035bf161badd6726fe514e02d2725497349b3ab9efd09aca` |
| Local human-review ledger | `b5bb261cc69844dca308669001c631d5d77e53523926c86330193c70f38e8e3a` |
| Freeze certificate | `0edf49226ade0cbfea0bef6e2335d129391786dca9bfd502b79e8325f6c069f4` |

The original Stage 3 validation recorded 63 tests passed and one expected skip because the real-data environment variable was unset. Configuration loading with `frozen=True` passed. The human ledger contained 650 reviewed items, 621 final passes, 29 final failures, no unresolved decisions, and no age or sex fields.

On 8 November, the draft, configuration and all supporting hashes were recalculated and matched the certificate. The expanded Stage 3–4 suite passed all **66 tests**, including the real EDF check, with no skips. The original freeze artifacts were not rewritten during translation or publication.

## Public release and reproducibility boundary

This English report is a companion to the local Chinese documents, not a replacement for the exact files hashed at freeze. The public configuration retains relative references to the local Protocol, Chinese pilot report and detailed review ledger. Those source documents are intentionally not published in this release; their names in the configuration are identifiers, not absolute machine paths. The English Stage 2 and Stage 3 reports describe their scientific content, but are not byte-identical substitutes for the original evidence.

The public checkout supports code inspection, configuration validation and synthetic tests. The exact Stage 4 entry point also hashes the locally retained approval documents, so running it from a fresh public clone requires those original evidence files in addition to the dataset and manifest. This release therefore does not claim a self-contained, one-command reproduction of the historical run. A later independently approved reproduction needs its own evidence and certificate; it must not silently replace or rewrite this freeze.

The original freeze script rejects overwriting existing configuration/certificate files. Later scientific or technical changes must be versioned and recorded in the [protocol change log](protocol_change_log.md). The freeze does not establish final sample inclusion or any age-related result.
