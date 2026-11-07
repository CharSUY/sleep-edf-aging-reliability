"""Mechanically build a blank human-review ledger from one immutable pilot run."""
import argparse
from pathlib import Path

import pandas as pd


HUMAN_COLUMNS = [
    "human_status", "artifact_code", "reviewer", "review_date", "review_comment",
    "context_checked", "second_reviewer", "second_review_date",
    "second_review_comment", "adjudicated_status", "adjudication_comment",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists")
    status = pd.read_csv(args.run / "status.csv")
    if not status.status.eq("PROCESSED_PENDING_REVIEW").all():
        parser.error("Pilot run is incomplete")

    tables = []
    for record_key in status.record_key:
        source = args.run / record_key / "review.csv"
        review = pd.read_csv(source)
        table = review[[
            "record_key", "channel", "epoch_index", "onset", "stage", "page",
            "row_in_page", "selection_reason", "qc_pass", "qc_reason",
        ]].copy()
        table.insert(
            5,
            "review_image_path",
            [f"../{args.run.as_posix()}/{record_key}/{page}" for page in review.page],
        )
        table = table.rename(columns={"qc_pass": "auto_qc_pass", "qc_reason": "auto_qc_reason"})
        for column in HUMAN_COLUMNS:
            table[column] = ""
        tables.append(table)

    ledger = pd.concat(tables, ignore_index=True)
    key = ["record_key", "channel", "epoch_index", "onset"]
    if ledger.duplicated(key).any():
        raise ValueError("Composite ledger key is not unique")
    if {"age", "sex"}.intersection(ledger.columns):
        raise ValueError("Protected analysis fields entered the ledger")
    missing = [path for path in ledger.review_image_path if not (args.output.parent / path).resolve().exists()]
    if missing:
        raise FileNotFoundError(f"Missing review images: {missing[:3]}")
    if not all(ledger[column].eq("").all() for column in HUMAN_COLUMNS):
        raise ValueError("Human fields are not blank")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ledger.to_csv(args.output, index=False)
    print(
        f"rows={len(ledger)} records={ledger.record_key.nunique()} "
        f"rejected={(ledger.selection_reason == 'all_rejected_target').sum()} "
        f"accepted={(ledger.selection_reason == 'fixed_random_accepted').sum()} "
        f"pages={ledger.review_image_path.nunique()}"
    )


if __name__ == "__main__":
    main()
