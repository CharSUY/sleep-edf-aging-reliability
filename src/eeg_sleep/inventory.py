from pathlib import Path

import pandas as pd

def record_key(path):
    """Return the seven-character key shared by one PSG/Hypnogram pair."""
    return Path(path).name[:7]

def parse_file_name(path):
    """Extract record, subject and night identifiers from a SC PSG file name."""
    name = Path(path).name

    if not name.endswith("-PSG.edf") or len(name) < 8:
        raise ValueError(f"Unexpected PSG filename: {name}")

    return{
        "record_key": name[:7],
        "subject_id": name[3:5],
        "night": int(name[5]),
    }

def build_file_inventory(data_root):
    """Return one row per PSG and its matched hypnogram."""
    data_root = Path(data_root)
    sc_dir = data_root / "sleep-cassette"

    if not sc_dir.is_dir():
        raise FileNotFoundError(f"Missing directory: {sc_dir}")

    psg_files = sorted(sc_dir.glob("*-PSG.edf"))
    hyp_files = sorted(sc_dir.glob("*-Hypnogram.edf"))

    hyp_by_key = {}
    for hyp_path in hyp_files:
        key = record_key(hyp_path)
        if key in hyp_by_key:
            raise ValueError(f"Duplicate hypnogram key: {key}")
        hyp_by_key[key] = hyp_path

    rows = []
    for psg_path in psg_files:
        info = parse_file_name(psg_path)
        hyp_path = hyp_by_key.get(info["record_key"])

        rows.append({
            **info,
            "psg_relpath": psg_path.relative_to(data_root).as_posix(),
            "hyp_relpath": (
                hyp_path.relative_to(data_root).as_posix()
                if hyp_path is not None
                else ""
            ),
            "pair_status": "PASS" if hyp_path is not None else "FAIL",
        })

    inventory = pd.DataFrame(rows)

    if inventory.empty:
        raise ValueError(f"No PSG files were found in {sc_dir}")
    if not inventory["record_key"].is_unique:
        raise ValueError("Duplicate PSG record keys")

    return inventory
