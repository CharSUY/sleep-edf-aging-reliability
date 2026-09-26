import json
from pathlib import Path
import mne
import numpy as np

REQUIRED_CHANNELS = {"EEG Fpz-Cz", "EEG Pz-Oz"}

def inspect_one_record(row, data_root):
    """Read one PSG/Hypnogram pair and return validation fields"""
    data_root = Path(data_root)
    if row["pair_status"] != "PASS":
        raise ValueError("Record does not have a complete file pair")

    psg_path = data_root / row["psg_relpath"]
    hyp_path = data_root / row["hyp_relpath"]
    raw = mne.io.read_raw_edf(psg_path, preload=False, verbose="ERROR")
    annotations = mne.read_annotations(hyp_path)

    sfreq = float(raw.info["sfreq"])
    psg_duration_s = raw.n_times / sfreq
    missing_channels = sorted(REQUIRED_CHANNELS.difference(raw.ch_names))
    messages = []

    if len(annotations) == 0:
        annotation_end_overrun_s = np.nan
        messages.append("No annotations")
    else:
        annotation_end_s = float(np.max(annotations.onset + annotations.duration))
        annotation_end_overrun_s = max(0.0, annotation_end_s - psg_duration_s)

    if missing_channels:
        messages.append(f"Missing channels: {missing_channels}")
    if sfreq != 100.0:
        messages.append(f"Unexpected sampling rate: {sfreq}")
    if np.isfinite(annotation_end_overrun_s) and annotation_end_overrun_s > 0:
        messages.append(f"Annotation exceeds PSG by {annotation_end_overrun_s:.1f} s")
    
    hard_failure = bool(missing_channels) or sfreq != 100.0 or len(annotations) == 0
    status = "FAIL" if hard_failure else ("WARNING" if messages else "PASS")

    return{
        "sfreq": sfreq,
        "n_channels": len(raw.ch_names),
        "channel_names": json.dumps(raw.ch_names),
        "psg_duration_s": psg_duration_s,
        "annotation_count": len(annotations),
        "annotation_end_overrun_s": annotation_end_overrun_s,
        "validation_status": status,
        "validation_message": "; ".join(messages),
    }
