"""Audit Stage 4 outputs without fitting or inspecting any age-effect model."""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from eeg_sleep.workflow import load_config, sha256, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--pilot-run", type=Path, required=True)
    args = parser.parse_args()
    audit_path = args.run / "stage4_audit.json"
    hash_path = args.run / "epoch_file_hashes.csv"
    if audit_path.exists() or hash_path.exists():
        parser.error("Audit outputs already exist")

    cfg = load_config(args.config, frozen=True)
    manifest = pd.read_csv(args.manifest, dtype={"subject_id": str, "record_key": str})
    nights = pd.read_csv(
        args.run / "night_metrics.csv", dtype={"subject_id": str, "record_key": str}
    )
    if len(manifest) != 153 or manifest.record_key.nunique() != 153:
        raise ValueError("Formal manifest identity failure")
    if len(nights) != 153 or nights.record_key.nunique() != 153:
        raise ValueError("Night output identity failure")
    if nights.duplicated(["subject_id", "night"]).any():
        raise ValueError("Duplicate subject-night output")
    if set(nights.record_key) != set(manifest.record_key):
        raise ValueError("Manifest and night outputs contain different records")

    epoch_hashes = []
    reason_counts = {}
    total_rows = 0
    for record_key in manifest.record_key:
        path = args.run / "epochs" / f"{record_key}.csv"
        epochs = pd.read_csv(path, dtype={"subject_id": str, "record_key": str})
        key = ["record_key", "channel", "epoch_index", "onset"]
        if epochs.duplicated(key).any() or epochs.record_key.nunique() != 1:
            raise ValueError(f"Epoch identity failure: {record_key}")
        if not epochs.n_samples.eq(cfg["epoch_seconds"] * cfg["sfreq"]).all():
            raise ValueError(f"Epoch sample-count failure: {record_key}")
        hard_pass = epochs.hard_pass.astype(bool)
        valid_power = np.isfinite(epochs.loc[hard_pass, "swa_uv2"]) & (
            epochs.loc[hard_pass, "swa_uv2"] > 0
        )
        if not valid_power.all():
            raise ValueError(f"Invalid hard-pass SWA: {record_key}")
        for reason, count in epochs.qc_reason.value_counts().items():
            reason_counts[reason] = reason_counts.get(reason, 0) + int(count)
        total_rows += len(epochs)
        epoch_hashes.append({
            "record_key": record_key,
            "rows": len(epochs),
            "sha256": sha256(path),
        })
    pd.DataFrame(epoch_hashes).to_csv(hash_path, index=False)

    pilot_comparison = []
    signal_columns = [
        "swa_uv2", "log_swa", "ptp_uv", "max_diff_uv", "qc_score",
        "qc_center", "qc_mad",
    ]
    for old_path in sorted(args.pilot_run.glob("*/epochs.csv")):
        record_key = old_path.parent.name
        new = pd.read_csv(args.run / "epochs" / f"{record_key}.csv")
        old = pd.read_csv(old_path)
        merged = new.merge(
            old, on=["record_key", "channel", "onset"],
            suffixes=("_new", "_old"), validate="one_to_one",
        )
        exact = len(merged) == len(new) == len(old)
        for column in signal_columns:
            left = merged[f"{column}_new"]
            right = merged[f"{column}_old"]
            finite = left.notna() & right.notna()
            exact &= left.isna().equals(right.isna())
            exact &= not finite.any() or bool((left[finite] == right[finite]).all())
        exact &= bool((merged.stage_new == merged.stage_old).all())
        exact &= bool((merged.qc_reason_new == merged.qc_reason_old).all())
        pilot_comparison.append({
            "record_key": record_key,
            "rows": len(merged),
            "signal_stage_reason_exact": bool(exact),
            "qc_pass_changes": int((merged.qc_pass_new != merged.qc_pass_old).sum()),
        })
    if not all(row["signal_stage_reason_exact"] for row in pilot_comparison):
        raise ValueError("Stage 4 does not reproduce pilot measurements")

    log_lines = (args.run / "run.log").read_text(encoding="utf-8").splitlines()
    start = datetime.strptime(log_lines[0][:23], "%Y-%m-%d %H:%M:%S,%f")
    finish = datetime.strptime(log_lines[-1][:23], "%Y-%m-%d %H:%M:%S,%f")
    provenance = json.loads((args.run / "provenance.json").read_text(encoding="utf-8"))
    expected_inputs = {
        str(args.manifest): sha256(args.manifest),
        str(args.config): sha256(args.config),
        cfg["protocol_path"]: sha256(cfg["protocol_path"]),
        cfg["pilot_report"]: sha256(cfg["pilot_report"]),
        cfg["manual_review_ledger"]: sha256(cfg["manual_review_ledger"]),
    }
    if provenance["inputs"] != expected_inputs:
        raise ValueError("Run provenance input hashes do not match current evidence")

    audit = {
        "status": "PASS_READY_FOR_USER_REVIEW",
        "major_age_results_computed": False,
        "records": len(nights),
        "subjects": int(nights.subject_id.nunique()),
        "unique_subject_night": bool(not nights.duplicated(["subject_id", "night"]).any()),
        "epoch_files": len(epoch_hashes),
        "epoch_channel_rows": total_rows,
        "status_counts": nights.status.value_counts().to_dict(),
        "eligible_counts": {str(k): int(v) for k, v in nights.eligible.value_counts().items()},
        "qc_reason_counts": reason_counts,
        "warning_flag_nights": {
            "stage1_annotation_overrun": int(nights.reason.fillna("").str.contains("stage1_annotation_overrun").sum()),
            "unknown_or_movement_in_main_window": int(nights.reason.fillna("").str.contains("unknown_or_movement_in_main_window").sum()),
            "qc_reference_unavailable": int(nights.reason.fillna("").str.contains("qc_reference_unavailable").sum()),
            "sleep_at_right_boundary": int(nights.reason.fillna("").str.contains("sleep_at_right_boundary").sum()),
        },
        "right_boundary_records": nights.loc[nights.sleep_at_right_boundary, "record_key"].tolist(),
        "left_backtrack_records": nights.loc[nights.left_backtrack_applied, "record_key"].tolist(),
        "valid_nrem_minutes_range": [float(nights.valid_nrem_minutes.min()), float(nights.valid_nrem_minutes.max())],
        "runtime_seconds_from_log": (finish - start).total_seconds(),
        "pilot_records_compared": len(pilot_comparison),
        "pilot_qc_pass_changes": sum(row["qc_pass_changes"] for row in pilot_comparison),
        "pilot_comparison": pilot_comparison,
        "input_hashes": expected_inputs,
        "night_metrics_sha256": sha256(args.run / "night_metrics.csv"),
        "epoch_file_hashes_sha256": sha256(hash_path),
        "audit_script_sha256": sha256(__file__),
    }
    write_json(audit_path, audit)
    print(json.dumps(audit, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
