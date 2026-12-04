import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from eeg_sleep.models import fit_age, prepare_model_input
from eeg_sleep.aggregate import summarize_epochs
from eeg_sleep.workflow import load_config, new_output, provenance, read_table, sha256


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = load_config(args.config)
    base = prepare_model_input(read_table(args.input))
    epoch_paths = [args.features / "epochs" / f"{key}.csv" for key in base["record_key"]]
    hash_path = args.features / "epoch_file_hashes.csv"
    frozen_hashes = read_table(hash_path).set_index("record_key")
    if not frozen_hashes.index.is_unique:
        raise ValueError("Duplicate record key in Stage 4 epoch hashes")
    for path in epoch_paths:
        if path.stem not in frozen_hashes.index or sha256(path) != frozen_hashes.at[path.stem, "sha256"]:
            raise ValueError(f"Epoch file hash differs from Stage 4: {path.name}")
    out = new_output(args.output)
    provenance(out, [args.input, args.config, hash_path, *epoch_paths], cfg,
               {"population": "locked primary nights; no excluded night is reintroduced"})
    variants = {
        "band_1_4": {"power_column": "swa_1_4_uv2"},
        "N2_only": {"stages": ["N2"]},
        "Pz_Oz": {"channel": "EEG Pz-Oz"},
        "MAD_4": {"k": 4.0},
        "MAD_8": {"k": 8.0},
        "night2_only": {},
        "without_age101": {},
    }
    matrix = []
    for name, options in variants.items():
        folder = out / name
        folder.mkdir()
        counts = {}
        model_name = "OLS-HC3" if name == "night2_only" else "REML mixed model"
        try:
            if options:
                rows, eligibility = [], []
                settings = {
                    "channel": cfg["primary_channel"],
                    "k": cfg["qc_k"],
                    "min_minutes": cfg["min_nrem_minutes"],
                    "stages": cfg["primary_stages"],
                    **options,
                }
                for row in base.to_dict("records"):
                    epochs = read_table(args.features / "epochs" / f"{row['record_key']}.csv")
                    summary = summarize_epochs(epochs, **settings)
                    eligibility.append({
                        "record_key": row["record_key"], "subject_id": row["subject_id"],
                        "night": row["night"], **summary,
                        "exclusion_reason": "" if summary["eligible"] else "insufficient_nrem",
                    })
                    if summary["eligible"]:
                        rows.append({**row, **summary})
                pd.DataFrame(eligibility).to_csv(folder / "eligibility.csv", index=False)
                data = pd.DataFrame(rows, columns=base.columns)
            else:
                data = base.copy()
            if name == "night2_only":
                data = data.loc[data["night"] == 2]
            if name == "without_age101":
                data = data.loc[data["age"] != 101]
            counts = {"n_subjects": data["subject_id"].nunique(), "n_nights": len(data)}
            data = prepare_model_input(data)
            data.to_csv(folder / "input.csv", index=False)
            if name == "night2_only":
                model = smf.ols("log_swa ~ age10_c + C(sex)", data=data).fit(cov_type="HC3")
                low, high = model.conf_int().loc["age10_c"]
                result = {
                    "estimate": float(model.params["age10_c"]), "ci_lower": float(low),
                    "ci_upper": float(high), "p_value": float(model.pvalues["age10_c"]),
                    **counts,
                }
            else:
                model, result = fit_age(data)
            if not np.isfinite([result["estimate"], result["ci_lower"], result["ci_upper"]]).all():
                raise RuntimeError("Nonfinite estimate or interval")
            direction = "positive" if result["estimate"] > 0 else "negative" if result["estimate"] < 0 else "zero"
            matrix.append({"variant": name, "status": "PASS", "direction": direction,
                           "model": model_name, **result})
            (folder / "summary.txt").write_text(model.summary().as_text(), encoding="utf-8")
        except (OSError, ValueError, RuntimeError, np.linalg.LinAlgError) as error:
            matrix.append({"variant": name, "status": "FAIL", "model": model_name,
                           "error": str(error), **counts})
    results = pd.DataFrame(matrix)
    results.to_csv(out / "sensitivity_matrix.csv", index=False)
    means = base.groupby("subject_id", as_index=False).agg(
        age=("age", "first"), sex=("sex", "first"), log_swa=("log_swa", "mean")
    )
    means["age_group"] = np.select(
        [means["age"].between(25, 34), means["age"] >= 50], ["25-34", "50+"], default="other"
    )
    means.groupby("age_group")["log_swa"].agg(["count", "mean", "std"]).to_csv(
        out / "age_groups_descriptive.csv"
    )
    means["age10_c"] = (means["age"] - 60) / 10
    means["age10_squared"] = means["age10_c"] ** 2
    nonlinear = smf.ols(
        "log_swa ~ age10_c + age10_squared + C(sex)", data=means
    ).fit(cov_type="HC3")
    (out / "exploratory_quadratic.txt").write_text(nonlinear.summary().as_text(), encoding="utf-8")
    curve = pd.DataFrame({"age": np.linspace(means["age"].min(), means["age"].max(), 100)})
    curve["age10_c"] = (curve["age"] - 60) / 10
    curve["age10_squared"] = curve["age10_c"] ** 2
    curve["sex"] = means["sex"].iloc[0]
    curve["prediction"] = nonlinear.predict(curve)
    curve.to_csv(out / "exploratory_curve.csv", index=False)
    fig, ax = plt.subplots()
    ax.scatter(means["age"], means["log_swa"], alpha=0.5)
    ax.plot(curve["age"], curve["prediction"])
    ax.set(xlabel="Age", ylabel="Subject mean log-SWA", title="Exploratory quadratic; fixed sex")
    fig.savefig(out / "exploratory_curve.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved all {len(variants)} variants, including failures, in {out}")


if __name__ == "__main__":
    main()
