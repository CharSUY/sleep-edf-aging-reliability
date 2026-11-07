"""Audit two immutable Stage 2 pilot runs without using age or sex."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from eeg_sleep.staging import SLEEP, TARGET


def read_primary(folder):
    return json.loads((folder / "window_diagnostics.json").read_text())["primary"]


def identity_set(table, columns):
    return {tuple(row) for row in table[columns].itertuples(index=False, name=None)}


def rows_from_set(record_key, change, values, columns):
    return [dict(record_key=record_key, change=change, **dict(zip(columns, value))) for value in sorted(values)]


def numeric_changed(left, right, atol=1e-12):
    return ~(np.isclose(left, right, rtol=0, atol=atol, equal_nan=True))


def compare_record(record_key, old_root, new_root):
    old_folder, new_folder = old_root / record_key, new_root / record_key
    old_diag, new_diag = read_primary(old_folder), read_primary(new_folder)
    old_epochs = pd.read_csv(old_folder / "epochs.csv")
    new_epochs = pd.read_csv(new_folder / "epochs.csv")
    old_review = pd.read_csv(old_folder / "review.csv")
    new_review = pd.read_csv(new_folder / "review.csv")

    epoch_key = ["channel", "onset"]
    old_epoch_keys = identity_set(old_epochs, epoch_key)
    new_epoch_keys = identity_set(new_epochs, epoch_key)
    membership = rows_from_set(record_key, "added", new_epoch_keys - old_epoch_keys, epoch_key)
    membership += rows_from_set(record_key, "removed", old_epoch_keys - new_epoch_keys, epoch_key)

    common = old_epochs.merge(new_epochs, on=epoch_key, suffixes=("_old", "_new"), validate="one_to_one")
    numeric = ["qc_center", "qc_mad", "qc_reference_n", "qc_score"]
    categorical = ["hard_pass", "qc_pass", "qc_reason"]
    changed = np.zeros(len(common), dtype=bool)
    for column in numeric:
        changed |= numeric_changed(common[f"{column}_old"], common[f"{column}_new"])
    for column in categorical:
        changed |= common[f"{column}_old"].fillna("").astype(str).ne(
            common[f"{column}_new"].fillna("").astype(str)
        )
    qc_columns = epoch_key + [item for column in numeric + categorical for item in (f"{column}_old", f"{column}_new")]
    qc_changes = common.loc[changed, qc_columns].copy()
    qc_changes.insert(0, "record_key", record_key)

    review_key = ["channel", "onset", "selection_reason"]
    old_review_keys = identity_set(old_review, review_key)
    new_review_keys = identity_set(new_review, review_key)
    review_changes = rows_from_set(record_key, "added", new_review_keys - old_review_keys, review_key)
    review_changes += rows_from_set(record_key, "removed", old_review_keys - new_review_keys, review_key)

    old_metrics = pd.read_csv(old_root / "candidate_metrics.csv")
    new_metrics = pd.read_csv(new_root / "candidate_metrics.csv")
    old_metrics = old_metrics.loc[old_metrics.record_key.eq(record_key)]
    new_metrics = new_metrics.loc[new_metrics.record_key.eq(record_key)]
    metric_key = ["record_key", "channel", "qc_k", "min_nrem_minutes"]
    metrics = old_metrics.merge(new_metrics, on=metric_key, suffixes=("_old", "_new"), validate="one_to_one")
    metric_values = [
        "log_swa", "valid_nrem_minutes", "tst_minutes", "sws_pct_tst",
        "n_target_epochs", "n_accepted_epochs", "n_rejected_target_epochs",
        "rejection_rate", "qc_unavailable_epochs", "eligible",
    ]
    metric_changed = np.zeros(len(metrics), dtype=bool)
    for column in metric_values:
        old_col, new_col = metrics[f"{column}_old"], metrics[f"{column}_new"]
        if old_col.dtype == bool or new_col.dtype == bool:
            metric_changed |= old_col.ne(new_col)
        else:
            metric_changed |= numeric_changed(old_col, new_col)
    metric_changes = metrics.loc[metric_changed].copy()

    old_time = old_epochs.drop_duplicates("onset")
    new_time = new_epochs.drop_duplicates("onset")
    old_rejected = old_epochs.loc[old_epochs.stage.isin(TARGET) & ~old_epochs.qc_pass]
    new_rejected = new_epochs.loc[new_epochs.stage.isin(TARGET) & ~new_epochs.qc_pass]
    summary = {
        "record_key": record_key,
        "old_search_start_s": float(old_diag.get("search_start_s", old_diag["lights_off_seconds"])),
        "new_search_start_s": float(new_diag["search_start_s"]),
        "old_main_start_s": float(old_diag["main_start_s"]),
        "new_main_start_s": float(new_diag["main_start_s"]),
        "old_main_end_s": float(old_diag["main_end_s"]),
        "new_main_end_s": float(new_diag["main_end_s"]),
        "left_backtrack_minutes": float(new_diag["left_backtrack_minutes"]),
        "left_backtrack_stop_reason": new_diag["left_backtrack_stop_reason"],
        "left_boundary_review_required": bool(new_diag["left_boundary_review_required"]),
        "old_sleep_minutes": float(old_time.stage.isin(SLEEP).sum() / 2),
        "new_sleep_minutes": float(new_time.stage.isin(SLEEP).sum() / 2),
        "old_target_minutes": float(old_time.stage.isin(TARGET).sum() / 2),
        "new_target_minutes": float(new_time.stage.isin(TARGET).sum() / 2),
        "added_epoch_channel_rows": int(len(new_epoch_keys - old_epoch_keys)),
        "removed_epoch_channel_rows": int(len(old_epoch_keys - new_epoch_keys)),
        "common_qc_changed_rows": int(changed.sum()),
        "old_auto_rejected_rows": int(len(old_rejected)),
        "new_auto_rejected_rows": int(len(new_rejected)),
        "old_review_rows": int(len(old_review)),
        "new_review_rows": int(len(new_review)),
        "old_review_pages": int(old_review.page.nunique()),
        "new_review_pages": int(new_review.page.nunique()),
        "fixed_random_review_added": int(sum(row[2] == "fixed_random_accepted" for row in new_review_keys - old_review_keys)),
        "fixed_random_review_removed": int(sum(row[2] == "fixed_random_accepted" for row in old_review_keys - new_review_keys)),
        "rejected_review_added": int(sum(row[2] == "all_rejected_target" for row in new_review_keys - old_review_keys)),
        "rejected_review_removed": int(sum(row[2] == "all_rejected_target" for row in old_review_keys - new_review_keys)),
        "night_metric_changed_rows": int(metric_changed.sum()),
    }
    return summary, membership, qc_changes, review_changes, metric_changes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--old", type=Path, required=True)
    parser.add_argument("--new", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output directory already exists")
    old_status = pd.read_csv(args.old / "status.csv")
    new_status = pd.read_csv(args.new / "status.csv")
    if not old_status.record_key.tolist() == new_status.record_key.tolist():
        parser.error("Run rosters or record order differ")
    if not old_status.status.eq("PROCESSED_PENDING_REVIEW").all() or not new_status.status.eq("PROCESSED_PENDING_REVIEW").all():
        parser.error("Both runs must have complete pending-review status")

    args.output.mkdir(parents=True)
    summaries, memberships, qc_tables, review_changes, metric_tables = [], [], [], [], []
    for record_key in old_status.record_key:
        summary, membership, qc, review, metrics = compare_record(record_key, args.old, args.new)
        summaries.append(summary)
        memberships.extend(membership)
        qc_tables.append(qc)
        review_changes.extend(review)
        metric_tables.append(metrics)

    summary_table = pd.DataFrame(summaries)
    summary_table.to_csv(args.output / "record_comparison.csv", index=False)
    pd.DataFrame(memberships, columns=["record_key", "change", "channel", "onset"]).to_csv(
        args.output / "epoch_membership_changes.csv", index=False
    )
    pd.concat(qc_tables, ignore_index=True).to_csv(args.output / "qc_changes.csv", index=False)
    pd.DataFrame(
        review_changes,
        columns=["record_key", "change", "channel", "onset", "selection_reason"],
    ).to_csv(args.output / "review_sample_changes.csv", index=False)
    pd.concat(metric_tables, ignore_index=True).to_csv(args.output / "night_metric_changes.csv", index=False)

    changed_records = summary_table.loc[
        summary_table.drop(columns=["record_key", "left_backtrack_stop_reason"]).apply(
            lambda row: any(
                value not in (0, 0.0, False)
                for name, value in row.items()
                if name.startswith(("added_", "removed_", "common_qc_changed", "fixed_random_", "rejected_review_", "night_metric_changed"))
            ),
            axis=1,
        ),
        "record_key",
    ].tolist()
    result = {
        "status": "PASS",
        "old_run": str(args.old),
        "new_run": str(args.new),
        "records_compared": int(len(summary_table)),
        "changed_records": changed_records,
        "roster_identical": True,
        "age_or_sex_used": False,
    }
    (args.output / "comparison_summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
