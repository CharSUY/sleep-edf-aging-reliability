# Stage 1 Formal Manifest Audit

Audit date: 22 October 2026. Dataset: Sleep-EDF Expanded 1.0.0, Sleep Cassette.

## Decision and scope

**Stage 1 structural-validation gate: accepted with documented warnings.** All 153 records have reproducible identity, metadata, structural fields, and an explained status. No structural FAIL remains. The project may proceed to the results-blind pilot, where annotation clipping, unknown/movement labels, epoch alignment, and signal quality must be tested before feature extraction.

This is a technical data-readiness decision, not evidence of an age effect, physiological validity, or completion of the EEG analysis. No records were excluded or statuses changed by this audit. Protocol v0.2 remains unfrozen.

## Evidence and reproducibility

The original batch log records a complete 153-record run on 20 October 2026 at 12:12:43 local time. The saved manifest, final checkpoint, and logged output hash agree. On 22 October, the original batch entry point was rerun to separately named outputs. The new CSV is byte-for-byte identical to the saved manifest.

An additional audit rebuilt the record manifest from file discovery and the source metadata workbook, checked equality of all original fields in the formal manifest, re-read every PSG header and hypnogram, and compared every validation field. This independently verifies preservation and reproducibility, but reuses the existing validation function and therefore is not an independent implementation of all structural checks. Annotation timing and vocabulary were additionally inspected directly.

| Check | Result |
| --- | --- |
| Records / participants | 153 / 78 |
| Participants with two / one nights | 75 / 3 |
| Single-night participant IDs | 13, 36, 52 |
| Record and participant-night keys | Unique |
| Required metadata and original fields | Preserved; no missing age, sex, or lights-off values |
| File paths | Relative, without parent traversal; all referenced files exist |
| Sampling rate | 100 Hz in all 153 records |
| Channels | 7 in all records; both required EEG channels present |
| PSG duration | 61,200–86,400 seconds |
| Validation statuses | 3 PASS, 150 WARNING, 0 FAIL |
| PASS records | SC4481F, SC4482F, SC4572F |
| Annotation endpoint overrun | 0–25,200 seconds |
| Existing automated suite including real SC4001E | 14 passed in 0.63 s |

Hashes:

```text
record_manifest.csv
1a2b7855c799c3593511d33c44fec34ee3f75192360427e9609edb030259c67e
manifest.csv (also final checkpoint and audit batch rerun)
2b4fa7ff0e95d29e1b4d406ea7e436c2b09ab5a870f39b4769904c1880993d66
original stage1_edf_validation.log
6c2523b1fd8827ed59f0bc919bc64d1c16834bcf27c213767ce56835a95249ab
scripts/02_validate_manifest.py
6433a2566eef738266cd470306852a1928776db28b25ebe5e530212bea414563
src/eeg_sleep/edf_validation.py
b5d215f7960f629ed883e062b3c697f57d82c96337d5cb6f07a8c5b3420aaf6a
```

## Annotation warning review

All 150 WARNING statuses reflect annotation endpoints extending beyond the recorded PSG. There are 151 out-of-bounds annotation intervals: 150 labelled `Sleep stage ?` and one labelled `Sleep stage W`. Thus the warnings must not all be described as entirely out-of-record unknown intervals.

Five intervals start within the PSG and extend beyond its endpoint:

| Record | Label | Onset (s) | Duration (s) | PSG endpoint (s) |
| --- | --- | ---: | ---: | ---: |
| SC4012E | Sleep stage ? | 85,440 | 960 | 85,500 |
| SC4121E | Sleep stage ? | 80,790 | 5,610 | 83,580 |
| SC4362F | Sleep stage W | 52,380 | 30,720 | 67,980 |
| SC4412E | Sleep stage ? | 82,950 | 3,450 | 85,740 |
| SC4431E | Sleep stage ? | 81,690 | 4,710 | 84,300 |

All observed labels belonged to the expected vocabulary: W, 1, 2, 3, 4, R, ?, and Movement time. Counts of annotation intervals were respectively 3,698; 5,944; 6,378; 3,538; 1,015; 1,560; 174; and 123. These are interval counts, not epoch counts or sleep durations. No negative onsets, nonpositive durations, inter-annotation gaps or overlaps, or onsets off the 30-second grid were detected.

Pilot handoff requirements:

- Intersect annotation intervals with the recorded PSG interval; do not pad or invent EEG beyond its endpoint.
- Preserve valid in-record portions of crossing intervals, particularly Wake in SC4362F; do not delete an entire interval just because its endpoint overruns.
- Retain explicit unknown and movement identities until the documented stage-mapping rules are applied; do not relabel them as sleep.
- Test these boundary cases separately from the prespecified participant pilot selection. Do not replace pilot participants to obtain cleaner data.
- Keep all 153 records at this intake stage. Signal-quality exclusions belong to subsequent prespecified QC.

## Code review and limits

The batch script validates full input counts and unique keys, rejects existing output/log/checkpoint filenames, prevents writes into the raw-data directory, saves checkpoints every 20 rows and at completion, and records input/output hashes. Individual OSError/ValueError failures become explicit FAIL rows. Unexpected exceptions stop the run. Checkpointing does not implement automatic resume. Early argument/input errors occur before logging setup and should be retained from terminal output.

Current tests cover the single-record validator and intake modules. The successful 153-record rerun exercises the batch success path; injected batch error/checkpoint recovery tests were not performed. No waveform-quality audit, epoch construction, full raw-file checksum sweep, or per-file hardware-filter review was performed in this audit. These limitations must not be interpreted as completed EEG preprocessing.

## Reproduction and local evidence

Run from the project root in the `eeg-sleep` environment. Replace the quoted example path with the local dataset root. Choose new output names for subsequent runs.

```bash
python scripts/audit_stage1_manifest.py \
  --data-root "/path/to/sleep-edfx/1.0.0" \
  --output outputs/logs/stage1_audit_new.json
python scripts/02_validate_manifest.py \
  --data-root "/path/to/sleep-edfx/1.0.0" \
  --input outputs/derived/record_manifest.csv \
  --output outputs/derived/manifest_new.csv \
  --log outputs/logs/stage1_batch_new.log
```

Local evidence retained under the existing ignore rules:

- `outputs/logs/stage1_edf_validation.log`: original runtime log.
- `outputs/logs/stage1_audit_2026-10-22.json`: structured audit evidence, hashes, versions, and timing findings.
- `outputs/logs/stage1_batch_rerun_2026-10-22.log`: actual audit rerun log.
- `outputs/derived/manifest_audit_2026-10-22.csv` and its checkpoint: separate regenerated outputs.

Original data and original manifest/log files were preserved.
