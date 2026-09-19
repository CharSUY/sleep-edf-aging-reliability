import pandas as pd
import pytest
from eeg_sleep.metadata import normalize_subject_metadata

def test_metadata_is_normalized():
    raw = pd.DataFrame({
        "subject": [0, 0],
        "night": [1, 2],
        "age": [33, 33],
        "sex (F=1)": [1, 1],
        "LightsOff": ["00:21:00", "21:45:00"],
    })

    result = normalize_subject_metadata(raw)

    assert result["subject_id"].tolist() == ["00", "00"]
    assert result["night"].tolist() == [1, 2]
    assert result["sex"].tolist() == ["F", "F"]

def test_unknown_sex_code_raises_error():
    raw = pd.DataFrame({
        "subject": [0],
        "night": [1],
        "age": [33],
        "sex (F=1)": [6],  # Invalid sex code
        "LightsOff": ["00:21:00"],
    })

    with pytest.raises(ValueError):
        normalize_subject_metadata(raw)