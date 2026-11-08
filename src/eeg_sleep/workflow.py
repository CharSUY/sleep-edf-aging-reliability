"""Configuration, hashing, and provenance contracts for frozen analyses."""
from __future__ import annotations

import hashlib
import json
import platform
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_table(path):
    return pd.read_csv(path, dtype={"subject_id": str, "record_key": str})


def require_columns(table, columns, keys=None):
    missing = set(columns).difference(table.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    if keys and (table[keys].isna().any().any() or table.duplicated(keys).any()):
        raise ValueError(f"Missing or duplicate key: {keys}")


def write_json(path, value):
    Path(path).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def new_output(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)
    return path


def validate_config(cfg, frozen=True):
    required = {
        "protocol_version", "frozen", "pilot_reviewed", "reviewer",
        "protocol_path", "pilot_report", "manual_review_ledger",
        "epoch_seconds", "sfreq", "channels", "primary_channel",
        "primary_stages", "swa_band_hz", "window_hours", "window_rule",
        "min_nrem_minutes", "qc_rule", "qc_k", "qc_min_epochs",
        "qc_high_log_ptp_action", "qc_reference_unavailable_action", "welch",
        "night_swa_aggregation", "sws_denominator", "random_seed", "bootstrap",
    }
    if not isinstance(cfg, dict) or required.difference(cfg):
        raise ValueError(f"Incomplete configuration: {sorted(required.difference(cfg or {}))}")
    for key in ("window_hours", "min_nrem_minutes", "qc_k"):
        if not isinstance(cfg[key], (int, float)) or not np.isfinite(cfg[key]) or cfg[key] <= 0:
            raise ValueError(f"Invalid positive number: {key}")
    for key in ("random_seed", "qc_min_epochs", "bootstrap"):
        if type(cfg[key]) is not int or cfg[key] < 1:
            raise ValueError(f"Invalid integer: {key}")
    if cfg["epoch_seconds"] != 30 or cfg["sfreq"] != 100:
        raise ValueError("This implementation requires 30 seconds and 100 Hz")
    if cfg["channels"] != ["EEG Fpz-Cz", "EEG Pz-Oz"]:
        raise ValueError("Unexpected channels")
    if cfg["primary_channel"] != "EEG Fpz-Cz":
        raise ValueError("Primary configuration must use Fpz-Cz")
    if cfg["primary_stages"] != ["N2", "S3", "S4"] or cfg["swa_band_hz"] != [0.75, 4.5]:
        raise ValueError("Primary stages or band differ from Protocol")
    if cfg["window_rule"] != "lights_off_right_limit_with_contiguous_sleep_backtrack":
        raise ValueError("Unsupported main-sleep window rule")
    if cfg["qc_rule"] != "stage_channel_log_ptp_raw_mad":
        raise ValueError("Unsupported QC rule")
    if cfg["qc_high_log_ptp_action"] != "exclude_pending_auditable_human_override":
        raise ValueError("Unsupported high-log-PTP action")
    if cfg["qc_reference_unavailable_action"] != "retain_and_flag_for_full_qc_audit":
        raise ValueError("Unsupported missing-reference action")
    if cfg["night_swa_aggregation"] != "median_log10_epoch_swa":
        raise ValueError("Unsupported night SWA aggregation")
    if cfg["sws_denominator"] != ["S1", "N2", "S3", "S4", "REM"]:
        raise ValueError("Unexpected SWS denominator")
    welch = cfg["welch"]
    required_welch = {"window", "nperseg", "noverlap", "nfft", "detrend", "scaling", "average"}
    if not isinstance(welch, dict) or required_welch.difference(welch):
        raise ValueError("Incomplete Welch settings")
    if any(type(welch[key]) is not int for key in ("nperseg", "noverlap", "nfft")):
        raise ValueError("Welch lengths must be integers")
    if not (0 <= welch["noverlap"] < welch["nperseg"] <= 3000 and welch["nfft"] >= welch["nperseg"]):
        raise ValueError("Invalid Welch lengths")
    expected_welch = {
        "window": "hamming", "nperseg": 400, "noverlap": 200, "nfft": 400,
        "detrend": "constant", "scaling": "density", "average": "mean",
    }
    if welch != expected_welch:
        raise ValueError("Welch settings differ from the approved Stage 2 recommendation")
    if cfg["random_seed"] != 20261022 or cfg["bootstrap"] != 5000:
        raise ValueError("Frozen seeds or bootstrap count differ from Protocol")
    if frozen and (
        cfg["protocol_version"] != "1.0"
        or cfg["frozen"] is not True
        or cfg["pilot_reviewed"] is not True
        or not str(cfg["reviewer"]).strip()
    ):
        raise ValueError("Pilot review and Protocol v1.0 freeze are required")
    return cfg


def load_config(path, frozen=True):
    return validate_config(yaml.safe_load(Path(path).read_text(encoding="utf-8")), frozen)


def provenance(out, inputs, cfg, extra=None):
    info = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "packages": {
            package: version(package)
            for package in ("numpy", "pandas", "scipy", "mne", "statsmodels")
        },
        "inputs": {str(Path(path)): sha256(path) for path in inputs},
        "config": cfg,
        "source_sha256": {
            str(path): sha256(path)
            for folder in (Path(__file__).parent, Path("scripts"))
            for path in sorted(folder.glob("*.py"))
        },
        "extra": extra or {},
    }
    write_json(Path(out) / "provenance.json", info)
