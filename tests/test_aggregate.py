import numpy as np
import pandas as pd
import pytest
from eeg_sleep.aggregate import summarize_epochs


def example():
    return pd.DataFrame({
        "record_key": ["a"] * 6, "channel": ["EEG Fpz-Cz"] * 6,
        "epoch_index": range(6), "stage": ["N2", "S3", "S4", "REM", "W", "UNKNOWN"],
        "hard_pass": [True] * 6, "qc_score": [0, 0, 10, np.nan, np.nan, np.nan],
        "swa_uv2": [1, 100, 10000, 1, 1, 1],
    })


def test_log_median_and_stage_denominator():
    result = summarize_epochs(example(), "EEG Fpz-Cz", min_minutes=1)
    assert result["log_swa"] == pytest.approx(1)  # not log10(median([1,100]))
    assert result["sws_pct_tst"] == 50  # rejected S4 still counts
    assert result["valid_nrem_minutes"] == 1
    assert result["eligible"]
    assert result["n_rejected_target_epochs"] == 1


def test_no_accepted_epochs_is_not_zero_swa():
    df = example(); df["qc_score"] = 10
    result = summarize_epochs(df, "EEG Fpz-Cz")
    assert np.isnan(result["log_swa"])
    assert not result["eligible"]


def test_duplicate_epochs_rejected():
    df = example(); df.loc[1, "epoch_index"] = 0
    with pytest.raises(ValueError):
        summarize_epochs(df, "EEG Fpz-Cz")
