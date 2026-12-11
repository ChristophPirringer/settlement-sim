import pytest

from engine.skills import validate_profession_data, validate_skill


@pytest.mark.parametrize("name", [
    "Appraise", "Use Rope", "Craft (pottery)", "Profession (miller)",
    "Knowledge (nobility and royalty)", "Perform (string instruments)",
])
def test_valid_skills(name):
    validate_skill(name)


@pytest.mark.parametrize("name", [
    "Cooking", "appraise", "Knowledge (cooking)", "Perform (poetry)", "Craft", "Craft ()",
])
def test_invalid_skills(name):
    with pytest.raises(ValueError):
        validate_skill(name)


def test_profession_data_checks_abilities_and_duplicates():
    validate_profession_data(["str", "wis"], ["Appraise"])
    with pytest.raises(ValueError):
        validate_profession_data(["strength"], ["Appraise"])
    with pytest.raises(ValueError):
        validate_profession_data(["str", "str"], ["Appraise"])
    with pytest.raises(ValueError):
        validate_profession_data(["str"], ["Appraise", "Appraise"])
