# Stage 9: Final validation and publication audit

Audit date: 4 December 2026.

The final portfolio supports a cross-sectional association between age and lower NREM slow-wave activity (SWA) in Sleep-EDF. It does not establish a difference in two-night ICC between log10(SWA) and slow-wave sleep percentage (SWS%). Computational checks passed within the recorded environment. The public release contains code, tests, English reports and aggregate result tables; individual-level derivatives and individual-point figures remain local.

## Results checked against the analysis outputs

The primary model includes 78 participants and 153 nights. The age coefficient is −0.0510192 log10(SWA) per decade (95% CI −0.0746858 to −0.0273526), adjusting for sex and night with a participant random intercept. Back-transformation gives 11.08% lower SWA per decade (95% CI 6.10% to 15.80% lower). This is a multiplicative contrast from a log-scale model, not an estimate of within-person aging or a direct arithmetic-mean power difference.

The paired analysis includes 75 participants and 150 nights. Unadjusted ICC(A,1) estimates are 0.7799 for log10(SWA) and 0.7796 for SWS%. The paired-bootstrap difference is +0.0003 (95% CI −0.1343 to +0.1285). Adjusted ICCs are 0.6912 and 0.7158, respectively; their difference interval also includes zero. Both modes used 5,000 subject-level draws with no failed draws. Similar point estimates do not establish equivalence.

All seven planned sensitivity slopes are negative. The Pz–Oz model retains its singular random-effects covariance warning. Residual negative-tail deviations, wide individual agreement limits, the age-coverage gap and the imprecise exploratory quadratic term remain in the [public scientific report](portfolio_public/report_en.md). None was removed to make the findings appear stronger.

## Historical clean replay

The local Stage 9 acceptance record describes a fresh-shell replay from raw EDF and source metadata through the manifest, feature extraction, locked sample and Stage 6–9 results. Approved pilot decisions, configuration and the completed Stage 5 ledger were reused as inputs. It was not a repeat of human adjudication or an independent cohort replication.

The publication audit independently checked the existing evidence:

| Check | Result |
| --- | --- |
| Original acceptance hashes | All controlled-input and listed artifact hashes matched before publication edits |
| Raw input integrity | All 306 Sleep Cassette EDF files and the source workbook matched saved pre-replay SHA-256 values |
| Epoch and nightly features | All 153 epoch CSVs and the nightly table matched the accepted Stage 4 run byte-for-byte |
| Locked inputs | Primary, paired, inclusion-audit and sample-flow tables matched the approved lock byte-for-byte |
| Original portfolio | All 12 artifact hashes matched; six tables matched the saved replay within rtol 1e−7 / atol 1e−9, and six figures matched by SHA-256 |
| Current project tests | 81 passed with the real-data root configured; no skips |

This publication audit also reran Stages 6, 7, 8 and 9 in a new temporary directory from the locked inputs and verified cached epochs. All six core tables passed the same numerical comparison and all six figures matched the original hashes. This is a new analysis replay, not a new full raw-to-feature run. The raw data, frozen configuration, original acceptance record and local portfolio were not overwritten.

## Review provenance and interpretation limits

The Stage 5 ledger records 84 user-reviewed nights, 68 delegated technical adjudications and one default retention. Three preliminary exclusions without reasons were revised with the earlier ledger archived. Representative signal checks and numerical recomputation are not exhaustive expert visual review. The retained narrow-band interference case remains sensitive to removal of its five largest-amplitude epochs; the diagnostic nightly SWA difference was about 10.4%. The right-window boundary case also remains disclosed. See the [Stage 5 audit](stage5_qc_audit_report_en.md).

The analysis uses one historical home-recording cohort, legacy R&K stages and bipolar derivations. The continuous age slope spans an unobserved 35–49 interval. Unmeasured confounding, sampling limitations and acquisition filtering restrict interpretation. This release makes no causal, clinical, independent-replication or measurement-equivalence claim.

## Publication changes

- Added a separate English public portfolio and this final validation report. The original Chinese reports, local English report and acceptance JSON remain intact as historical evidence.
- Published six unchanged aggregate tables. Their bytes match the accepted local tables. Individual-point figures, participant-level tables, bootstrap draws, review ledgers and machine-local logs were excluded from Git.
- Updated README links to public files and distinguished local full-replay prerequisites from a public-only checkout. Full figure comparison requires the unpublished complete reference portfolio.
- Included the Stage 6–9 implementation and its dependencies, including the existing aggregation options used for sensitivity analyses. Publication did not change the analysis sample, thresholds, estimators or result values.
- Added ignore rules for the remaining output and local-report directories. Only the reviewed file list is intended for the release.

The reachable `main` history was scanned for machine-local path and common credential patterns; no matches were found. Its previously committed pilot manifest contains public recording identifiers and technical inventory metadata, without age, sex or outcome values. Local application checkpoint refs are outside `main` and are not part of the branch push. At the remote preflight check, the repository had only `main`, no releases, no issues or pull requests, no Actions runs or artifacts, and no wiki. These are scoped publication checks, not a guarantee that automated pattern matching detects every possible disclosure.

## Published table hashes

| File in `portfolio_public/` | SHA-256 |
| --- | --- |
| age_effect.csv | `12bfbf2fe15cf2610d79e176f9acf39b5a2d0cca9f6aa837b6f9a7368e2e8994` |
| icc_summary.csv | `12956bb6c7bf6c8839e98b4699040a6a64d75af6ed2cb3fc36c8d0e320f6e175` |
| agreement.csv | `06e786141eb4a6afd6d1390bb4095c9dfb00207f76b8aad91857b4836a7cfa48` |
| sensitivity_matrix.csv | `d24f1357644604e16216369377ef53097184677ce0630823ccf051305f36da73` |
| age_difference_summary.csv | `121944c7a16db3d6a8f0915b551c214b9f1750dd825113511cdfe54972f984dc` |
| age_groups_descriptive.csv | `a7c53c36368fd603f8cbbd095ad038d5748fdd7de4a72ee1940a679f4a034417` |

## Reproduction boundary

Repository visibility remains private at the owner's request after disclosure that historical commit metadata contains a personal email address. No history rewrite or email-setting change was performed. The `portfolio_public` directory identifies the disclosure-filtered release contents; its name does not mean the repository has been made public.

Use the [README](../README.md) for environment and execution commands. Exact historical replay needs the original data and unpublished approval evidence, including the Stage 5 decision ledger. The public repository supports code inspection, tests and inspection of aggregate results, but is not a self-contained, one-command reproduction package. Environment-specific byte equality does not establish portability to every operating system or numerical library version.

Data attribution and source links are in the public scientific report. Public repository visibility does not itself grant a code reuse license; no separate code license has been selected. Any later analytical revision should preserve this result version and record the reason for the change.
