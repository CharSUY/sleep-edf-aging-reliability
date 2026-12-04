"""Render the complete deterministic Stage 5 required-review bundle."""
import argparse
import json
from pathlib import Path

import pandas as pd

from eeg_sleep.review import render_night_review
from eeg_sleep.workflow import load_config, read_table, sha256


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--review-table", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Review bundle output already exists")
    args.output.mkdir(parents=True)
    cfg = load_config(args.config)
    manifest = read_table(args.manifest).set_index("record_key")
    review = pd.read_csv(args.review_table, dtype={"subject_id": str}, keep_default_na=False)
    required = review.loc[review.review_required.astype(str).str.lower().eq("true")]
    index = []
    for position, row in enumerate(required.itertuples(index=False), start=1):
        record_key = row.record_key
        folder = args.output / record_key
        context = render_night_review(
            record_key, manifest.loc[record_key], pd.Series(row._asdict()),
            args.features, args.data_root, cfg, folder,
        )
        index.append({
            "record_key": record_key,
            "review_image_path": str((folder / "review.png").relative_to(args.output.parent)),
            "context_path": str((folder / "context.json").relative_to(args.output.parent)),
            **context,
        })
        if position % 20 == 0:
            print(f"Rendered {position}/{len(required)}")
    index_path = args.output / "review_bundle_index.csv"
    pd.DataFrame(index).to_csv(index_path, index=False)
    summary = {
        "required_rows": len(required),
        "rendered_rows": len(index),
        "review_table_sha256": sha256(args.review_table),
        "manifest_sha256": sha256(args.manifest),
        "config_sha256": sha256(args.config),
        "night_metrics_sha256": sha256(args.features / "night_metrics.csv"),
        "index_sha256": sha256(index_path),
        "major_age_results_computed": False,
        "age_sex_hidden_from_review_figures": True,
    }
    (args.output / "review_bundle_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
