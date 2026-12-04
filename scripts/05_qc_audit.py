"""Prepare or lock the prespecified Stage 5 night-level QC audit."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from eeg_sleep.workflow import load_config, new_output, provenance, read_table, require_columns, sha256


ALLOWED_EXCLUSION_REASONS = {
    "manifest_failure", "read_or_alignment_failure", "insufficient_nrem",
    "confirmed_artifact",
}


def required_review_mask(table, seed):
    mandatory_status = table.status.ne("SUCCESS")
    mandatory_rejection = table.rejection_rate.gt(0.20)
    mandatory = mandatory_status | mandatory_rejection
    others = table.loc[~mandatory]
    n_random = int(np.ceil(0.10 * len(others)))
    chosen = (
        others.sample(n=n_random, random_state=seed).index
        if n_random else pd.Index([])
    )
    random_mask = table.index.isin(chosen)
    return mandatory, mandatory_status, mandatory_rejection, random_mask


def prepare(table, source, cfg, output, config_path):
    out = new_output(output)
    mandatory, mandatory_status, mandatory_rejection, random_mask = required_review_mask(
        table, cfg["random_seed"]
    )
    review_required = mandatory | random_mask
    review = table[[
        "record_key", "subject_id", "night", "status", "eligible", "reason",
        "valid_nrem_minutes", "rejection_rate", "qc_unavailable_epochs",
        "unknown_movement_epochs", "sleep_at_right_boundary",
        "left_boundary_review_required", "lights_off_seconds",
        "main_start_s", "main_end_s",
    ]].copy()
    review = review.rename(columns={"reason": "stage4_reason"})
    review["review_required"] = review_required
    review["selection_reason"] = np.select(
        [mandatory_rejection, mandatory_status, random_mask],
        ["mandatory_rejection_rate_gt_20pct", "mandatory_non_success_status",
         "fixed_random_10pct_of_other_nights"],
        default="not_required",
    )
    review["decision"] = np.where(review_required, "pending", "keep")
    review["exclusion_reason"] = ""
    review["evidence"] = ""
    review["reviewer"] = ""
    review["review_date"] = ""
    review["input_sha256"] = sha256(source)
    review.to_csv(out / "review.csv", index=False)

    table.groupby(["sex", "night"])["rejection_rate"].agg(
        ["count", "median", "max"]
    ).to_csv(out / "rejection_by_sex_night.csv")
    table.assign(
        age_band=pd.cut(table.age, [0, 34, 49, 64, 79, 120])
    ).groupby("age_band", observed=True)["rejection_rate"].agg(
        ["count", "median", "max"]
    ).to_csv(out / "rejection_by_age_band.csv")
    table.status.value_counts().rename_axis("status").to_csv(out / "status_counts.csv")
    pd.DataFrame([{
        "records": len(table),
        "mandatory_status": int(mandatory_status.sum()),
        "mandatory_rejection_rate": int(mandatory_rejection.sum()),
        "mandatory_union": int(mandatory.sum()),
        "random_other": int(random_mask.sum()),
        "review_required": int(review_required.sum()),
        "not_required": int((~review_required).sum()),
        "random_seed": cfg["random_seed"],
    }]).to_csv(out / "review_selection_summary.csv", index=False)

    fig, axes = plt.subplots(1, 3, figsize=(15, 4), constrained_layout=True)
    axes[0].scatter(table.age, table.rejection_rate, s=12, alpha=0.7)
    axes[0].set(xlabel="Age (years)", ylabel="Rejected target NREM fraction")
    for sex, group in table.groupby("sex"):
        axes[1].scatter(group.age, group.rejection_rate, s=12, alpha=0.7, label=sex)
    axes[1].set(xlabel="Age (years)", ylabel="Rejected fraction")
    axes[1].legend(title="Sex")
    table.boxplot(column="rejection_rate", by="night", ax=axes[2])
    axes[2].set(xlabel="Night", ylabel="Rejected fraction", title="")
    fig.suptitle("Technical selection audit only; no age-effect model")
    fig.savefig(out / "qc_selection_diagnostics.png", dpi=160)
    plt.close(fig)
    provenance(
        out, [source, config_path], cfg,
        {"mode": "prepare", "major_age_results_computed": False,
         "review_required": int(review_required.sum())},
    )
    print(f"Prepared {len(review)} rows; {int(review_required.sum())} require review")
    print(f"Edit {out / 'review.csv'}; pending decisions prevent sample locking")


def lock(table, source, cfg, output, review_path, config_path):
    review = read_table(review_path).fillna("")
    require_columns(review, [
        "record_key", "decision", "exclusion_reason", "evidence", "reviewer",
        "review_date", "review_required", "input_sha256",
    ], ["record_key"])
    if set(review.record_key) != set(table.record_key):
        raise ValueError("Review and feature records differ")
    if not review.input_sha256.eq(sha256(source)).all():
        raise ValueError("Features changed after review preparation")
    mandatory, _, _, random_mask = required_review_mask(table, cfg["random_seed"])
    required_by_key = pd.Series(
        (mandatory | random_mask).to_numpy(), index=table.record_key
    )
    required = review.record_key.map(required_by_key) | review.decision.eq("exclude")
    if not review.decision.isin(["keep", "exclude"]).all():
        raise ValueError("Unresolved review decisions")
    empty_required = review.loc[required, ["evidence", "reviewer", "review_date"]].apply(
        lambda column: column.astype(str).str.strip().eq("")
    )
    if empty_required.any().any():
        raise ValueError("Required reviews need evidence, reviewer, and date")
    excluded = review.decision.eq("exclude")
    if not review.loc[excluded, "exclusion_reason"].isin(ALLOWED_EXCLUSION_REASONS).all():
        raise ValueError("Use a predefined technical exclusion reason")
    if review.loc[~excluded, "exclusion_reason"].astype(str).str.strip().ne("").any():
        raise ValueError("Kept nights must not carry an exclusion reason")

    merged = table.merge(
        review[["record_key", "decision", "exclusion_reason", "evidence", "reviewer", "review_date"]],
        on="record_key", validate="one_to_one",
    )
    keep = merged.decision.eq("keep")
    if (keep & ~merged.eligible).any():
        raise ValueError("A technically ineligible night cannot be kept")
    primary = merged.loc[keep].copy()
    require_columns(primary, ["log_swa", "sws_pct_tst", "age", "sex", "night", "subject_id"])
    if primary.empty or not np.isfinite(primary[["log_swa", "sws_pct_tst", "age"]]).all().all():
        raise ValueError("Empty or nonfinite primary analysis input")
    paired_subjects = primary.groupby("subject_id").night.agg(lambda x: set(x) == {1, 2})
    paired = primary.loc[primary.subject_id.isin(paired_subjects[paired_subjects].index)].copy()

    out = new_output(output)
    primary.to_csv(out / "primary_input.csv", index=False)
    paired.to_csv(out / "paired_input.csv", index=False)
    merged.to_csv(out / "inclusion_audit.csv", index=False)
    flow = pd.DataFrame([
        {"step": "manifest", "nights": len(table), "subjects": table.subject_id.nunique()},
        {"step": "technically_eligible", "nights": int(table.eligible.sum()),
         "subjects": table.loc[table.eligible, "subject_id"].nunique()},
        {"step": "primary", "nights": len(primary), "subjects": primary.subject_id.nunique()},
        {"step": "paired", "nights": len(paired), "subjects": paired.subject_id.nunique()},
    ])
    flow.to_csv(out / "sample_flow.csv", index=False)
    fig, ax = plt.subplots(figsize=(9, 3))
    ax.axis("off")
    stages = ("Manifest", "Technically eligible", "Primary", "Paired")
    for index, (label, row) in enumerate(zip(stages, flow.itertuples(), strict=True)):
        x = .12 + index * .25
        ax.text(
            x, .5, f"{label}\n{row.subjects} subjects\n{row.nights} nights",
            ha="center", va="center", bbox={"boxstyle": "round", "facecolor": "whitesmoke"},
            transform=ax.transAxes,
        )
        if index < 3:
            ax.annotate("", xy=(x + .17, .5), xytext=(x + .09, .5),
                        xycoords=ax.transAxes, arrowprops={"arrowstyle": "->"})
    fig.savefig(out / "sample_flow.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    inclusion = merged.assign(
        included=keep, age_band=pd.cut(merged.age, [0, 34, 49, 64, 79, 120]),
    )
    for columns, filename in [
        (["sex", "night"], "inclusion_by_sex_night.csv"),
        (["age_band"], "inclusion_by_age.csv"),
    ]:
        inclusion.groupby(columns, observed=True)["included"].agg(
            ["count", "sum", "mean"],
        ).to_csv(out / filename)
    provenance(
        out, [source, review_path, config_path], cfg,
        {"mode": "lock", "major_age_results_computed": False,
         "primary_subjects": int(primary.subject_id.nunique()),
         "primary_nights": len(primary),
         "paired_subjects": int(paired.subject_id.nunique())},
    )
    print(f"Locked: {len(primary)} nights, {paired.subject_id.nunique()} paired subjects")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "lock"])
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    cfg = load_config(args.config)
    source = args.features / "night_metrics.csv"
    table = read_table(source)
    require_columns(table, [
        "record_key", "subject_id", "night", "age", "sex", "status", "eligible",
        "valid_nrem_minutes", "rejection_rate", "qc_unavailable_epochs",
        "unknown_movement_epochs", "sleep_at_right_boundary",
        "left_boundary_review_required",
    ], ["subject_id", "night"])
    if len(table) != 153 or table.record_key.duplicated().any():
        raise ValueError("Audit requires all 153 unique records")
    if not table.eligible.isin([True, False]).all():
        raise ValueError("eligible must contain True/False")
    if args.mode == "prepare":
        prepare(table, source, cfg, args.output, args.config)
        return
    if args.review is None:
        parser.error("--review is required for lock")
    lock(table, source, cfg, args.output, args.review, args.config)


if __name__ == "__main__":
    main()
