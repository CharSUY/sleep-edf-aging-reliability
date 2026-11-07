import numpy as np
from scipy.signal import welch

from eeg_sleep.qc import hard_qc


def epoch_psd(epoch_volts, sampling_rate=100, segment_seconds=4):
    passed, reason = hard_qc(epoch_volts)
    if not passed:
        raise ValueError(f"SWA must be finite and positive; hard QC: {reason}")
    nperseg = int(segment_seconds * sampling_rate)
    return welch(
        np.asarray(epoch_volts) * 1e6, fs=sampling_rate, window="hamming",
        nperseg=nperseg, noverlap=nperseg // 2, nfft=nperseg,
        detrend="constant", scaling="density", average="mean",
    )


def band_power(freqs, psd, low, high):
    # Insert exact edges for alternative Welch grids (e.g. 2-second segments).
    interior = freqs[(freqs > low) & (freqs < high)]
    grid = np.r_[low, interior, high]
    return float(np.trapezoid(np.interp(grid, freqs, psd), grid))


def compute_epoch_swa(epoch_volts, sampling_rate=100):
    freqs, psd = epoch_psd(epoch_volts, sampling_rate)
    swa_uv2 = band_power(freqs, psd, 0.75, 4.5)
    if not np.isfinite(swa_uv2) or swa_uv2 <= 0:
        raise ValueError("SWA must be finite and positive")
    return {"swa_uv2": swa_uv2, "log_swa": np.log10(swa_uv2)}


def spectrum_features(volts):
    passed, reason = hard_qc(volts)
    result = {"hard_pass": passed, "hard_reason": reason}
    if not passed:
        return result
    freqs, psd = epoch_psd(volts)
    uv = volts * 1e6
    primary = band_power(freqs, psd, 0.75, 4.5)
    if not np.isfinite(primary) or primary <= 0:
        return {"hard_pass": False, "hard_reason": "nonpositive_band_power"}
    result.update(
        swa_uv2=primary, log_swa=float(np.log10(primary)),
        swa_1_4_uv2=band_power(freqs, psd, 1, 4),
        ptp_uv=float(np.ptp(uv)), max_diff_uv=float(np.max(np.abs(np.diff(uv)))),
        power_0_5_30=band_power(freqs, psd, 0.5, 30),
        power_20_40=band_power(freqs, psd, 20, 40),
    )
    for seconds in (2, 8):
        f, p = epoch_psd(volts, segment_seconds=seconds)
        result[f"swa_welch_{seconds}s"] = band_power(f, p, 0.75, 4.5)
    return result
