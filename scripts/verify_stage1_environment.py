"""Run a minimal, read-only Stage 1 check on one Sleep-EDF record pair."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import warnings
from collections import Counter
from pathlib import Path

import mne
import numpy as np
import pandas as pd
import xlrd


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def iso_or_none(value: object) -> str | None:
    return value.isoformat() if hasattr(value, "isoformat") else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--record", default="SC4001")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    metadata_path = args.data_root / "SC-subjects.xls"
    cassette_dir = args.data_root / "sleep-cassette"
    psg_matches = sorted(cassette_dir.glob(f"{args.record}*-PSG.edf"))
    if len(psg_matches) != 1:
        raise RuntimeError(
            f"Expected exactly one PSG for {args.record}, found {len(psg_matches)}"
        )
    psg_path = psg_matches[0]
    pair_prefix = psg_path.name[:7]
    hyp_matches = sorted(cassette_dir.glob(f"{pair_prefix}*-Hypnogram.edf"))
    if len(hyp_matches) != 1:
        raise RuntimeError(
            f"Expected exactly one hypnogram for {pair_prefix}, found {len(hyp_matches)}"
        )
    hyp_path = hyp_matches[0]

    for path in (metadata_path, psg_path, hyp_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    excel = pd.ExcelFile(metadata_path, engine="xlrd")
    subjects = pd.read_excel(metadata_path, engine="xlrd")

    raw = mne.io.read_raw_edf(psg_path, preload=False, verbose="ERROR")
    annotations = mne.read_annotations(hyp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        raw_with_annotations = raw.copy().set_annotations(annotations)
    attach_warnings = [str(item.message) for item in caught]

    preferred = "EEG Fpz-Cz"
    if preferred not in raw.ch_names:
        candidates = [name for name in raw.ch_names if "Fpz-Cz" in name]
        if len(candidates) != 1:
            raise RuntimeError(f"Could not identify Fpz-Cz channel: {raw.ch_names}")
        preferred = candidates[0]

    sfreq = float(raw.info["sfreq"])
    stop = min(raw.n_times, int(round(sfreq * 60)))
    sample = raw.get_data(picks=[preferred], start=0, stop=stop)[0]
    raw_duration = raw.n_times / sfreq
    annotation_end = float(
        np.max(annotations.onset + annotations.duration)
        if len(annotations)
        else 0.0
    )
    attached = raw_with_annotations.annotations
    attached_annotation_end = float(
        np.max(attached.onset + attached.duration) if len(attached) else 0.0
    )
    overflow = [
        {
            "description": str(description),
            "onset_seconds": float(onset),
            "duration_seconds": float(duration),
            "end_seconds": float(onset + duration),
        }
        for onset, duration, description in zip(
            annotations.onset, annotations.duration, annotations.description
        )
        if onset + duration > raw_duration + 1e-6
    ]
    descriptions = Counter(map(str, annotations.description))

    result = {
        "status": "PASS",
        "environment": {
            "python": platform.python_version(),
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "mne": mne.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "xlrd": xlrd.__version__,
        },
        "files": {
            "metadata": {
                "name": metadata_path.name,
                "size_bytes": metadata_path.stat().st_size,
                "sha256": sha256(metadata_path),
            },
            "psg": {
                "name": psg_path.name,
                "size_bytes": psg_path.stat().st_size,
                "sha256": sha256(psg_path),
            },
            "hypnogram": {
                "name": hyp_path.name,
                "size_bytes": hyp_path.stat().st_size,
                "sha256": sha256(hyp_path),
            },
        },
        "metadata_read": {
            "sheet_names": excel.sheet_names,
            "rows": int(subjects.shape[0]),
            "columns": int(subjects.shape[1]),
            "column_names": [str(column) for column in subjects.columns],
        },
        "psg_read": {
            "channels": raw.ch_names,
            "channel_count": len(raw.ch_names),
            "sfreq_hz": sfreq,
            "n_times": int(raw.n_times),
            "duration_seconds": raw_duration,
            "meas_date": iso_or_none(raw.info.get("meas_date")),
        },
        "hypnogram_read": {
            "annotation_count": len(annotations),
            "retained_after_attach": len(raw_with_annotations.annotations),
            "descriptions": dict(sorted(descriptions.items())),
            "orig_time": iso_or_none(annotations.orig_time),
            "annotation_end_seconds": annotation_end,
            "attached_annotation_end_seconds": attached_annotation_end,
        },
        "pair_checks": {
            "pair_prefix": pair_prefix,
            "filename_pair_match": bool(
                psg_path.name.startswith(pair_prefix)
                and hyp_path.name.startswith(pair_prefix)
            ),
            "time_alignment_mode": (
                "relative_to_psg_start"
                if annotations.orig_time is None
                else "absolute_timestamp"
            ),
            "absolute_start_time_match": (
                None
                if annotations.orig_time is None
                else bool(raw.info.get("meas_date") == annotations.orig_time)
            ),
            "annotation_within_psg_seconds": bool(
                annotation_end <= raw_duration + 1e-6
            ),
            "all_annotations_retained": (
                len(raw_with_annotations.annotations) == len(annotations)
            ),
            "attach_warnings": attach_warnings,
            "overflow_annotations": overflow,
        },
        "signal_sample_60s": {
            "channel": preferred,
            "sample_count": int(sample.size),
            "finite_fraction": float(np.isfinite(sample).mean()),
            "min_microvolts": float(np.nanmin(sample) * 1e6),
            "max_microvolts": float(np.nanmax(sample) * 1e6),
        },
    }

    required_checks = (
        result["pair_checks"]["filename_pair_match"],
        result["metadata_read"]["rows"] > 0,
        result["metadata_read"]["columns"] > 0,
        result["signal_sample_60s"]["finite_fraction"] == 1.0,
    )
    if not all(required_checks):
        result["status"] = "FAIL"
    elif not (
        result["pair_checks"]["annotation_within_psg_seconds"]
        and result["pair_checks"]["all_annotations_retained"]
    ):
        result["status"] = "PASS_WITH_WARNING"

    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    if result["status"] == "FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
