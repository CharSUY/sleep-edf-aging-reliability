import numpy as np
import pandas as pd

STAGE_MAP = {
    "Sleep stage W": "W", "Sleep stage 1": "S1", "Sleep stage 2": "N2",
    "Sleep stage 3": "S3", "Sleep stage 4": "S4", "Sleep stage R": "REM",
    "Movement time": "MOVEMENT", "Sleep stage M": "MOVEMENT",
    "Sleep stage ?": "UNKNOWN",
}
SLEEP = ["S1", "N2", "S3", "S4", "REM"]
TARGET = ["N2", "S3", "S4"]


def annotations_to_epochs(annotations, stage_map=None, epoch_seconds=30, recording_duration=None):
    """Expand relative annotations; clip only out-of-record W/UNKNOWN tails.

    Preserve original labels and clipping in every retained row. In production,
    require complete contiguous coverage from PSG time zero to its last epoch.
    """
    stage_map = STAGE_MAP if stage_map is None else stage_map
    if annotations.orig_time is not None:
        raise ValueError("Absolute annotation origin requires alignment review")
    rows = []
    previous_end = 0.0
    for onset, duration, description in zip(
        annotations.onset, annotations.duration, annotations.description
    ):
        if not np.isfinite([onset, duration]).all() or onset < 0 or duration <= 0:
            raise ValueError("Invalid annotation interval")
        if not np.isclose(onset / epoch_seconds, round(onset / epoch_seconds), rtol=0, atol=1e-8):
            raise ValueError("Off-grid annotation onset")
        if not np.isclose(onset, previous_end, rtol=0, atol=1e-6):
            raise ValueError("Annotation gap, overlap or missing initial coverage")
        n_epochs = int(round(duration / epoch_seconds))
        if not np.isclose(duration, n_epochs * epoch_seconds, rtol=0, atol=1e-6):
            raise ValueError("Annotation duration is not an epoch multiple")
        previous_end = onset + duration
        stage = stage_map.get(description, "UNMAPPED")
        clipped = recording_duration is not None and previous_end > recording_duration
        if recording_duration is not None and stage == "UNMAPPED":
            raise ValueError("Unmapped label requires review")
        if clipped and stage not in ["W", "UNKNOWN"]:
            raise ValueError("Non-wake/unknown annotation exceeds PSG")
        for index in range(n_epochs):
            start = onset + index * epoch_seconds
            if recording_duration is not None and start + epoch_seconds > recording_duration:
                continue
            rows.append({
                "onset": start,
                "duration": epoch_seconds,
                "stage": stage, "original_label": description,
                "annotation_clipped": clipped,
            })
    table = pd.DataFrame(rows)
    if table.empty:
        raise ValueError("No complete epochs")
    if recording_duration is not None and len(table) != int(recording_duration // epoch_seconds):
        raise ValueError("Incomplete PSG annotation coverage")
    return table


def lights_off_seconds(text, recording_start):
    """EDF clock and metadata clock are interpreted on the same local day cycle."""
    if recording_start is None:
        raise ValueError("Missing recording start clock")
    h, m, s = map(float, str(text).split(":"))
    if not (0 <= h < 24 and 0 <= m < 60 and 0 <= s < 60):
        raise ValueError("Invalid LightsOff clock")
    start = recording_start.hour * 3600 + recording_start.minute * 60 + recording_start.second
    return (h * 3600 + m * 60 + s - start) % 86400


def _resolve_left_search_start(table, lights_off):
    """Return an auditable lower search bound around the LightsOff epoch.

    Continuous sleep that already spans LightsOff is followed backwards until
    wake, the start of the recording, or an ambiguous/discontinuous boundary.
    Ambiguous labels and gaps are never crossed silently.
    """
    ordered = table.sort_values("onset").reset_index(drop=True)
    boundary = ordered.loc[
        (ordered.onset <= lights_off)
        & (ordered.onset + ordered.duration > lights_off)
    ]
    if len(boundary) != 1:
        return float(lights_off), {
            "lights_off_boundary_stage": "MISSING_OR_NONUNIQUE",
            "left_backtrack_applied": False,
            "left_backtrack_minutes": 0.0,
            "left_backtrack_stop_reason": "lights_off_epoch_missing_or_nonunique",
            "left_boundary_review_required": True,
        }

    position = int(boundary.index[0])
    boundary_stage = str(ordered.loc[position, "stage"])
    if boundary_stage not in SLEEP:
        ambiguous = boundary_stage in ["MOVEMENT", "UNKNOWN", "UNMAPPED"]
        reason = (
            "lights_off_wake_no_backtrack"
            if boundary_stage == "W"
            else "lights_off_ambiguous_no_backtrack"
        )
        return float(lights_off), {
            "lights_off_boundary_stage": boundary_stage,
            "left_backtrack_applied": False,
            "left_backtrack_minutes": 0.0,
            "left_backtrack_stop_reason": reason,
            "left_boundary_review_required": bool(ambiguous),
        }

    search_start = float(ordered.loc[position, "onset"])
    stop_reason = "recording_start"
    review_required = False
    while position > 0:
        current = ordered.loc[position]
        previous = ordered.loc[position - 1]
        previous_end = float(previous.onset + previous.duration)
        if not np.isclose(previous_end, float(current.onset), rtol=0, atol=1e-6):
            stop_reason = "annotation_discontinuity_before_sleep"
            review_required = True
            break
        previous_stage = str(previous.stage)
        if previous_stage in SLEEP:
            search_start = float(previous.onset)
            position -= 1
            continue
        if previous_stage == "W":
            stop_reason = "preceding_wake"
        else:
            stop_reason = f"preceding_{previous_stage.lower()}_requires_review"
            review_required = True
        break

    backtrack_minutes = max(0.0, (float(lights_off) - search_start) / 60)
    return search_start, {
        "lights_off_boundary_stage": boundary_stage,
        "left_backtrack_applied": bool(backtrack_minutes > 0),
        "left_backtrack_minutes": float(backtrack_minutes),
        "left_backtrack_stop_reason": stop_reason,
        "left_boundary_review_required": bool(review_required),
    }


def choose_window(table, lights_off, duration_s, hours=12):
    """Choose first-to-last sleep with a right limit and auditable left backtrack.

    ``hours`` limits only the right-side search to LightsOff + hours. If sleep
    spans LightsOff, its continuous pre-LightsOff portion is included. A
    truncation or ambiguous-left flag is review evidence, never permission to
    silently exclude a night.
    """
    requested_end = lights_off + hours * 3600
    end = min(requested_end, duration_s)
    search_start, left = _resolve_left_search_start(table, lights_off)
    candidate = table.loc[
        (table.onset >= search_start) & (table.onset + table.duration <= end)
    ]
    if candidate.empty:
        raise ValueError("No complete epochs inside candidate window")
    sleeping = candidate.loc[candidate.stage.isin(SLEEP)]
    if sleeping.empty:
        raise ValueError("No sleep inside candidate window")
    first, last = sleeping.onset.min(), sleeping.onset.max()
    main = candidate.loc[candidate.onset.between(first, last)].copy()
    before = table.loc[(table.onset < lights_off) & (table.onset + 30 >= lights_off)]
    after = table.loc[(table.onset >= end) & (table.onset < end + 3600)]
    diagnostics = {
        "lights_off_seconds": float(lights_off),
        "search_start_s": float(search_start),
        "candidate_start_s": float(search_start),
        "candidate_end_s": float(end),
        "requested_end_s": float(requested_end), "recording_limits_candidate": requested_end > duration_s,
        "sleep_at_left_boundary": bool(left["lights_off_boundary_stage"] in SLEEP),
        "sleep_at_right_boundary": bool(candidate.iloc[-1].stage in SLEEP),
        "sleep_minutes_next_hour": float(after.stage.isin(SLEEP).sum() / 2),
        "main_start_s": float(first), "main_end_s": float(last + 30),
        "last_sleep_to_candidate_end_minutes": float((end - last - 30) / 60),
        "unknown_movement_epochs": int(main.stage.isin(["UNKNOWN", "MOVEMENT"]).sum()),
        **left,
    }
    return main.reset_index(drop=True), diagnostics
