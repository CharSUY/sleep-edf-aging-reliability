import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from eeg_sleep.workflow import require_columns


def prepare_model_input(table):
    require_columns(table, ["subject_id", "night", "age", "sex", "log_swa"], ["subject_id", "night"])
    if table["sex"].isna().any() or not table["sex"].isin(["F", "M"]).all():
        raise ValueError("Invalid sex coding")
    if not np.isfinite(table[["age", "log_swa", "night"]].to_numpy()).all():
        raise ValueError("Nonfinite model input")
    if not table["night"].isin([1, 2]).all():
        raise ValueError("Unexpected night")
    if (table.groupby("subject_id")[["age", "sex"]].nunique() != 1).any().any():
        raise ValueError("Age or sex changes within a subject")
    if table["subject_id"].nunique() < 5 or table["age"].nunique() < 2:
        raise ValueError("Insufficient subjects or age variation for this model")
    table = table.copy()
    table["age10_c"] = (table["age"] - 60) / 10
    return table


def fit_age(table):
    table = prepare_model_input(table)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = smf.mixedlm(
            "log_swa ~ age10_c + C(sex) + C(night)",
            data=table, groups=table["subject_id"], re_formula="1",
        ).fit(reml=True, method="lbfgs")
    if not result.converged:
        raise RuntimeError("Mixed model did not converge")
    beta = float(result.params["age10_c"])
    low, high = result.conf_int().loc["age10_c"]
    if not np.isfinite([beta, low, high]).all():
        raise RuntimeError("Nonfinite age estimate or interval")
    summary = {
        "estimate": beta, "ci_lower": float(low), "ci_upper": float(high),
        "p_value": float(result.pvalues["age10_c"]),
        "percent_change": 100 * (10 ** beta - 1),
        "percent_ci_lower": 100 * (10 ** float(low) - 1),
        "percent_ci_upper": 100 * (10 ** float(high) - 1),
        "n_subjects": int(table["subject_id"].nunique()), "n_nights": len(table),
        "converged": True,
        "warnings": "; ".join(str(w.message) for w in caught),
    }
    return result, summary


def subject_mean_ols(table):
    table = prepare_model_input(table)
    means = table.groupby("subject_id", as_index=False).agg(
        age10_c=("age10_c", "first"), sex=("sex", "first"), log_swa=("log_swa", "mean")
    )
    result = smf.ols("log_swa ~ age10_c + C(sex)", data=means).fit(cov_type="HC3")
    return means, result
