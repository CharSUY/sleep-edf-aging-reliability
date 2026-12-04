import numpy as np
import pandas as pd


def icc_absolute_single(values):
    values = np.asarray(values, dtype=float)
    if values.ndim != 2 or values.shape[1] != 2 or len(values) < 3:
        raise ValueError("ICC input must contain at least three subjects and two nights")
    if not np.isfinite(values).all():
        raise ValueError("ICC input contains nonfinite values")
    n, k = values.shape
    grand = values.mean()
    ss_subject = k * np.sum((values.mean(axis=1) - grand) ** 2)
    ss_night = n * np.sum((values.mean(axis=0) - grand) ** 2)
    residual = values - values.mean(axis=1, keepdims=True) - values.mean(axis=0) + grand
    ms_subject = ss_subject / (n - 1)
    ms_night = ss_night / (k - 1)
    ms_error = np.sum(residual ** 2) / ((n - 1) * (k - 1))
    denominator = ms_subject + (k - 1) * ms_error + k * (ms_night - ms_error) / n
    if denominator <= 0 or not np.isfinite(denominator):
        raise ValueError("Undefined ICC denominator")
    return float((ms_subject - ms_error) / denominator)


def residualize(values, covariates):
    if np.linalg.matrix_rank(covariates) != covariates.shape[1]:
        raise ValueError("Adjusted sample has rank-deficient covariates")
    means = values.mean(axis=1)
    beta = np.linalg.lstsq(covariates, means, rcond=None)[0]
    # Same subject-level prediction removed from both nights; night bias is retained.
    return values - (covariates @ beta)[:, None, :]


def joint_bootstrap(values, covariates, n_boot, seed):
    rng = np.random.default_rng(seed)
    rows = []
    for draw in range(n_boot):
        indices = rng.integers(0, len(values), size=len(values))
        for mode in ("raw", "adjusted"):
            try:
                sample = values[indices]
                if mode == "adjusted":
                    sample = residualize(sample, covariates[indices])
                swa = icc_absolute_single(sample[:, :, 0])
                sws = icc_absolute_single(sample[:, :, 1])
                rows.append({
                    "draw": draw, "mode": mode, "status": "PASS",
                    "icc_swa": swa, "icc_sws": sws, "delta": swa - sws,
                })
            except ValueError as error:
                rows.append({"draw": draw, "mode": mode, "status": "FAIL", "error": str(error)})
    return pd.DataFrame(rows)


def bland_altman(values):
    values = np.asarray(values, dtype=float)
    differences = values[:, 1] - values[:, 0]
    bias = float(differences.mean())
    spread = float(differences.std(ddof=1))
    return {
        "bias": bias, "loa_lower": bias - 1.96 * spread, "loa_upper": bias + 1.96 * spread
    }
