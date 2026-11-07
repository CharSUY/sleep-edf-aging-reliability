import mne
import pandas as pd
import pytest

from eeg_sleep.staging import annotations_to_epochs
from eeg_sleep.staging import choose_window, lights_off_seconds
from datetime import datetime, timezone


@pytest.mark.parametrize("duration, expected_rows", [(30.0, 1), (60.0, 2)])
def test_duration_expands_to_epochs(duration, expected_rows):
    annotations = mne.Annotations([0.0], [duration], ["Sleep stage 2"])
    table = annotations_to_epochs(annotations, {"Sleep stage 2": "N2"})
    assert len(table) == expected_rows
    assert table["onset"].tolist() == [30.0 * i for i in range(expected_rows)]
    assert table["duration"].eq(30).all()
    assert table["stage"].eq("N2").all()


def test_non_multiple_duration_raises():
    annotations = mne.Annotations([0.0], [45.0], ["Sleep stage 2"])
    with pytest.raises(ValueError, match="epoch multiple"):
        annotations_to_epochs(annotations, {"Sleep stage 2": "N2"})


def test_unknown_description_remains_visible():
    annotations = mne.Annotations([0.0], [30.0], ["Unexpected label"])
    table = annotations_to_epochs(annotations, {"Sleep stage 2": "N2"})
    assert table.loc[0, "stage"] == "UNMAPPED"


def test_consecutive_annotations_keep_time_order():
    annotations = mne.Annotations(
        [0.0, 60.0], [60.0, 30.0], ["Sleep stage 2", "Sleep stage R"]
    )
    table = annotations_to_epochs(
        annotations, {"Sleep stage 2": "N2", "Sleep stage R": "REM"}
    )
    assert table["onset"].tolist() == [0.0, 30.0, 60.0]
    assert table["stage"].tolist() == ["N2", "N2", "REM"]


def test_clips_crossing_wake_and_retains_unknown_movement():
    ann = mne.Annotations([0, 30, 60], [30, 30, 120],
                          ["Movement time", "Sleep stage ?", "Sleep stage W"])
    result = annotations_to_epochs(ann, recording_duration=120)
    assert result.stage.tolist() == ["MOVEMENT", "UNKNOWN", "W", "W"]
    assert result.annotation_clipped.tolist() == [False, False, True, True]


@pytest.mark.parametrize("onsets,durations", [([0, 60], [30, 30]), ([0, 0], [30, 30]), ([1], [30])])
def test_gap_overlap_off_grid_stop(onsets, durations):
    ann = mne.Annotations(onsets, durations, ["Sleep stage W"] * len(onsets))
    with pytest.raises(ValueError):
        annotations_to_epochs(ann, recording_duration=90)


def test_sleep_overrun_stops():
    with pytest.raises(ValueError, match="exceeds PSG"):
        annotations_to_epochs(mne.Annotations([0], [90], ["Sleep stage 2"]), recording_duration=60)


def test_partial_last_epoch_not_padded():
    result = annotations_to_epochs(mne.Annotations([0], [90], ["Sleep stage W"]), recording_duration=75)
    assert result.onset.tolist() == [0, 30]


def test_midnight_and_window_preserves_internal_wake():
    start = datetime(2000, 1, 1, 22, tzinfo=timezone.utc)
    assert lights_off_seconds("00:30:00", start) == 9000
    ann = mne.Annotations([0, 30, 60, 90, 120], [30]*5,
                         ["Sleep stage W", "Sleep stage 2", "Sleep stage W", "Sleep stage R", "Sleep stage W"])
    table = annotations_to_epochs(ann, recording_duration=150)
    main, diagnostic = choose_window(table, 0, 150)
    assert main.stage.tolist() == ["N2", "W", "REM"]
    assert not diagnostic["sleep_at_right_boundary"]
    _, truncated = choose_window(table, 0, 150, hours=120/3600)
    assert truncated["sleep_at_right_boundary"]


def make_stage_table(stages, onsets=None):
    if onsets is None:
        onsets = [30 * index for index in range(len(stages))]
    return pd.DataFrame({"onset": onsets, "duration": 30, "stage": stages})


def test_lights_off_wake_does_not_backtrack():
    table = make_stage_table(["S1", "W", "N2", "W"])
    main, diagnostic = choose_window(table, lights_off=30, duration_s=120)
    assert main.onset.tolist() == [60]
    assert diagnostic["search_start_s"] == 30
    assert not diagnostic["left_backtrack_applied"]
    assert diagnostic["left_backtrack_stop_reason"] == "lights_off_wake_no_backtrack"
    assert not diagnostic["left_boundary_review_required"]


def test_sleep_at_lights_off_backtracks_to_preceding_wake():
    table = make_stage_table(["W", "S1", "N2", "S3", "W"])
    main, diagnostic = choose_window(table, lights_off=60, duration_s=150)
    assert main.onset.tolist() == [30, 60, 90]
    assert diagnostic["search_start_s"] == 30
    assert diagnostic["main_start_s"] == 30
    assert diagnostic["left_backtrack_applied"]
    assert diagnostic["left_backtrack_minutes"] == 0.5
    assert diagnostic["left_backtrack_stop_reason"] == "preceding_wake"
    assert not diagnostic["left_boundary_review_required"]


@pytest.mark.parametrize("stage", ["S1", "N2", "S3", "S4", "REM"])
def test_every_sleep_stage_is_sleep_at_lights_off(stage):
    table = make_stage_table([stage, stage, "W"])
    main, diagnostic = choose_window(table, lights_off=30, duration_s=90)
    assert main.onset.tolist() == [0, 30]
    assert diagnostic["lights_off_boundary_stage"] == stage
    assert diagnostic["left_backtrack_minutes"] == 0.5


@pytest.mark.parametrize("ambiguous", ["MOVEMENT", "UNKNOWN"])
def test_ambiguous_label_before_sleep_is_not_crossed(ambiguous):
    table = make_stage_table(["W", ambiguous, "N2", "S3", "W"])
    main, diagnostic = choose_window(table, lights_off=60, duration_s=150)
    assert main.onset.tolist() == [60, 90]
    assert diagnostic["search_start_s"] == 60
    assert diagnostic["left_boundary_review_required"]
    assert ambiguous.lower() in diagnostic["left_backtrack_stop_reason"]


def test_discontinuity_before_sleep_is_not_crossed():
    table = make_stage_table(["N2", "S3", "W"], onsets=[0, 60, 90])
    main, diagnostic = choose_window(table, lights_off=60, duration_s=120)
    assert main.onset.tolist() == [60]
    assert diagnostic["search_start_s"] == 60
    assert diagnostic["left_boundary_review_required"]
    assert diagnostic["left_backtrack_stop_reason"] == "annotation_discontinuity_before_sleep"


def test_twelve_hours_remains_a_right_side_limit():
    table = make_stage_table(["N2"] * 5 + ["W"])
    main, diagnostic = choose_window(table, lights_off=60, duration_s=180, hours=2/60)
    assert main.onset.tolist() == [0, 30, 60, 90, 120]
    assert diagnostic["requested_end_s"] == 180
    assert diagnostic["candidate_end_s"] == 180
    assert diagnostic["left_backtrack_minutes"] == 1
