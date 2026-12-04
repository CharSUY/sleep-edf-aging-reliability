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


def test_alternate_power_and_stage_leave_sleep_denominator_intact():
    epochs = example().assign(swa_1_4_uv2=[10, 1000, 1, 1, 1, 1])
    narrow = summarize_epochs(epochs, "EEG Fpz-Cz", power_column="swa_1_4_uv2")
    n2 = summarize_epochs(epochs, "EEG Fpz-Cz", stages=["N2"], min_minutes=1)
    assert narrow["log_swa"] == pytest.approx(2)
    assert narrow["n_accepted_epochs"] == 2
    assert n2["valid_nrem_minutes"] == 0.5
    assert not n2["eligible"]
    assert narrow["sws_pct_tst"] == n2["sws_pct_tst"] == 50


def test_duplicate_epochs_rejected():
    df = example(); df.loc[1, "epoch_index"] = 0
    with pytest.raises(ValueError):
        summarize_epochs(df, "EEG Fpz-Cz")


def test_reference_unavailable_epoch_can_be_included_by_final_qc_pass():
    epochs = pd.DataFrame({
        "record_key": ["r"] * 4,
        "channel": ["x"] * 4,
        "epoch_index": range(4),
        "stage": ["N2", "N2", "S1", "W"],
        "hard_pass": [True] * 4,
        "qc_score": [np.nan, 0.0, np.nan, np.nan],
        "qc_pass": [True, True, False, False],
        "swa_uv2": [10.0, 100.0, 1.0, 1.0],
    })
    result = summarize_epochs(epochs, "x", min_minutes=1)
    assert result["n_accepted_epochs"] == 2
    assert result["valid_nrem_minutes"] == 1
    assert result["log_swa"] == pytest.approx(np.median([1.0, 2.0]))


def test_requested_k_is_applied_while_missing_reference_stays_included():
    epochs = pd.DataFrame({
        "record_key": ["r"] * 3,
        "channel": ["x"] * 3,
        "epoch_index": range(3),
        "stage": ["N2"] * 3,
        "hard_pass": [True] * 3,
        "qc_score": [np.nan, 5.0, 7.0],
        "qc_pass": [True, True, False],
        "swa_uv2": [10.0, 100.0, 1000.0],
    })
    strict = summarize_epochs(epochs, "x", k=4, min_minutes=0.5)
    relaxed = summarize_epochs(epochs, "x", k=8, min_minutes=0.5)
    assert strict["n_accepted_epochs"] == 1
    assert relaxed["n_accepted_epochs"] == 3
