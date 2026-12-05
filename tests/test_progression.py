import pytest

from engine import progression as p
from rules.models import BabProgression, SaveProgression


@pytest.mark.parametrize("level, progression, expected", [
    (1, p.BAB_FULL, 1), (20, p.BAB_FULL, 20),      # Fighter
    (1, p.BAB_MEDIUM, 0), (4, p.BAB_MEDIUM, 3), (20, p.BAB_MEDIUM, 15),  # Cleric
    (1, p.BAB_POOR, 0), (2, p.BAB_POOR, 1), (20, p.BAB_POOR, 10),        # Wizard
])
def test_base_attack_bonus(level, progression, expected):
    assert p.base_attack_bonus(level, progression) == expected


@pytest.mark.parametrize("level, progression, expected", [
    (1, p.SAVE_GOOD, 2), (2, p.SAVE_GOOD, 3), (20, p.SAVE_GOOD, 12),
    (1, p.SAVE_POOR, 0), (3, p.SAVE_POOR, 1), (20, p.SAVE_POOR, 6),
])
def test_base_save(level, progression, expected):
    assert p.base_save(level, progression) == expected


def test_invalid_input_fails_loudly():
    with pytest.raises(ValueError):
        p.base_attack_bonus(0, p.BAB_FULL)
    with pytest.raises(ValueError):
        p.base_save(5, "excellent")


def test_model_choices_match_engine_values():
    """The model's dropdown values and the engine's strings must never drift apart."""
    assert set(BabProgression.values) == {p.BAB_FULL, p.BAB_MEDIUM, p.BAB_POOR}
    assert set(SaveProgression.values) == {p.SAVE_GOOD, p.SAVE_POOR}