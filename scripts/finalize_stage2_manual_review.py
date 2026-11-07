"""Finalize the Stage 2 review ledger and derive audit-only QC summaries.

This script never changes the machine-generated pilot run.  It snapshots the
human ledger, fills only rows whose human_status is blank, validates the
ledger against the immutable review.csv files, and writes review summaries to
a new audit directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd


KEY = ["record_key", "channel", "epoch_index", "onset"]
MACHINE_COLUMNS = [
    "record_key", "channel", "epoch_index", "onset", "stage",
    "review_image_path", "page", "row_in_page", "selection_reason",
    "auto_qc_pass", "auto_qc_reason",
]
ALLOWED_STATUS = {"HUMAN_PASS", "HUMAN_FAIL", "HUMAN_UNCERTAIN"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalized_bool(series: pd.Series) -> pd.Series:
    return series.astype(str).str.lower().map({"true": True, "false": False})


def validate_machine_fields(ledger: pd.DataFrame, run: Path, ledger_path: Path) -> None:
    sources = []
    for source in sorted(run.glob("*/review.csv")):
        frame = pd.read_csv(source, dtype=str, keep_default_na=False)
        table = frame[[
            "record_key", "channel", "epoch_index", "onset", "stage", "page",
            "row_in_page", "selection_reason", "qc_pass", "qc_reason",
        ]].copy()
        table.insert(
            5,
            "review_image_path",
            [f"../{run.as_posix()}/{key}/{page}"
             for key, page in zip(table.record_key, table.page)],
        )
        table = table.rename(
            columns={"qc_pass": "auto_qc_pass", "qc_reason": "auto_qc_reason"}
        )
        sources.append(table[MACHINE_COLUMNS])
    source_all = pd.concat(sources, ignore_index=True).astype(str)
    observed = ledger[MACHINE_COLUMNS].astype(str)
    if not observed.reset_index(drop=True).equals(source_all.reset_index(drop=True)):
        raise ValueError("Ledger machine fields differ from immutable pilot review.csv files")
    missing = [
        value for value in ledger.review_image_path
        if not (ledger_path.parent / value).resolve().exists()
    ]
    if missing:
        raise FileNotFoundError(f"Missing review images: {missing[:3]}")


def effective_status(row: pd.Series) -> str:
    return row.adjudicated_status or row.human_status


def summarize_adjusted_metrics(ledger: pd.DataFrame, run: Path) -> pd.DataFrame:
    decisions = ledger.assign(final_status=ledger.apply(effective_status, axis=1))
    decision_map = {
        (row.record_key, row.channel, str(row.epoch_index), str(row.onset)):
        row.final_status
        for row in decisions.itertuples()
        if row.selection_reason == "all_rejected_target"
    }
    rows = []
    for epoch_path in sorted(run.glob("*/epochs.csv")):
        epochs = pd.read_csv(epoch_path, dtype={"epoch_index": str, "onset": str})
        epochs["manual_final_status"] = [
            decision_map.get((str(r.record_key), str(r.channel), str(r.epoch_index), str(r.onset)), "")
            for r in epochs.itertuples()
        ]
        machine_pass = normalized_bool(epochs.qc_pass).fillna(False)
        epochs["final_qc_pass"] = machine_pass
        epochs.loc[epochs.manual_final_status.eq("HUMAN_PASS"), "final_qc_pass"] = True
        epochs.loc[epochs.manual_final_status.eq("HUMAN_FAIL"), "final_qc_pass"] = False
        for channel, single in epochs.groupby("channel", sort=True):
            target = single[single.stage.isin(["N2", "S3", "S4"])]
            accepted = target[target.final_qc_pass]
            sleep = single[single.stage.isin(["S1", "N2", "S3", "S4", "REM"])]
            base = {
                "record_key": str(single.record_key.iloc[0]),
                "channel": channel,
                "qc_rule": "6mad_plus_completed_manual_review",
                "log_swa": float(np.log10(accepted.swa_uv2.astype(float)).median()),
                "valid_nrem_minutes": len(accepted) / 2,
                "tst_minutes": len(sleep) / 2,
                "sws_pct_tst": 100 * sleep.stage.isin(["S3", "S4"]).mean(),
                "n_target_epochs": len(target),
                "n_accepted_epochs": len(accepted),
                "n_rejected_target_epochs": len(target) - len(accepted),
                "rejection_rate": 1 - len(accepted) / len(target),
                "machine_rejections_restored": int(
                    target.manual_final_status.eq("HUMAN_PASS").sum()
                ),
                "log_swa_welch_2s": float(
                    np.log10(accepted.swa_welch_2s.astype(float)).median()
                ),
                "log_swa_welch_8s": float(
                    np.log10(accepted.swa_welch_8s.astype(float)).median()
                ),
            }
            for minimum in (30, 60, 90):
                row = dict(base)
                row["min_nrem_minutes"] = minimum
                row["eligible"] = row["valid_nrem_minutes"] >= minimum
                rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--reviewer", default="user_manual_review")
    parser.add_argument("--review-date", required=True)
    args = parser.parse_args()
    if args.audit_dir.exists():
        parser.error("Audit directory already exists")

    ledger = pd.read_csv(args.ledger, dtype=str, keep_default_na=False)
    if ledger.duplicated(KEY).any():
        raise ValueError("Composite ledger key is not unique")
    if len(ledger) != 650:
        raise ValueError(f"Expected 650 ledger rows, found {len(ledger)}")
    validate_machine_fields(ledger, args.run, args.ledger)

    args.audit_dir.mkdir(parents=True)
    before = args.audit_dir / "ledger_before_batch_pass.csv"
    shutil.copy2(args.ledger, before)
    before_hash = sha256(before)
    originally_filled = ledger.human_status.ne("")
    original_values = ledger.loc[originally_filled].copy(deep=True)
    blanks = ~originally_filled
    ledger.loc[blanks, "human_status"] = "HUMAN_PASS"
    ledger.loc[blanks, "artifact_code"] = "NONE"
    ledger.loc[blanks, "reviewer"] = args.reviewer
    ledger.loc[blanks, "review_date"] = args.review_date
    ledger.loc[blanks, "review_comment"] = (
        "User confirmed this previously unlabeled fixed-random accepted epoch "
        "passed completed manual review."
    )
    if not ledger.loc[originally_filled].equals(original_values):
        raise AssertionError("Existing human decisions changed")
    if not set(ledger.human_status).issubset(ALLOWED_STATUS):
        raise ValueError("Unknown human_status value")
    if ledger[["human_status", "reviewer", "review_date"]].eq("").any().any():
        raise ValueError("Required review fields remain blank")
    evidence_required = ledger.human_status.isin(["HUMAN_FAIL", "HUMAN_UNCERTAIN"])
    if ledger.loc[evidence_required, "review_comment"].eq("").any():
        raise ValueError("FAIL or UNCERTAIN row lacks an evidence comment")
    uncertain = ledger.human_status.eq("HUMAN_UNCERTAIN")
    if ledger.loc[uncertain, "adjudicated_status"].eq("").any():
        raise ValueError("An uncertain row lacks adjudication")

    temp = args.ledger.with_suffix(".csv.tmp")
    ledger.to_csv(temp, index=False)
    os.replace(temp, args.ledger)
    after = args.audit_dir / "ledger_after_batch_pass.csv"
    shutil.copy2(args.ledger, after)

    ledger["final_status"] = ledger.apply(effective_status, axis=1)
    ledger[[
        "record_key", "channel", "epoch_index", "onset", "selection_reason",
        "auto_qc_pass", "auto_qc_reason", "human_status", "adjudicated_status",
        "final_status",
    ]].to_csv(args.audit_dir / "final_epoch_decisions.csv", index=False)
    crosstab = pd.crosstab(
        [ledger.selection_reason, ledger.auto_qc_reason], ledger.final_status,
        margins=True,
    )
    crosstab.to_csv(args.audit_dir / "human_machine_crosstab.csv")
    adjusted = summarize_adjusted_metrics(ledger, args.run)
    adjusted.to_csv(args.audit_dir / "human_adjusted_candidate_metrics.csv", index=False)

    machine_pass = normalized_bool(ledger.auto_qc_pass)
    human_pass = ledger.final_status.eq("HUMAN_PASS")
    agreement = (machine_pass == human_pass)
    rejected = ~machine_pass
    high_ptp = ledger.auto_qc_reason.eq("high_log_ptp")
    reference_missing = ledger.auto_qc_reason.eq("qc_reference_unavailable")
    summary = {
        "ledger_sha256_before": before_hash,
        "ledger_sha256_after": sha256(args.ledger),
        "rows": len(ledger),
        "rows_filled_by_confirmed_batch_rule": int(blanks.sum()),
        "previously_filled_rows_preserved": int(originally_filled.sum()),
        "initial_status_counts": ledger.human_status.value_counts().to_dict(),
        "final_status_counts": ledger.final_status.value_counts().to_dict(),
        "adjudicated_rows": int(ledger.adjudicated_status.ne("").sum()),
        "unresolved_rows": int(
            (ledger.human_status.eq("HUMAN_UNCERTAIN") &
             ledger.adjudicated_status.eq("")).sum()
        ),
        "raw_machine_human_agreement_n": int(agreement.sum()),
        "raw_machine_human_agreement_rate": float(agreement.mean()),
        "machine_rejected_n": int(rejected.sum()),
        "machine_rejected_human_pass_n": int((rejected & human_pass).sum()),
        "high_log_ptp_n": int(high_ptp.sum()),
        "high_log_ptp_human_pass_n": int((high_ptp & human_pass).sum()),
        "qc_reference_unavailable_n": int(reference_missing.sum()),
        "qc_reference_unavailable_human_pass_n": int(
            (reference_missing & human_pass).sum()
        ),
        "fixed_random_accepted_n": int(
            ledger.selection_reason.eq("fixed_random_accepted").sum()
        ),
        "fixed_random_accepted_human_pass_n": int(
            (ledger.selection_reason.eq("fixed_random_accepted") & human_pass).sum()
        ),
        "adjusted_all_nights_eligible_at_60min": bool(
            adjusted.loc[adjusted.min_nrem_minutes.eq(60), "eligible"].all()
        ),
        "adjusted_valid_nrem_minutes_min_at_60min": float(
            adjusted.loc[adjusted.min_nrem_minutes.eq(60), "valid_nrem_minutes"].min()
        ),
        "note": (
            "Agreement uses the enriched review sample (all machine rejections plus "
            "a fixed random sample of machine acceptances); it is not a population "
            "accuracy estimate."
        ),
    }
    (args.audit_dir / "completion_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
