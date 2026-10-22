"""Independently audit saved manifests and annotation boundaries without edits to inputs."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from io import StringIO
import json
from pathlib import Path

import mne
import numpy as np
import pandas as pd

from eeg_sleep.edf_validation import inspect_one_record
from eeg_sleep.inventory import build_file_inventory
from eeg_sleep.metadata import read_subject_metadata, merge_inventory_metadata


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    if args.output.resolve().is_relative_to(args.data_root.resolve()):
        raise ValueError('Audit output must be outside raw data')
    source = Path('outputs/derived/record_manifest.csv')
    target = Path('outputs/derived/manifest.csv')
    records = pd.read_csv(source, dtype={'subject_id': str}, keep_default_na=False)
    manifest = pd.read_csv(target, dtype={'subject_id': str}, keep_default_na=False)
    fresh = merge_inventory_metadata(build_file_inventory(args.data_root),
                                    read_subject_metadata(args.data_root / 'SC-subjects.xls'))
    # Compare at the CSV boundary: Excel time objects become text on export.
    fresh = pd.read_csv(StringIO(fresh.to_csv(index=False)),
                        dtype={'subject_id': str}, keep_default_na=False)
    pd.testing.assert_frame_equal(records, fresh)
    pd.testing.assert_frame_equal(records, manifest[records.columns])
    assert len(manifest) == 153 and manifest.subject_id.nunique() == 78
    assert manifest.record_key.is_unique
    assert not manifest.duplicated(['subject_id', 'night']).any()
    assert not manifest[['age', 'sex', 'lights_off_time']].eq('').any().any()
    labels = Counter()
    tail_labels = Counter()
    issues = []
    for row in manifest.to_dict('records'):
        for name in ('psg_relpath', 'hyp_relpath'):
            p = Path(row[name])
            assert not p.is_absolute() and '..' not in p.parts
            assert (args.data_root / p).is_file()
        reread = inspect_one_record(row, args.data_root)
        for key, value in reread.items():
            if isinstance(value, (float, int)):
                assert np.isclose(value, row[key], equal_nan=True), (row['record_key'], key)
            else:
                assert value == row[key], (row['record_key'], key)
        ann = mne.read_annotations(args.data_root / row['hyp_relpath'])
        start, duration = ann.onset, ann.duration
        end = start + duration
        labels.update(ann.description.tolist())
        outside = end > row['psg_duration_s'] + 1e-6
        tail_labels.update(ann.description[outside].tolist())
        gap = start[1:] - end[:-1]
        issue = {
            'record_key': row['record_key'],
            'negative_onsets': int((start < 0).sum()),
            'nonpositive_durations': int((duration <= 0).sum()),
            'gaps': int((gap > 1e-6).sum()),
            'overlaps': int((gap < -1e-6).sum()),
            'off_30s_grid': int((~np.isclose(start / 30, np.round(start / 30))).sum()),
            'tail_starts_before_psg_end': int((outside & (start < row['psg_duration_s'])).sum()),
        }
        if any(value for key, value in issue.items() if key != 'record_key'):
            issues.append(issue)
    original_log = Path('outputs/logs/stage1_edf_validation.log')
    text = original_log.read_text()
    assert sha256(source) in text and sha256(target) in text
    assert sha256(target) == sha256(target.with_suffix('.checkpoint.csv'))
    result = {
        'audit_utc': datetime.now(timezone.utc).isoformat(),
        'result': 'SAVED_MANIFEST_REPRODUCED',
        'rows': len(manifest), 'subjects': int(manifest.subject_id.nunique()),
        'nights_per_subject': manifest.groupby('subject_id').size().value_counts().to_dict(),
        'status_counts': manifest.validation_status.value_counts().to_dict(),
        'sampling_rates': manifest.sfreq.value_counts().to_dict(),
        'channel_counts': manifest.n_channels.value_counts().to_dict(),
        'duration_range_s': [float(manifest.psg_duration_s.min()), float(manifest.psg_duration_s.max())],
        'overrun_range_s': [float(manifest.annotation_end_overrun_s.min()), float(manifest.annotation_end_overrun_s.max())],
        'annotation_labels': dict(labels), 'out_of_bounds_labels': dict(tail_labels),
        'timing_issues': issues,
        'sha256': {str(p): sha256(p) for p in [source, target, original_log,
                   Path('scripts/02_validate_manifest.py'), Path('src/eeg_sleep/edf_validation.py')]},
        'versions': {'mne': mne.__version__, 'pandas': pd.__version__, 'numpy': np.__version__},
        'scope': 'Headers and annotations re-read; no EEG quality or age-effect analysis.'
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
