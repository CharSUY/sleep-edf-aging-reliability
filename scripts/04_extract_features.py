"""Extract frozen Stage 4 epoch and night features for the formal manifest."""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from eeg_sleep.pipeline import RecordError, process_record
from eeg_sleep.workflow import load_config, new_output, provenance, read_table, require_columns


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    cfg = load_config(args.config)
    manifest = read_table(args.manifest)
    require_columns(manifest, [
        "record_key", "subject_id", "night", "age", "sex", "lights_off_time",
        "psg_relpath", "hyp_relpath", "validation_status",
    ], ["subject_id", "night"])
    if manifest["record_key"].duplicated().any() or len(manifest) != 153:
        raise ValueError("Expected 153 unique records")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if args.output.resolve().is_relative_to(args.data_root.resolve()):
        raise ValueError("Do not write inside raw data")

    out = new_output(args.output)
    (out / "epochs").mkdir()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(out / "run.log"), logging.StreamHandler()],
    )
    provenance(
        out,
        [args.manifest, args.config, cfg["protocol_path"], cfg["pilot_report"],
         cfg["manual_review_ledger"]],
        cfg,
        {"limit": args.limit, "major_age_results_computed": False},
    )
    rows = []
    selected = manifest if args.limit is None else manifest.head(args.limit)
    for row in selected.to_dict("records"):
        base = {
            key: row[key]
            for key in ("record_key", "subject_id", "night", "age", "sex")
        }
        try:
            epochs, summary = process_record(row, args.data_root, cfg)
            epochs.to_csv(out / "epochs" / f"{row['record_key']}.csv", index=False)
            status = "SUCCESS" if summary["eligible"] else "EXCLUDED"
            warning_reasons = []
            if row["validation_status"] == "WARNING":
                warning_reasons.append("stage1_annotation_overrun")
            if summary["qc_unavailable_epochs"]:
                warning_reasons.append("qc_reference_unavailable")
            if summary["unknown_movement_epochs"]:
                warning_reasons.append("unknown_or_movement_in_main_window")
            if summary["left_boundary_review_required"]:
                warning_reasons.append("left_boundary_review_required")
            if summary["sleep_at_right_boundary"]:
                warning_reasons.append("sleep_at_right_boundary")
            if status == "SUCCESS" and warning_reasons:
                status = "WARNING"
            rows.append({
                **base, **summary, "status": status,
                "reason": ";".join(warning_reasons),
            })
        except RecordError as error:
            logging.exception("Record-level failure %s", row["record_key"])
            rows.append({
                **base, "eligible": False, "status": "FAIL", "reason": str(error)
            })
        logging.info("%s %s", row["record_key"], rows[-1]["status"])
        pd.DataFrame(rows).to_csv(out / "night_metrics.checkpoint.csv", index=False)
    pd.DataFrame(rows).to_csv(out / "night_metrics.csv", index=False)
    print(f"Processed {len(rows)} records; review statuses before sample locking")


if __name__ == "__main__":
    main()
