import argparse
import hashlib
import logging
from pathlib import Path

import pandas as pd

from eeg_sleep.edf_validation import inspect_one_record

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer")
    checkpoint = args.output.with_suffix(".checkpoint.csv")
    for target in (args.output, args.log, checkpoint):
        if target.exists():
            raise FileExistsError(f"Choose a new output/log name: {target}")
        if target.resolve().is_relative_to(args.data_root.resolve()):
            raise ValueError("Output must not be inside the raw data directory")

    records = pd.read_csv(args.input, dtype={"subject_id": str}, keep_default_na=False)
    required = {
        "record_key", "subject_id", "night", 
        "psg_relpath", "hyp_relpath", "pair_status", 
        "age", "sex", "lights_off_time",
        }
    if not required.issubset(records.columns):
        raise ValueError("Record manifest is missing required columns")
    if len(records) != 153 or records["subject_id"].nunique() != 78:
        raise ValueError("Input must be the complete 153-record and 78-subject manifest")
    if records["record_key"].duplicated().any():
        raise ValueError("Duplicate record key")
    if records.duplicated(["subject_id", "night"]).any():
        raise ValueError("Duplicate subject-night key")

    selected = records if args.limit is None else records.head(args.limit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.log.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(args.log, encoding="utf-8"), logging.StreamHandler()],
    )
    logger = logging.getLogger(__name__)
    logger.info("Input SHA256=%s", hashlib.sha256(args.input.read_bytes()).hexdigest())
    logger.info("Selected=%s; complete manifest=%s", len(selected), args.limit is None)
    rows = []

    for number, row in enumerate(selected.to_dict("records"), start=1):
        try:
            fields = inspect_one_record(row, args.data_root)
        except (OSError, ValueError) as error:
            logger.exception("Read failure record=%s", row["record_key"])
            fields = {
                "validation_status": "FAIL",
                "validation_message": f"Read error:{type(error).__name__}; see local log",
            }
        rows.append({**row, **fields})
        logger.info("%s %s", row["record_key"], fields["validation_status"])
        if number % 20 == 0 or number == len(selected):
            pd.DataFrame(rows).to_csv(checkpoint, index=False)

    result = pd.DataFrame(rows)
    result.to_csv(args.output, index=False)
    logger.info("Status_counts=%s", result["validation_status"].value_counts().to_dict())
    logger.info("Output SHA256=%s", hashlib.sha256(args.output.read_bytes()).hexdigest())
    logger.info("Saved=%s; manual review still required", args.output)


if __name__ == "__main__":
    main()
