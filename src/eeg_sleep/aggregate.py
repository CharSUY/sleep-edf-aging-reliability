"""Night-level summaries; stage-based denominators never use EEG QC."""
import numpy as np

from eeg_sleep.staging import SLEEP, TARGET


def summarize_epochs(
    epochs, channel, k=6, min_minutes=60, *, stages=TARGET, power_column="swa_uv2"
):
    single = epochs.loc[epochs.channel == channel]
    if single.empty or single.epoch_index.duplicated().any() or single.record_key.nunique() != 1:
        raise ValueError("Expected exactly one night and unique channel-epochs")
    target = single.loc[single.stage.isin(stages)]
    accepted = target.loc[
        target.hard_pass & (target.qc_score.isna() | (target.qc_score <= k))
    ]
    sleep = single.loc[single.stage.isin(SLEEP)]
    if sleep.empty:
        raise ValueError("No valid sleep stages")
    power = accepted[power_column]
    if not np.isfinite(power).all() or (power <= 0).any():
        raise ValueError(f"Invalid accepted-epoch power in {power_column}")
    result = {
        "channel": channel, "qc_k": k, "min_nrem_minutes": min_minutes,
        "log_swa": float(np.log10(power).median()) if len(accepted) else np.nan,
        "valid_nrem_minutes": len(accepted) / 2,
        "tst_minutes": len(sleep) / 2,
        "sws_pct_tst": 100 * sleep.stage.isin(["S3", "S4"]).mean(),
        "n_target_epochs": len(target), "n_accepted_epochs": len(accepted),
        "n_rejected_target_epochs": len(target) - len(accepted),
        "rejection_rate": 1 - len(accepted) / len(target) if len(target) else np.nan,
        "qc_unavailable_epochs": int(target.qc_score.isna().sum()),
        "eligible": len(accepted) / 2 >= min_minutes,
    }
    for seconds in (2, 8):
        name = f"swa_welch_{seconds}s"
        if name in accepted:
            result[f"log_swa_welch_{seconds}s"] = float(np.log10(accepted[name]).median()) if len(accepted) else np.nan
    return result
