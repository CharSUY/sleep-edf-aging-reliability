from argparse import ArgumentParser
from pathlib import Path

from eeg_sleep.inventory import build_file_inventory
from eeg_sleep.metadata import (
    read_subject_metadata,
    merge_inventory_metadata,
)

def parse_args():
    parser = ArgumentParser()
    parser.add_argument(
        "--data_root", 
        type=Path, 
        required=True, 
        help="Root directory of the data"
    )
    parser.add_argument(
        "--output", 
        type=Path, 
        required=True, 
        help="Target path for the manifest CSV"
    )
    return parser.parse_args()

def main():
    args = parse_args()

    inventory = build_file_inventory(args.data_root)
    metadata = read_subject_metadata(args.data_root / "SC-subjects.xls")
    manifest = merge_inventory_metadata(inventory, metadata)

    if len(manifest) != 153:
        raise ValueError(f"Expected 153 records, found {len(manifest)} records")
    if manifest["subject_id"].nunique() != 78:
        raise ValueError("Expected 78 unique subjects")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    manifest.to_csv(args.output, index=False)

    print(f"Saved {len(manifest)} records to {args.output}")

if __name__ == "__main__":
    main()
