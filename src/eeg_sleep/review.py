"""Render age-blind Stage 5 night review evidence."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mne
import numpy as np
import pandas as pd

from eeg_sleep.spectral import epoch_psd
from eeg_sleep.workflow import sha256


STAGE_CODES = {
    "W": 0, "REM": 1, "S1": 2, "N2": 3, "S3": 4, "S4": 5,
    "UNKNOWN": -1, "MOVEMENT": -2,
}


def choose_review_epoch(primary_epochs, night_row):
    if bool(night_row["sleep_at_right_boundary"]):
        return primary_epochs.sort_values("onset").iloc[-1], "right_boundary_last_epoch"
    high = primary_epochs.loc[primary_epochs.qc_reason.eq("high_log_ptp")]
    if not high.empty:
        return high.sort_values("qc_score", ascending=False).iloc[0], "highest_high_log_ptp"
    unavailable = primary_epochs.loc[primary_epochs.qc_reason.eq("qc_reference_unavailable")]
    if not unavailable.empty:
        return unavailable.sort_values("onset").iloc[0], "first_qc_reference_unavailable"
    target = primary_epochs.loc[primary_epochs.stage.isin(["N2", "S3", "S4"])]
    finite = target.loc[target.qc_score.notna()]
    if not finite.empty:
        return finite.sort_values("qc_score", ascending=False).iloc[0], "highest_finite_qc_score"
    if target.empty:
        raise ValueError("No target-NREM epoch available for review")
    return target.iloc[0], "first_target_nrem"


def render_night_review(record_key, manifest_row, night_row, features, data_root, cfg, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    epoch_path = Path(features) / "epochs" / f"{record_key}.csv"
    epochs = pd.read_csv(epoch_path, dtype={"subject_id": str, "record_key": str})
    primary = epochs.loc[epochs.channel.eq(cfg["primary_channel"])].copy()
    selected, selection_reason = choose_review_epoch(primary, night_row)

    root = Path(data_root).resolve()
    psg = (root / str(manifest_row["psg_relpath"])).resolve()
    if not psg.is_relative_to(root) or not psg.is_file():
        raise ValueError("Invalid PSG path")
    raw = mne.io.read_raw_edf(
        psg, include=[cfg["primary_channel"]], preload=False, verbose="ERROR"
    )
    try:
        start = int(round(float(selected.onset) * cfg["sfreq"]))
        volts = raw.get_data(
            picks=[cfg["primary_channel"]], start=start,
            stop=start + cfg["epoch_seconds"] * cfg["sfreq"],
        )[0]
    finally:
        raw.close()
    if len(volts) != cfg["epoch_seconds"] * cfg["sfreq"]:
        raise ValueError("Incomplete review epoch")
    frequencies, psd = epoch_psd(volts, cfg["sfreq"], segment_seconds=4)

    fig, axes = plt.subplots(4, 1, figsize=(12, 12), constrained_layout=True)
    axes[0].step(
        primary.onset / 3600, primary.stage.map(STAGE_CODES), where="post", lw=0.8
    )
    axes[0].axvline(float(selected.onset) / 3600, color="red", lw=1)
    axes[0].axvline(float(night_row["lights_off_seconds"]) / 3600, color="black", ls="--", lw=0.8)
    axes[0].set(
        ylabel="Stage code", xlabel="Hours since recording start",
        yticks=list(STAGE_CODES.values()), yticklabels=list(STAGE_CODES.keys()),
        title="Main-window hypnogram; red=selected epoch, dashed=LightsOff",
    )
    target = primary.loc[primary.stage.isin(["N2", "S3", "S4"])]
    axes[1].scatter(target.onset / 3600, target.qc_score, s=6, alpha=0.7)
    axes[1].axhline(cfg["qc_k"], color="red", ls="--", lw=0.8)
    axes[1].axvline(float(selected.onset) / 3600, color="red", lw=1)
    axes[1].set(xlabel="Hours", ylabel="Raw-MAD score", title="Target-NREM QC score")
    axes[2].plot(np.arange(len(volts)) / cfg["sfreq"], volts * 1e6, lw=0.6)
    axes[2].set(xlabel="Seconds", ylabel="EEG (µV)", title="Selected 30 s epoch")
    axes[3].semilogy(frequencies, np.maximum(psd, 1e-12), lw=0.8)
    axes[3].axvspan(0.75, 4.5, color="orange", alpha=0.25)
    axes[3].set(xlim=(0, 40), xlabel="Hz", ylabel="µV²/Hz", title="Welch PSD")
    score = "NA" if pd.isna(selected.qc_score) else f"{float(selected.qc_score):.3f}"
    fig.suptitle(
        f"{record_key} | {night_row['status']} | {night_row['stage4_reason']}\n"
        f"epoch={int(selected.epoch_index)} onset={float(selected.onset):.0f}s "
        f"stage={selected.stage} qc={selected.qc_reason} score={score}",
        fontsize=10,
    )
    fig.savefig(out / "review.png", dpi=140)
    plt.close(fig)

    selected.to_frame().T.to_csv(out / "selected_epoch.csv", index=False)
    context = {
        "record_key": record_key,
        "selection_reason": selection_reason,
        "selected_epoch_index": int(selected.epoch_index),
        "selected_onset": float(selected.onset),
        "selected_stage": str(selected.stage),
        "selected_qc_reason": str(selected.qc_reason),
        "stage4_status": str(night_row["status"]),
        "stage4_reason": str(night_row["stage4_reason"]),
        "valid_nrem_minutes": float(night_row["valid_nrem_minutes"]),
        "rejection_rate": float(night_row["rejection_rate"]),
        "qc_unavailable_epochs": int(night_row["qc_unavailable_epochs"]),
        "unknown_movement_epochs": int(night_row["unknown_movement_epochs"]),
        "sleep_at_right_boundary": bool(night_row["sleep_at_right_boundary"]),
        "left_boundary_review_required": bool(night_row["left_boundary_review_required"]),
        "age_sex_hidden_from_review": True,
        "epoch_table_sha256": sha256(epoch_path),
        "review_png_sha256": sha256(out / "review.png"),
    }
    (out / "context.json").write_text(
        json.dumps(context, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return context
