import json
import os
from pathlib import Path
from types import SimpleNamespace

import mne
import pytest
import numpy as np

import eeg_sleep.edf_validation as edf_validation

@pytest.fixture
def record_row():
    return {
        "record_key": "SC4001E",
        "pair_status": "PASS",
        "psg_relpath": "sleep-cassette/SC4001E0-PSG.edf",
        "hyp_relpath": "sleep-cassette/SC4001EC-Hypnogram.edf",
    }

@pytest.fixture
def fake_readers(monkeypatch):
    def install(sfreq=100.0, channels=None, durations=(60.0,)):
        if channels == None:
            channels = ["EEG Fpz-Cz", "EEG Pz-Oz"]
        raw = SimpleNamespace(
            info = {"sfreq": sfreq},
            n_times = int(60 * sfreq),
            ch_names = list(channels),
        )
        annotations = mne.Annotations(
            onset=[0.0] * len(durations),
            duration=list(durations),
            description=["Sleep stage 2"] * len(durations),
        )

        def read_psg(path, preload=False, verbose="ERROR"):
            assert Path(path).name == "SC4001E0-PSG.edf"
            assert preload == False
            return raw

        def read_hypnogram(path):
            assert Path(path).name == "SC4001EC-Hypnogram.edf"
            return annotations

        monkeypatch.setattr(edf_validation.mne.io, "read_raw_edf", read_psg)
        monkeypatch.setattr(edf_validation.mne, "read_annotations", read_hypnogram)

    return install

def test_valid_record_returns_pass(record_row, fake_readers, tmp_path):
    fake_readers()
    result = edf_validation.inspect_one_record(record_row, tmp_path)
    assert result["validation_status"] == "PASS"
    assert result["validation_message"] == ""
    assert result["sfreq"] == 100.0
    assert result["n_channels"] == 2
    assert result["psg_duration_s"] == pytest.approx(60.0)
    assert result["annotation_count"] == 1
    assert json.loads(result["channel_names"]) == ["EEG Fpz-Cz", "EEG Pz-Oz"]

def test_annotation_overrun_returns_warning(record_row, fake_readers, tmp_path):
    fake_readers(durations=(90.0,))
    result = edf_validation.inspect_one_record(record_row, tmp_path)
    assert result["validation_status"] == "WARNING"
    assert result["annotation_end_overrun_s"] == pytest.approx(30.0)
    assert "Annotation exceeds PSG" in result["validation_message"]

@pytest.mark.parametrize(
    "options, expected_message",
    [
        ({"channels": ["EEG Fpz-Cz"]}, "Missing channels"),
        ({"sfreq": 128.0}, "Unexpected sampling rate"),
        ({"durations": ()}, "No annotations"),
    ],
)
def test_invalid_structure_returns_fail(
    record_row, fake_readers, tmp_path, options, expected_message
):
    fake_readers(**options)
    result = edf_validation.inspect_one_record(record_row, tmp_path)
    assert result["validation_status"] == "FAIL"
    assert expected_message in result["validation_message"]
    if options.get("durations") == ():
        assert np.isnan(result["annotation_end_overrun_s"])

def test_failure_takes_priority_over_warning(record_row, fake_readers, tmp_path):
    fake_readers(channels=["EEG Fpz-Cz"], durations=(90.0,))
    result = edf_validation.inspect_one_record(record_row, tmp_path)
    assert result["validation_status"] == "FAIL"
    assert "Missing channels" in result["validation_message"]
    assert "Annotation exceeds PSG" in result["validation_message"]

def test_unpaired_record_stops_before_reading(record_row, monkeypatch, tmp_path):
    def must_not_read(*args, **kwargs):
        pytest.fail("An unpaired record must not reach the EDF reader")
    
    monkeypatch.setattr(edf_validation.mne.io, "read_raw_edf", must_not_read)
    row = {**record_row, "pair_status": "FAIL"}
    with pytest.raises(ValueError, match="complete file pair"):
        edf_validation.inspect_one_record(row, tmp_path)

def test_file_erroe_is_not_hiddden(record_row, monkeypatch, tmp_path):
    def missing_file(*args, **kwargs):
        raise FileNotFoundError("Synthetic missing EDF")

    monkeypatch.setattr(edf_validation.mne.io, "read_raw_edf", missing_file)
    with pytest.raises(FileNotFoundError, match="Synthetic missing EDF"):
        edf_validation.inspect_one_record(record_row, tmp_path)

def test_real_sc4001e_only(record_row):
    root_text = os.environ.get("EEG_SLEEP_DATA_ROOT")
    if root_text is None:
        pytest.skip("Set EEG_SLEEP_DATA_ROOT to run the real-data check")
    data_root = Path(root_text)
    assert data_root.is_dir(), f"Data directory does not exist: {data_root}"
    assert (data_root / record_row["psg_relpath"]).is_file()
    assert (data_root / record_row["hyp_relpath"]).is_file()

    result = edf_validation.inspect_one_record(record_row, data_root)
    assert result["sfreq"] == 100.0
    assert result["n_channels"] == 7
    assert result["annotation_count"] == 154
    assert result["psg_duration_s"] == pytest.approx(79500.0)
    assert result["annotation_end_overrun_s"] == pytest.approx(6900.0)
    assert result["validation_status"] == "WARNING"
    assert {"EEG Fpz-Cz", "EEG Pz-Oz"}.issubset(
        json.loads(result["channel_names"])
    )

