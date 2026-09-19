from pathlib import Path
import pytest
from eeg_sleep.inventory import record_key, parse_file_name

def test_record_key_matches_pair():
    psg = Path("SC4001E0-PSG.edf")
    hyp = Path("SC4001EC-Hypnogram.edf")

    assert record_key(psg) == "SC4001E"
    assert record_key(hyp) == "SC4001E"

def test_parse_file_name():
    result = parse_file_name(Path("SC4001E0-PSG.edf"))

    assert result["record_key"] == "SC4001E"
    assert result["subject_id"] == "00"
    assert result["night"] == 1

def test_wrong_suffix_raises_error():
    with pytest.raises(ValueError):
        parse_file_name(Path("SC4001EC-Hypnogram.edf"))
