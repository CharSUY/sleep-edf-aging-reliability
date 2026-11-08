from datetime import datetime, timezone

import mne
import numpy as np

from eeg_sleep.pipeline import process_record
from eeg_sleep.workflow import load_config


def test_single_record_pipeline_with_synthetic_eeg(monkeypatch, tmp_path):
    cfg = load_config("configs/analysis.yaml")
    rng = np.random.default_rng(51)
    time = np.arange(3000) / 100
    chunks = []
    for _ in range(131):
        amplitude = 20e-6 * np.exp(rng.normal(0, 0.1))
        chunks.append(
            amplitude * np.sin(2 * np.pi * 2 * time)
            + rng.normal(0, 1e-6, len(time))
        )
    chunks.append(rng.normal(0, 1e-6, len(time)))
    channel = np.concatenate(chunks)
    raw = mne.io.RawArray(
        np.stack([channel, channel * 0.9]),
        mne.create_info(cfg["channels"], 100, "eeg"),
        verbose="ERROR",
    )
    raw.set_meas_date(datetime(2000, 1, 1, 22, 0, tzinfo=timezone.utc))
    annotations = mne.Annotations(
        [0, 3930], [3930, 30], ["Sleep stage 2", "Sleep stage W"]
    )
    monkeypatch.setattr(mne.io, "read_raw_edf", lambda *args, **kwargs: raw)
    monkeypatch.setattr(mne, "read_annotations", lambda *args, **kwargs: annotations)
    for name in ("fake.edf", "fake-hyp.edf"):
        (tmp_path / name).write_bytes(b"synthetic")
    row = {
        "record_key": "SYN001", "subject_id": "00", "night": 1,
        "validation_status": "PASS", "psg_relpath": "fake.edf",
        "hyp_relpath": "fake-hyp.edf", "lights_off_time": "22:00:00",
    }
    epochs, summary = process_record(row, tmp_path, cfg)
    assert len(epochs) == 262
    assert epochs.n_samples.eq(3000).all()
    assert summary["tst_minutes"] == 65.5
    assert summary["eligible"]
    assert np.isfinite(summary["log_swa"])
    assert summary["sws_pct_tst"] == 0
