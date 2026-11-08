"""Freeze the user-approved Stage 2 recommendations as Protocol v1.0 config."""
import argparse
from datetime import datetime, timezone
from pathlib import Path

import yaml

from eeg_sleep.workflow import load_config, sha256, validate_config, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--confirm-pilot-reviewed", action="store_true")
    args = parser.parse_args()
    cfg = load_config(args.draft, frozen=False)
    if not args.confirm_pilot_reviewed or not args.reviewer.strip():
        parser.error("Explicit pilot-review confirmation and reviewer are required")
    evidence = {
        "protocol": Path(cfg["protocol_path"]),
        "pilot_report": Path(cfg["pilot_report"]),
        "manual_review_ledger": Path(cfg["manual_review_ledger"]),
    }
    for label, path in evidence.items():
        if not path.is_file() or not path.read_bytes():
            raise ValueError(f"{label} is missing or empty: {path}")
    certificate = args.output.with_suffix(".freeze.json")
    if args.output.exists() or certificate.exists():
        raise FileExistsError("Choose a new configuration version; do not overwrite")
    cfg.update(
        protocol_version="1.0",
        frozen=True,
        pilot_reviewed=True,
        reviewer=args.reviewer.strip(),
    )
    validate_config(cfg)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    write_json(certificate, {
        "frozen_utc": datetime.now(timezone.utc).isoformat(),
        "draft_sha256": sha256(args.draft),
        "config_sha256": sha256(args.output),
        "evidence_sha256": {label: sha256(path) for label, path in evidence.items()},
        "reviewer": args.reviewer.strip(),
        "primary_results_visible_at_freeze": False,
    })
    print(f"Frozen configuration: {args.output}")


if __name__ == "__main__":
    main()
