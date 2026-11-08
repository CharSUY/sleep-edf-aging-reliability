import numpy as np

from eeg_sleep.staging import TARGET


def get_epoch_data(raw, channel, onset, duration=30):
    sfreq = raw.info["sfreq"]
    start = int(round(onset * sfreq))
    stop = int(round((onset + duration) * sfreq))
    if start < 0 or stop > raw.n_times:
        raise IndexError("Epoch is outside the recording")
    data = raw.get_data(picks=[channel], start=start, stop=stop)[0]
    if data.size != int(duration * sfreq):
        raise ValueError("Unexpected epoch length")
    return data


def hard_qc(volts):
    x = np.asarray(volts)
    if x.shape != (3000,):
        return False, "wrong_length"
    if not np.isfinite(x).all():
        return False, "nonfinite"
    if np.ptp(x) == 0:
        return False, "flat"
    return True, ""


def add_qc_scores(epochs, k=6, min_epochs=5):
    """Score upper-tail amplitude and retain hard-pass epochs lacking a reference.

    A missing MAD reference is an audit flag, not artifact evidence. Such
    target-NREM epochs pass this automated screen when hard QC passed, while
    keeping ``qc_reference_unavailable`` as their reason for later audit.
    """
    epochs = epochs.copy()
    for column in ["qc_score", "qc_center", "qc_mad", "qc_reference_n"]:
        epochs[column] = np.nan
    valid = epochs.hard_pass & epochs.stage.isin(TARGET)
    for _, indices in epochs.loc[valid].groupby(["record_key", "channel", "stage"]).groups.items():
        values = np.log10(epochs.loc[indices, "ptp_uv"].to_numpy())
        center = np.median(values)
        mad = np.median(np.abs(values - center))
        epochs.loc[indices, ["qc_center", "qc_mad", "qc_reference_n"]] = [center, mad, len(values)]
        if len(values) >= min_epochs and mad > 0:
            epochs.loc[indices, "qc_score"] = (values - center) / mad
    reference_available = epochs.qc_score.notna()
    epochs["qc_pass"] = (
        epochs.hard_pass
        & epochs.stage.isin(TARGET)
        & (~reference_available | (epochs.qc_score <= k))
    )
    epochs["qc_reason"] = np.select(
        [~epochs.hard_pass, ~epochs.stage.isin(TARGET), epochs.qc_score.isna(), epochs.qc_score > k],
        ["hard_failure", "outside_target_nrem", "qc_reference_unavailable", "high_log_ptp"],
        default="accepted",
    )
    return epochs
