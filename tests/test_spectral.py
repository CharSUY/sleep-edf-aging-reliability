import numpy as np
import pytest

from eeg_sleep.spectral import compute_epoch_swa


def make_sine_volts(amplitude_uv=20.0, frequency_hz=2.0):
    time_seconds = np.arange(3000) / 100.0
    return amplitude_uv * 1e-6 * np.sin(2 * np.pi * frequency_hz * time_seconds)


def test_two_hz_power_has_correct_scale():
    result = compute_epoch_swa(make_sine_volts())
    expected_uv2 = 20.0 ** 2 / 2
    assert result["swa_uv2"] == pytest.approx(expected_uv2, rel=0.03)
    assert result["log_swa"] == pytest.approx(np.log10(result["swa_uv2"]))


def test_doubling_amplitude_quadruples_power():
    first = compute_epoch_swa(make_sine_volts(20.0))
    second = compute_epoch_swa(make_sine_volts(40.0))
    assert second["swa_uv2"] / first["swa_uv2"] == pytest.approx(4.0)


def test_outside_band_power_is_small():
    inside = compute_epoch_swa(make_sine_volts(frequency_hz=2.0))
    outside = compute_epoch_swa(make_sine_volts(frequency_hz=15.0))
    assert outside["swa_uv2"] < inside["swa_uv2"] * 0.01


def test_zero_signal_is_rejected():
    with pytest.raises(ValueError, match="finite and positive"):
        compute_epoch_swa(np.zeros(3000))
