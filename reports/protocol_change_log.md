# Protocol Change Log

## Protocol v1.0 freeze — 2026-11-07

### Authorization and blinding

- Reviewer identifier: `user_manual_review`.
- Authorization: the user explicitly approved all recommendations in section 7 of `reports/pilot_qc_report.md`.
- Primary age results visible at freeze: **No**.
- Git upload or push performed: **No**.
- Stage 4 full-cohort processing performed: **No**.

### Evidence used

- Fixed results-blind pilot: 8 participants, 15 nights, seed `20261022`.
- Completed review ledger: 650 channel-epochs; effective final decisions were 621 pass, 29 fail, and 0 unresolved.
- Machine-review findings: 29/34 `high_log_ptp` flags were final human failures; 5/34 were human passes; 16/16 `qc_reference_unavailable` epochs were human passes; 600/600 fixed-random automated accepts were human passes.
- Window-v2 corrected SC4121E without changing the other 14 pilot nights.
- Approved evidence and limitations are recorded in `reports/pilot_qc_report.md` and `reports/stage2_manual_eeg_qc_review_standard.md`.

### Frozen changes

| Item | Protocol v0.2 / pilot state | Protocol v1.0 | Evidence and rationale |
| --- | --- | --- | --- |
| Protocol status | Working draft, unfrozen | v1.0 frozen | User approved Stage 2 recommendations before primary results |
| Main-sleep window | Candidate 12 h after LightsOff | Right limit `min(LightsOff+12 h, duration)` plus contiguous pre-LightsOff sleep backtrack; stop at W, MOVEMENT, UNKNOWN, UNMAPPED, gap, or recording start | SC4121E recovered 47.0 min sleep; other 14 nights unchanged |
| Adaptive amplitude QC | Candidate upper 6 raw MAD | night×channel×stage upper 6 raw MAD, minimum 5 reference epochs | 29/34 high flags confirmed failures; 600 sampled accepts passed |
| `high_log_ptp` action | Automatic pilot rejection pending review | Exclude pending auditable human override | Five pilot flags were acceptable physiologic slow waves |
| Missing MAD reference | Rejected as `qc_reference_unavailable` in the pilot implementation | Retain when hard QC passes, keep the flag, send affected night to full QC audit | 16/16 affected pilot epochs passed manual review |
| Minimum valid NREM | Candidate 60 min | 60 min per night×channel | All 30 pilot night×channel combinations remained eligible; minimum 183.0 min |
| Welch | Candidate 4 s Hamming / 2 s overlap | 4 s Hamming, 2 s overlap, 4 s FFT, constant detrend, density scaling, mean average | Synthetic power tests passed; 2 s and 8 s comparisons were small and retained as technical evidence |
| Night SWA | Candidate median of epoch log-SWA | Median `log10(SWA)` across accepted N2+S3+S4 epochs | Robust aggregation already validated in pilot |
| SWS% denominator | Candidate all valid sleep stages | S1+N2+S3+S4+REM, independent of EEG QC | Preserves stage-based sleep architecture denominator |
| Random seed | Pilot seed `20261022` | `20261022` | Preserves the approved results-blind sampling origin |
| Bootstrap draws | Planned 5000 | 5000 | Prespecified reliability setting; not informed by results |

### Implementation synchronization

- `src/eeg_sleep/qc.py`: hard-pass target-NREM epochs with unavailable MAD references now pass automated QC while retaining `qc_reference_unavailable`.
- `src/eeg_sleep/aggregate.py`: night aggregation now respects the finalized `qc_pass` field, allowing the approved missing-reference rule to propagate.
- `src/eeg_sleep/workflow.py`: validates the complete frozen configuration, including the window rule, missing-reference action, Welch details, seed, and bootstrap count.
- `tests/test_qc.py`, `tests/test_aggregate.py`, and `tests/test_workflow.py`: protect the approved behavior and reject silent configuration drift.
- `configs/pilot.json` remains unchanged as the exact candidate configuration referenced by the immutable Stage 2 provenance (`SHA-256 1fdfcc8f7c69955fceafb7bfeea24e58784565f407ac55c7c477e6f8ab8e177a`).

### Freeze hashes

| Artifact | SHA-256 |
| --- | --- |
| Protocol v1.0 | `5252c203e67c37b9a0472ae9e75a8a45b0e4dd0e36f177ada8a3742162c3fcd1` |
| Instruction, unchanged | `468df7baf26cc1823ac4863cc90e3a14616e4d883543ac180a7f9c2e3307bebc` |
| Draft configuration | `cd949fc52c71493396b7003659c976b3b3d4480e112d5192ee7728e5244cdfde` |
| Frozen configuration | `181b670415eb7d3a710f0e8028d3275190e816a6413811f64eb4074b4b34cb15` |
| Pilot report at freeze | `e9f8f82847f09763035bf161badd6726fe514e02d2725497349b3ab9efd09aca` |
| Completed review ledger | `b5bb261cc69844dca308669001c631d5d77e53523926c86330193c70f38e8e3a` |
| `qc.py` | `7abef179dc91716ff9555a36c5de47abdf508b4d26ce39579ce017ef677f09e0` |
| `aggregate.py` | `13b7f46c9b5d307b8668a702be002ced4642e1921151e87e9b88117cb17f8e5d` |
| `workflow.py` | `c1b2a1a0a3e44052f84e1ccaacab8f420d47a6d1d836291c130fce16a2a69992` |

The machine-readable certificate is `configs/analysis.freeze.json`. Any later technical correction must create a new configuration version and a new change-log entry; v1.0 artifacts must not be overwritten.
