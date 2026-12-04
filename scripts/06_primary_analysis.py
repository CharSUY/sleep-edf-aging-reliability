import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

from eeg_sleep.models import fit_age, prepare_model_input, subject_mean_ols
from eeg_sleep.workflow import load_config, new_output, provenance, read_table, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = load_config(args.config)
    data = prepare_model_input(read_table(args.input))
    out = new_output(args.output)
    provenance(out, [args.input, args.config], cfg)
    data.to_csv(out / "model_input.csv", index=False)
    data.describe(include="all").to_csv(out / "descriptive.csv")
    subjects = data.drop_duplicates("subject_id")
    write_json(out / "sample_coverage.json", {
        "n_subjects": len(subjects),
        "n_nights": len(data),
        "age_min": float(subjects["age"].min()),
        "age_max": float(subjects["age"].max()),
        "subjects_by_sex": subjects["sex"].value_counts().to_dict(),
        "nights_by_night_number": {
            str(k): int(v) for k, v in data["night"].value_counts().items()
        },
        "subjects_by_number_of_nights": {
            str(k): int(v) for k, v in data.groupby("subject_id").size().value_counts().items()
        },
        "missing_model_values": data[[
            "subject_id", "night", "age", "sex", "log_swa", "age10_c"
        ]].isna().sum().to_dict(),
    })
    try:
        result, estimate = fit_age(data)
    except (ValueError, RuntimeError, np.linalg.LinAlgError) as error:
        write_json(out / "status.json", {"status": "FAIL", "error": str(error)})
        raise
    pd.DataFrame([estimate]).to_csv(out / "age_effect.csv", index=False)
    (out / "model_summary.txt").write_text(result.summary().as_text(), encoding="utf-8")
    fixed = result.fe_params.index
    coefficients = pd.DataFrame({
        "estimate": result.fe_params, "ci_lower": result.conf_int().loc[fixed, 0],
        "ci_upper": result.conf_int().loc[fixed, 1], "p_value": result.pvalues.loc[fixed],
    })
    coefficients.to_csv(out / "fixed_effects.csv")
    diagnostic = data.copy()
    diagnostic["fitted"] = result.fittedvalues
    diagnostic["residual"] = result.resid
    diagnostic.to_csv(out / "diagnostics.csv", index=False)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].scatter(diagnostic["fitted"], diagnostic["residual"])
    axes[0].axhline(0, color="black")
    axes[0].set(xlabel="Fitted log-SWA", ylabel="Conditional residual")
    sm.qqplot(diagnostic["residual"].to_numpy(), line="s", ax=axes[1])
    fig.savefig(out / "residuals.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    fig, ax = plt.subplots()
    for _, group in data.groupby("subject_id"):
        ax.plot(group["age"], group["log_swa"], "o-", alpha=0.4)
    ax.set(xlabel="Age (years)", ylabel="Night log10 SWA")
    fig.savefig(out / "age_swa.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    leave_one_out = []
    for subject in sorted(data["subject_id"].unique()):
        try:
            _, summary = fit_age(data.loc[data["subject_id"] != subject])
            leave_one_out.append({"removed_subject": subject, "status": "PASS", **summary})
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as error:
            leave_one_out.append({"removed_subject": subject, "status": "FAIL", "error": str(error)})
    pd.DataFrame(leave_one_out).to_csv(out / "leave_one_subject_out.csv", index=False)
    means, ols = subject_mean_ols(data)
    means.to_csv(out / "subject_means.csv", index=False)
    (out / "ols_hc3.txt").write_text(ols.summary().as_text(), encoding="utf-8")
    ols.conf_int().assign(estimate=ols.params, p_value=ols.pvalues).to_csv(out / "ols_hc3.csv")
    influence = ols.get_influence()
    means.assign(
        leverage=influence.hat_matrix_diag, cooks_distance=influence.cooks_distance[0]
    ).to_csv(out / "subject_influence.csv", index=False)
    write_json(out / "status.json", {"status": "PASS", "review_warnings": estimate["warnings"]})
    print(f"Primary analysis saved in {out}; inspect residuals, warnings and LOSO")


if __name__ == "__main__":
    main()
