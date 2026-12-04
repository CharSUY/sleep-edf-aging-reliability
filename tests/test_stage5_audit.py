import pandas as pd
import pytest

from eeg_sleep.workflow import sha256

from scripts_import_helper import load_script


audit = load_script("scripts/05_qc_audit.py", "stage5_qc_audit")


def test_required_review_mask_is_deterministic_and_preserves_mandatory():
    table = pd.DataFrame({
        "record_key": [f"r{i}" for i in range(12)],
        "status": ["WARNING", "SUCCESS"] + ["SUCCESS"] * 10,
        "rejection_rate": [0.0, 0.25] + [0.0] * 10,
    })
    first = audit.required_review_mask(table, 20261022)
    second = audit.required_review_mask(table, 20261022)
    mandatory, by_status, by_rejection, random_mask = first
    assert by_status.tolist()[0]
    assert by_rejection.tolist()[1]
    assert mandatory.sum() == 2
    assert random_mask.sum() == 1
    assert random_mask.tolist() == second[3].tolist()
    assert not (mandatory & random_mask).any()


@pytest.mark.parametrize(
    "mutation,message",
    [
        ("pending", "Unresolved review decisions"),
        ("missing_evidence", "Required reviews need evidence"),
        ("changed_input", "Features changed after review preparation"),
        ("invalid_exclusion", "Use a predefined technical exclusion reason"),
        ("kept_with_reason", "Kept nights must not carry an exclusion reason"),
    ],
)
def test_lock_rejects_invalid_review_before_writing(tmp_path, mutation, message):
    table = pd.DataFrame({
        "record_key": ["synthetic"], "status": ["WARNING"],
        "rejection_rate": [0.0],
    })
    source = tmp_path / "features.csv"
    table.to_csv(source, index=False)
    review = pd.DataFrame({
        "record_key": ["synthetic"], "decision": ["keep"],
        "exclusion_reason": [""], "evidence": ["Synthetic test evidence"],
        "reviewer": ["test"], "review_date": ["2026-12-04"],
        "review_required": [True], "input_sha256": [sha256(source)],
    })
    changes = {
        "pending": {"decision": "pending"},
        "missing_evidence": {"evidence": " "},
        "changed_input": {"input_sha256": "wrong"},
        "invalid_exclusion": {"decision": "exclude", "exclusion_reason": "age"},
        "kept_with_reason": {"exclusion_reason": "confirmed_artifact"},
    }
    for column, value in changes[mutation].items():
        review.loc[0, column] = value
    review_path = tmp_path / "review.csv"
    review.to_csv(review_path, index=False)
    output = tmp_path / "locked"
    with pytest.raises(ValueError, match=message):
        audit.lock(table, source, {"random_seed": 20261022}, output,
                   review_path, tmp_path / "unused_config.yaml")
    assert not output.exists()
