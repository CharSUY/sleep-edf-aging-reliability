from pathlib import Path
import pandas as pd

def normalize_subject_metadata(raw):
    """Return standardized subject_night metadata columns"""
    required = {"subject", "night", "age", "sex (F=1)", "LightsOff"}
    missing = required.difference(raw.columns)
    if missing:
        raise ValueError(f"Missing metadata columns: {sorted(missing)}")

    metadata = raw.rename(columns={
        "subject": "subject_number",
        "sex (F=1)": "sex_code",
        "LightsOff": "lights_off_time",
    }).copy()

    metadata["subject_id"] = (
        metadata["subject_number"].astype(int).astype(str).str.zfill(2)
    )
    metadata["night"] = metadata["night"].astype(int)
    metadata["sex"] = metadata["sex_code"].map({1: "F", 2: "M"})

    if metadata["sex"].isna().any():
        raise ValueError("Unknown sex code in metadata")
    if metadata.duplicated(["subject_id", "night"]).any():
        raise ValueError("Duplicate subject-night metadata rows")

    return metadata[
        ["subject_id", "night", "age", "sex", "lights_off_time"]
    ]

def read_subject_metadata(metadata_path):
    """Read the original XLS without modifying it"""
    raw = pd.read_excel(Path(metadata_path), engine="xlrd")
    return normalize_subject_metadata(raw)

def merge_inventory_metadata(inventory, metadata):
    """Attach one metadata row to every inventory row"""
    merged = inventory.merge(
        metadata,
        on=["subject_id", "night"],
        how="left",
        validate="one_to_one",
    )

    required_values = ["age", "sex", "lights_off_time"]
    if merged[required_values].isna().any().any():
        raise ValueError("Some records did not receive complete metadata")

    return merged
