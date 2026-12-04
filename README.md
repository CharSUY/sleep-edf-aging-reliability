# Sleep-EDF: age, NREM slow-wave activity, and two-night reliability

This project estimates the association of age with NREM slow-wave activity (SWA) and compares two-night reliability and agreement for SWA and slow-wave sleep percentage (SWS%). The primary analysis uses 78 participants and 153 nights. The paired analysis uses 75 participants and 150 nights.

In the adjusted model, SWA was 11.08% lower per 10 years greater age (95% CI 6.10% to 15.80% lower). The unadjusted ICC(A,1) was approximately 0.780 for both measures; SWA reliability was calculated on the log10 scale. The ICC difference was +0.0003 (95% bootstrap CI −0.1343 to +0.1285), which does not establish equivalence or superiority. This is a cross-sectional reanalysis of one historical cohort. See the [English report](reports/portfolio_public/report_en.md). Chinese reports and the complete local portfolio are retained outside version control.

## Data, environment and controlled inputs

Download [Sleep-EDF Expanded v1.0.0](https://physionet.org/content/sleep-edfx/1.0.0/). Place the sleep-cassette directory and SC-subjects.xls at the dataset root. Use the Sleep Cassette subset and keep the dataset read-only outside Git.

Run `conda env create -f environment.yml`, then `conda activate eeg-sleep` and `python -m pip install -e . --no-deps` from the repository root. The Apple Silicon explicit environment is in explicit-osx-arm64.txt. Exact rerun evidence applies to the recorded environment.

A full replay also requires the approved configuration, the frozen Protocol and pilot evidence it references, the approved Stage 5 ledger, and the Stage 4 epoch hash list. Local review evidence and participant-level derivatives are controlled inputs. A public-only checkout requires access to the corresponding reviewed inputs to reproduce this approved analysis.

## Replay from raw data

Open a fresh terminal, activate the environment, and run from the repository root. Set DATA_ROOT to the dataset directory. Choose a fresh RUN directory.

```bash
set -e
: "${DATA_ROOT:?Set DATA_ROOT to the local Sleep-EDF dataset root}"
export EEG_SLEEP_DATA_ROOT="$DATA_ROOT"
RUN=outputs/rerun_stage9_example
mkdir "$RUN"
python -m pytest -q -p no:cacheprovider -rs
python scripts/01_build_manifest.py --data_root "$DATA_ROOT" --output "$RUN/record_manifest.csv"
python scripts/02_validate_manifest.py --data-root "$DATA_ROOT" --input "$RUN/record_manifest.csv" --output "$RUN/manifest.csv" --log "$RUN/manifest.log"
python scripts/04_extract_features.py --manifest "$RUN/manifest.csv" --data-root "$DATA_ROOT" --config configs/analysis.yaml --output "$RUN/features"
```

The Stage 4 extraction and audit are separate. Verify every regenerated epoch file before reusing the approved hash list. The Stage 5 lock script independently checks the night-level hash against the ledger.

```bash
python - "$RUN/features" <<'PY'
import sys
from pathlib import Path
from eeg_sleep.workflow import read_table, sha256
out = Path(sys.argv[1])
reference = Path("outputs/stage4_full_v1_2026-11-07/epoch_file_hashes.csv")
rows = read_table(reference)
if len(rows) != 153 or not rows.record_key.is_unique:
    raise ValueError("Incomplete Stage 4 hash list")
for row in rows.itertuples(index=False):
    if sha256(out / "epochs" / f"{row.record_key}.csv") != row.sha256:
        raise ValueError(f"Regenerated epoch table differs: {row.record_key}")
with (out / "epoch_file_hashes.csv").open("xb") as dest:
    dest.write(reference.read_bytes())
PY
python scripts/05_qc_audit.py prepare --features "$RUN/features" --config configs/analysis.yaml --output "$RUN/audit"
python scripts/05_qc_audit.py lock --features "$RUN/features" --config configs/analysis.yaml --review outputs/stage5_audit_v1_2026-11-08/review.csv --output "$RUN/locked"
python scripts/06_primary_analysis.py --input "$RUN/locked/primary_input.csv" --config configs/analysis.yaml --output "$RUN/primary"
python scripts/07_reliability_analysis.py --input "$RUN/locked/paired_input.csv" --config configs/analysis.yaml --output "$RUN/reliability"
python scripts/08_sensitivity_analysis.py --input "$RUN/locked/primary_input.csv" --features "$RUN/features" --config configs/analysis.yaml --output "$RUN/sensitivity"
python scripts/09_report.py --primary "$RUN/primary" --reliability "$RUN/reliability" --sensitivity "$RUN/sensitivity" --audit "$RUN/audit" --output "$RUN/portfolio"
```

To compare all six tables and six figures with the historical run, add `--compare-with reports/portfolio_v1` only when the complete local reference bundle is available. The public summary folder omits individual-point figures and cannot serve as that full comparison target.

For a new analysis version, review the pilot before freezing and opening age results. Replace REVIEWER with the actual reviewer and choose a new output name. For the original Stage 4 audit, use scripts/audit_stage4_outputs.py with the validated manifest, frozen config, accepted pilot run and feature run. Stage 5 prepare creates a fresh ledger for new versions. The clean replay uses the already approved ledger.

```bash
python scripts/03_run_pilot.py --data-root "$DATA_ROOT" --manifest outputs/stage2_pilot/pilot_manifest.csv --selection outputs/stage2_pilot/selection.json --config configs/pilot.json --output outputs/stage2_pilot/new_run
# Freeze only after the pilot is approved.
python scripts/03_freeze_config.py --draft configs/analysis.draft.yaml --output configs/new_reviewed_version.yaml --reviewer REVIEWER --confirm-pilot-reviewed
```

## Outputs and sharing

The [public portfolio](reports/portfolio_public/) contains the English report and six aggregate tables. The [Stage 9 audit](reports/stage9_final_validation_en.md) describes reproduction checks and publication exclusions. Key limits include the cross-sectional design, a gap in age coverage from 35 to 49, legacy R&K annotations, hardware filtering, bipolar derivations, unmeasured confounding, and a single at-home cohort. Prior work used the same source cohort, so the present study does not supply an independent cohort replication.

Raw recordings, participant-level derived tables, detailed QC ledgers, individual-point figures, cache directories and machine-local logs are excluded from this release. Existing pilot configuration files contain public dataset recording identifiers and technical inventory metadata, not individual outcome measurements or demographics. Exact historical replay requires unpublished review inputs; a public-only checkout is not a one-command reproduction package. Tests can run without the raw dataset, with the real-data check skipped when its root is not configured.

Data attribution: [Sleep-EDF Expanded v1.0.0](https://physionet.org/content/sleep-edfx/1.0.0/), Bob Kemp, DOI [10.13026/C2X676](https://doi.org/10.13026/C2X676), under the [Open Data Commons Attribution License v1.0](https://opendatacommons.org/licenses/by/1-0/). See the English report for the original study and platform citations. The dataset license does not automatically license this repository's code; no separate code reuse license has been selected.
