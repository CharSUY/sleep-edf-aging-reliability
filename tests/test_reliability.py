import numpy as np
import pytest

from eeg_sleep.reliability import icc_absolute_single, joint_bootstrap, residualize


@pytest.mark.parametrize(
    ("pairs", "expected"),
    [
        ([[1, 1], [2, 2], [3, 3]], 1.0),
        ([[1, 2], [2, 3], [3, 4]], 2 / 3),
        ([[1, 3], [2, 2], [3, 1]], -3.0),
    ],
)
def test_icc_known_results_and_night_exchange(pairs, expected):
    pairs = np.asarray(pairs)
    assert icc_absolute_single(pairs) == pytest.approx(expected)
    assert icc_absolute_single(pairs[:, ::-1]) == pytest.approx(expected)


def test_undefined_icc_raises():
    with pytest.raises(ValueError, match="Undefined ICC denominator"):
        icc_absolute_single(np.ones((5, 2)))


def test_adjustment_retains_differences_and_bootstrap_preserves_pairing():
    values = np.random.default_rng(10).normal(size=(20, 2, 2))
    covariates = np.column_stack([np.ones(20), np.arange(20), np.tile([0, 1], 10)])
    adjusted = residualize(values, covariates)
    np.testing.assert_allclose(adjusted[:, 1] - adjusted[:, 0], values[:, 1] - values[:, 0])
    draws = joint_bootstrap(values, covariates, 10, 123)
    indices = np.random.default_rng(123).integers(0, 20, size=20)
    raw = values[indices]
    for mode, sample in (("raw", raw), ("adjusted", residualize(raw, covariates[indices]))):
        result = draws.loc[draws["mode"].eq(mode) & draws["draw"].eq(0)].iloc[0]
        expected = [icc_absolute_single(sample[:, :, i]) for i in (0, 1)]
        np.testing.assert_allclose(
            [result.icc_swa, result.icc_sws, result.delta],
            [*expected, expected[0] - expected[1]],
        )
