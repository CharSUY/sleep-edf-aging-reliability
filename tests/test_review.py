import pandas as pd

from eeg_sleep.review import choose_review_epoch


def epochs():
    return pd.DataFrame({
        "epoch_index": [0, 1, 2], "onset": [0.0, 30.0, 60.0],
        "stage": ["N2", "N2", "N2"],
        "qc_reason": ["accepted", "high_log_ptp", "qc_reference_unavailable"],
        "qc_score": [1.0, 8.0, float("nan")],
    })


def test_highest_rejection_is_selected_for_ordinary_warning():
    row, reason = choose_review_epoch(epochs(), {"sleep_at_right_boundary": False})
    assert row.epoch_index == 1
    assert reason == "highest_high_log_ptp"


def test_last_epoch_is_selected_for_right_boundary_warning():
    row, reason = choose_review_epoch(epochs(), {"sleep_at_right_boundary": True})
    assert row.epoch_index == 2
    assert reason == "right_boundary_last_epoch"


def test_review_epoch_selection_does_not_require_demographics():
    row, _ = choose_review_epoch(epochs(), {"sleep_at_right_boundary": False})
    assert row.epoch_index == 1
