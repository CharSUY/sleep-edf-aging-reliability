import mne
import numpy as np
import pytest

from eeg_sleep.qc import get_epoch_data
from eeg_sleep.qc import hard_qc, add_qc_scores
import pandas as pd


@pytest.fixture
def synthetic_raw():
    data = np.arange(6000, dtype=float)[None, :] * 1e-9
    info = mne.create_info(["EEG Fpz-Cz"], sfreq=100, ch_types=["eeg"])
    return mne.io.RawArray(data, info, verbose="ERROR")


def test_epoch_has_exact_length_and_start(synthetic_raw):
    data = get_epoch_data(synthetic_raw, "EEG Fpz-Cz", onset=10.0)
    assert data.shape == (3000,)
    assert data[0] == pytest.approx(1000e-9)
    assert data[-1] == pytest.approx(3999e-9)


def test_epoch_can_end_at_recording_boundary(synthetic_raw):
    data = get_epoch_data(synthetic_raw, "EEG Fpz-Cz", onset=30.0)
    assert len(data) == 3000


@pytest.mark.parametrize("onset", [-0.01, 31.0])
def test_outside_recording_raises(synthetic_raw, onset):
    with pytest.raises(IndexError, match="outside"):
        get_epoch_data(synthetic_raw, "EEG Fpz-Cz", onset=onset)


@pytest.mark.parametrize("signal,reason", [(np.ones(2999), "wrong_length"), (np.full(3000,np.nan), "nonfinite"), (np.ones(3000), "flat")])
def test_hard_reasons(signal, reason):
    assert hard_qc(signal) == (False, reason)


def test_qc_groups_separate_stage_and_night_and_one_sided():
    rows = []
    for record in ["a", "b"]:
        for stage in ["N2", "S3"]:
            for exponent in [-2, -1, 0, 1, 2, 20]:
                rows.append(dict(record_key=record, channel="x", stage=stage, hard_pass=True,
                                 ptp_uv=10.0**(exponent + (2 if stage == "S3" else 0))))
    scored = add_qc_scores(pd.DataFrame(rows))
    assert scored.qc_pass.sum() == 20
    assert scored.iloc[0].qc_pass  # low amplitude is not an upper-tail failure
    assert scored.iloc[5].qc_reason == "high_log_ptp"
    assert scored.iloc[0].qc_score == pytest.approx(scored.iloc[6].qc_score)


def test_zero_mad_reference_is_explicit():
    df = pd.DataFrame([dict(record_key="a", channel="x",stage="N2",hard_pass=True,ptp_uv=10)]*5)
    result = add_qc_scores(df)
    assert result.qc_pass.all()
    assert result.qc_reason.eq("qc_reference_unavailable").all()


def test_too_few_reference_epochs_are_retained_and_flagged():
    df = pd.DataFrame([
        dict(record_key="a", channel="x", stage="S3", hard_pass=True, ptp_uv=value)
        for value in [10, 20, 30, 40]
    ])
    result = add_qc_scores(df, min_epochs=5)
    assert result.qc_pass.all()
    assert result.qc_score.isna().all()
    assert result.qc_reason.eq("qc_reference_unavailable").all()


def test_reference_unavailable_does_not_override_hard_failure():
    df = pd.DataFrame([
        dict(record_key="a", channel="x", stage="N2", hard_pass=False, ptp_uv=10)
    ])
    result = add_qc_scores(df)
    assert not result.qc_pass.iloc[0]
    assert result.qc_reason.iloc[0] == "hard_failure"
