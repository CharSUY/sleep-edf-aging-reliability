import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from eeg_sleep.workflow import new_output, read_table, sha256, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary", type=Path, required=True)
    parser.add_argument("--reliability", type=Path, required=True)
    parser.add_argument("--sensitivity", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare-with", type=Path)
    args = parser.parse_args()
    sources = {
        "age_effect.csv": args.primary / "age_effect.csv",
        "icc_summary.csv": args.reliability / "icc_summary.csv",
        "agreement.csv": args.reliability / "agreement.csv",
        "sensitivity_matrix.csv": args.sensitivity / "sensitivity_matrix.csv",
        "age_difference_summary.csv": args.reliability / "age_difference_summary.csv",
        "age_groups_descriptive.csv": args.sensitivity / "age_groups_descriptive.csv",
    }
    figures = {
        "age_swa.png": args.primary / "age_swa.png",
        "residuals.png": args.primary / "residuals.png",
        "ba_swa.png": args.reliability / "ba_raw_log_swa.png",
        "ba_sws.png": args.reliability / "ba_raw_sws_pct_tst.png",
        "qc_by_age.png": args.audit / "qc_selection_diagnostics.png",
        "exploratory_curve.png": args.sensitivity / "exploratory_curve.png",
    }
    for path in [*sources.values(), *figures.values()]:
        if not path.is_file():
            raise FileNotFoundError(path)
    for directory in (args.primary, args.reliability, args.sensitivity, args.audit):
        evidence = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
        for path, digest in evidence["inputs"].items():
            if sha256(path) != digest:
                raise ValueError(f"Upstream input changed: {path}")
    effect = read_table(sources["age_effect.csv"]).iloc[0]
    out = new_output(args.output)
    for name, path in {**sources, **figures}.items():
        shutil.copy2(path, out / name)
    manifest = pd.DataFrame([
        {"file": name, "sha256": sha256(out / name)} for name in [*sources, *figures]
    ])
    manifest.to_csv(out / "artifact_hashes.csv", index=False)
    failed = read_table(sources["sensitivity_matrix.csv"])["status"].ne("PASS").sum()
    text = [
        "# Age, NREM SWA and two-night reliability",
        "",
        "Automated results draft; methods, literature and interpretation require author review.",
        "",
        f"Subjects: {int(effect['n_subjects'])}; nights: {int(effect['n_nights'])}.",
        f"Age coefficient per 10 years: {effect['estimate']:.6g} "
        f"(95% CI {effect['ci_lower']:.6g}, {effect['ci_upper']:.6g}).",
        f"Estimated change: {effect['percent_change']:.3g}% per 10 years.",
        f"Sensitivity variants with failure: {int(failed)}. See the complete matrix.",
        "",
        "ICC, its paired bootstrap intervals, bias and limits of agreement are in the attached CSVs.",
        "These observational results do not establish causation or clinical validity.",
        "",
        "## Required author sections",
        "",
        "- Data provenance, same-cohort reanalysis and inclusion flow.",
        "- Frozen window/QC/Welch definitions and all protocol deviations.",
        "- Model assumptions, failed fits, bootstrap failures and negative results.",
        "- R&K staging, bipolar channels, hardware filtering and age coverage limitations.",
        "- Citations, English discussion and Chinese methods explanation.",
    ]
    (out / "report_draft.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    comparison = {"status": "NOT_RUN"}
    if args.compare_with:
        rows = []
        for name in sources:
            current = read_table(out / name)
            reference = read_table(args.compare_with / name)
            # Numerical tolerance excludes timing/path provenance, but preserves row/column identity.
            pd.testing.assert_frame_equal(current, reference, check_exact=False, rtol=1e-7, atol=1e-9)
            rows.append(name)
        matched_figures = []
        for name in figures:
            if sha256(out / name) != sha256(args.compare_with / name):
                raise ValueError(f"Figure differs from the reference: {name}")
            matched_figures.append(name)
        comparison = {
            "status": "PASS", "tables": rows, "figures_sha256_matched": matched_figures,
            "table_rtol": 1e-7, "table_atol": 1e-9,
        }
    write_json(out / "rerun_comparison.json", comparison)
    print(f"Report bundle: {out}; automated checks do not replace scientific review")


if __name__ == "__main__":
    main()
