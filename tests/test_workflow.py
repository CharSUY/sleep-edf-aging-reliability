from copy import deepcopy

import pytest

from eeg_sleep.workflow import load_config, validate_config


@pytest.fixture
def frozen_config():
    value = load_config("configs/analysis.draft.yaml", frozen=False)
    value.update(
        protocol_version="1.0",
        frozen=True,
        pilot_reviewed=True,
        reviewer="synthetic-test",
    )
    return value


def test_approved_draft_contract(frozen_config):
    assert validate_config(frozen_config) is frozen_config


def test_unfrozen_config_is_rejected(frozen_config):
    frozen_config["frozen"] = False
    with pytest.raises(ValueError, match="freeze"):
        validate_config(frozen_config)


@pytest.mark.parametrize(
    "key,value",
    [("qc_k", 0), ("min_nrem_minutes", None), ("bootstrap", 1)],
)
def test_invalid_frozen_value_is_rejected(frozen_config, key, value):
    frozen_config[key] = value
    with pytest.raises(ValueError):
        validate_config(frozen_config)


def test_welch_overlap_guard(frozen_config):
    frozen_config["welch"]["noverlap"] = frozen_config["welch"]["nperseg"]
    with pytest.raises(ValueError, match="lengths"):
        validate_config(frozen_config)


def test_reference_unavailable_rule_cannot_silently_change(frozen_config):
    changed = deepcopy(frozen_config)
    changed["qc_reference_unavailable_action"] = "exclude"
    with pytest.raises(ValueError, match="missing-reference"):
        validate_config(changed)


def test_random_seed_is_the_approved_stage2_seed(frozen_config):
    frozen_config["random_seed"] = 20260920
    with pytest.raises(ValueError, match="seeds"):
        validate_config(frozen_config)
