import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from eeg_sleep.models import prepare_model_input
from eeg_sleep.reliability import (
    bland_altman, icc_absolute_single, joint_bootstrap, residualize,
)
from eeg_sleep.workflow import load_config, new_output, provenance, read_table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = load_config(args.config)
    table = prepare_model_input(read_table(args.input))
    if not np.isfinite(table["sws_pct_tst"]).all():
        raise ValueError("Missing SWS% in locked paired sample")
    if not table.groupby("subject_id")["night"].agg(lambda x: set(x) == {1, 2}).all():
        raise ValueError("Each subject must have exactly Night 1 and Night 2")
    subjects = sorted(table["subject_id"].unique())
    metrics = ["log_swa", "sws_pct_tst"]
    values = np.stack([
        table.pivot(index="subject_id", columns="night", values=metric).reindex(
            index=subjects, columns=[1, 2]
        ).to_numpy()
        for metric in metrics
    ], axis=2)
    people = table.groupby("subject_id")[["age", "sex"]].first().loc[subjects]
    covariates = np.column_stack([
        np.ones(len(people)), (people["age"].to_numpy() - 60) / 10,
        people["sex"].eq("M").to_numpy(dtype=float),
    ])
    adjusted = residualize(values, covariates)
    out = new_output(args.output)
    provenance(out, [args.input, args.config], cfg)
    table.to_csv(out / "paired_input.csv", index=False)
    wide = people.reset_index().copy()
    for i, metric in enumerate(metrics):
        for j in range(2):
            wide[f"{metric}_night{j + 1}"] = values[:, j, i]
    wide.to_csv(out / "paired_by_subject.csv", index=False)
    draws = joint_bootstrap(values, covariates, cfg["bootstrap"], cfg["random_seed"])
    draws.to_csv(out / "bootstrap_draws.csv", index=False)
    summaries, agreement, age_differences = [], [], []
    for mode, array in (("raw", values), ("adjusted", adjusted)):
        subset = draws.loc[draws["mode"] == mode]
        good = subset.loc[subset["status"] == "PASS"]
        points = [icc_absolute_single(array[:, :, i]) for i in (0, 1)]
        for label, point in zip(["icc_swa", "icc_sws", "delta"], [*points, points[0] - points[1]]):
            lower, upper = np.percentile(good[label], [2.5, 97.5]) if len(good) else (np.nan, np.nan)
            summaries.append({
                "mode": mode, "metric": label, "estimate": point,
                "ci_lower": lower, "ci_upper": upper, "n_subjects": len(subjects),
                "bootstrap_failed": int((subset["status"] == "FAIL").sum()),
                "bootstrap_total": len(subset),
                "bootstrap_failure_rate": float(subset["status"].eq("FAIL").mean()),
            })
        for i, metric in enumerate(metrics):
            pair = array[:, :, i]
            stats = bland_altman(pair)
            agreement.append({"mode": mode, "metric": metric, **stats})
            plot_data = people.reset_index().copy()
            plot_data["mean"] = pair.mean(axis=1)
            plot_data["difference"] = pair[:, 1] - pair[:, 0]
            plot_data["absolute_difference"] = np.abs(plot_data["difference"])
            plot_data["age10_c"] = (plot_data["age"] - 60) / 10
            plot_data.to_csv(out / f"ba_{mode}_{metric}.csv", index=False)
            fig, ax = plt.subplots()
            ax.scatter(plot_data["mean"], plot_data["difference"])
            for key, style in (("bias", "-"), ("loa_lower", "--"), ("loa_upper", "--")):
                ax.axhline(stats[key], linestyle=style, label=key)
            unit = "log10(SWA)" if metric == "log_swa" else "SWS% (percentage points)"
            measure = "pair mean" if mode == "raw" else "adjusted pair mean"
            ax.set(xlabel=f"{unit}: {measure}", ylabel=f"Night 2 - Night 1 ({unit})")
            ax.legend()
            fig.savefig(out / f"ba_{mode}_{metric}.png", dpi=160, bbox_inches="tight")
            plt.close(fig)
            heterogeneity = smf.ols(
                "absolute_difference ~ age10_c + C(sex)", data=plot_data
            ).fit(cov_type="HC3")
            lo, hi = heterogeneity.conf_int().loc["age10_c"]
            age_differences.append({
                "mode": mode, "metric": metric, "estimate": heterogeneity.params["age10_c"],
                "ci_lower": lo, "ci_upper": hi, "p_value": heterogeneity.pvalues["age10_c"],
                "n_subjects": int(heterogeneity.nobs),
            })
            (out / f"age_difference_{mode}_{metric}.txt").write_text(
                heterogeneity.summary().as_text(), encoding="utf-8"
            )
    pd.DataFrame(summaries).to_csv(out / "icc_summary.csv", index=False)
    pd.DataFrame(agreement).to_csv(out / "agreement.csv", index=False)
    pd.DataFrame(age_differences).to_csv(out / "age_difference_summary.csv", index=False)
    print(f"Reliability saved in {out}; inspect failed draws and LoA distribution")


if __name__ == "__main__":
    main()
