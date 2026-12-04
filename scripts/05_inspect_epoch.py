"""Render one age-blind Stage 5 night review figure."""
import argparse
from pathlib import Path

import pandas as pd

from eeg_sleep.review import render_night_review
from eeg_sleep.workflow import load_config, read_table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--review-table", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = load_config(args.config)
    manifest = read_table(args.manifest)
    review = pd.read_csv(args.review_table, dtype={"subject_id": str}, keep_default_na=False)
    manifest_row = manifest.loc[manifest.record_key.eq(args.record)]
    night_row = review.loc[review.record_key.eq(args.record)]
    if len(manifest_row) != 1 or len(night_row) != 1:
        raise ValueError("Record must identify one manifest and one review row")
    context = render_night_review(
        args.record, manifest_row.iloc[0], night_row.iloc[0], args.features,
        args.data_root, cfg, args.output,
    )
    print(f"Rendered {args.output / 'review.png'}: {context['selection_reason']}")


if __name__ == "__main__":
    main()
