"""Frozen single-record Stage 4 measurement pipeline."""
from __future__ import annotations

from pathlib import Path

import mne
import numpy as np
import pandas as pd

from eeg_sleep.aggregate import summarize_epochs
from eeg_sleep.qc import add_qc_scores, get_epoch_data
from eeg_sleep.spectral import spectrum_features
from eeg_sleep.staging import SLEEP, annotations_to_epochs, choose_window, lights_off_seconds


class RecordError(ValueError):
    """Expected record-level measurement failure that may be logged and continued."""


def _safe_input_paths(row, data_root):
    root = Path(data_root).resolve()
    paths = [(root / str(row[column])).resolve() for column in ("psg_relpath", "hyp_relpath")]
    if any(not path.is_relative_to(root) for path in paths):
        raise ValueError("Raw path is outside data root")
    if any(not path.is_file() for path in paths):
        raise RecordError("PSG or hypnogram file is missing")
    return paths


def process_record(row, data_root, cfg):
    """Return channel-epoch measurements and one primary-channel night summary."""
    if row["validation_status"] not in ["PASS", "WARNING"]:
        raise RecordError("Manifest record is not eligible for signal processing")
    psg_path, hyp_path = _safe_input_paths(row, data_root)
    try:
        raw = mne.io.read_raw_edf(
            psg_path, include=cfg["channels"], preload=True, verbose="ERROR"
        )
        annotations = mne.read_annotations(hyp_path)
    except (OSError, ValueError) as error:
        raise RecordError(str(error)) from error
    try:
        if raw.info["sfreq"] != cfg["sfreq"] or set(raw.ch_names) != set(cfg["channels"]):
            raise RecordError("Unexpected EEG channels or sample rate")
        if raw.first_samp != 0:
            raise RecordError("Nonzero first sample requires alignment review")
        duration_s = raw.n_times / raw.info["sfreq"]
        try:
            stages = annotations_to_epochs(
                annotations,
                epoch_seconds=cfg["epoch_seconds"],
                recording_duration=duration_s,
            )
            lights_off = lights_off_seconds(row["lights_off_time"], raw.info["meas_date"])
            main, diagnostics = choose_window(
                stages, lights_off, duration_s, cfg["window_hours"]
            )
        except ValueError as error:
            raise RecordError(str(error)) from error

        rows = []
        for epoch_index, stage in main.iterrows():
            for channel in cfg["channels"]:
                volts = get_epoch_data(raw, channel, float(stage.onset), cfg["epoch_seconds"])
                rows.append({
                    "record_key": str(row["record_key"]),
                    "subject_id": str(row["subject_id"]),
                    "night": int(row["night"]),
                    "epoch_index": int(epoch_index),
                    "onset": float(stage.onset),
                    "stage": str(stage.stage),
                    "original_label": str(stage.original_label),
                    "annotation_clipped": bool(stage.annotation_clipped),
                    "channel": channel,
                    "n_samples": len(volts),
                    **spectrum_features(volts),
                })
        epochs = pd.DataFrame(rows)
        for column in [
            "swa_uv2", "log_swa", "swa_1_4_uv2", "ptp_uv", "max_diff_uv",
            "power_0_5_30", "power_20_40", "swa_welch_2s", "swa_welch_8s",
        ]:
            if column not in epochs:
                epochs[column] = np.nan
        epochs = add_qc_scores(epochs, cfg["qc_k"], cfg["qc_min_epochs"])
        summary = summarize_epochs(
            epochs,
            cfg["primary_channel"],
            cfg["qc_k"],
            cfg["min_nrem_minutes"],
        )
        summary.update({
            "lights_off_seconds": float(lights_off),
            "main_start_s": diagnostics["main_start_s"],
            "main_end_s": diagnostics["main_end_s"],
            "left_backtrack_applied": diagnostics["left_backtrack_applied"],
            "left_backtrack_minutes": diagnostics["left_backtrack_minutes"],
            "left_backtrack_stop_reason": diagnostics["left_backtrack_stop_reason"],
            "left_boundary_review_required": diagnostics["left_boundary_review_required"],
            "sleep_at_right_boundary": diagnostics["sleep_at_right_boundary"],
            "sleep_minutes_next_hour": diagnostics["sleep_minutes_next_hour"],
            "unknown_movement_epochs": diagnostics["unknown_movement_epochs"],
            "annotation_clipped_epochs": int(main.annotation_clipped.sum()),
            "original_units": dict(raw._orig_units),
            "highpass_hz": float(raw.info["highpass"]),
            "lowpass_hz": float(raw.info["lowpass"]),
        })
        return epochs, summary
    finally:
        raw.close()
