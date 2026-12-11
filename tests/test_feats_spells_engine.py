"""Engine tests for feats, spellcasting and class features (no database)."""
import random

from engine.class_features import feature_key, features_at, link_feature
from engine.feats import (
    Character,
    choose_feat,
    feat_effects,
    general_feat_levels,
    meets,
    plan_feats,
    skill_bonus,
)
from engine.spellcasting import (
    bonus_spells,
    caster_level,
    choose_domains,
    spellbook,
    spells_known,
    spells_per_day,
)

FEATS = {
    "power-attack": {"prerequisites": [{"ability": "str", "minimum": 13}], "fighter_bonus": True},
    "improved-initiative": {"prerequisites": [], "fighter_bonus": True},
    "cleave": {"prerequisites": [{"ability": "str", "minimum": 13}, {"feat": "power-attack"}],
               "fighter_bonus": True},
    "dodge": {"prerequisites": [{"ability": "dex", "minimum": 13}], "fighter_bonus": True},
    "alertness": {"prerequisites": []},
    "toughness": {"prerequisites": []},
    "empower-spell": {"prerequisites": [], "types": ["Metamagic"]},
    "scribe-scroll": {"prerequisites": [{"caster_level": 1}], "types": ["Item Creation"]},
    "leadership": {"prerequisites": [{"text": "Character level 6th"}]},
}


def character(level=1, scores=None, bab=1, caster=0, class_slug="fighter"):
    scores = scores or {"str": 14, "dex": 14, "con": 12, "int": 10, "wis": 10, "cha": 10}
    return Character(class_slug, level, scores, bab, {}, caster, set())


def test_prerequisites_check_abilities_and_earlier_feats():
    weak = character(scores={"str": 12, "dex": 10})
    assert not meets(weak, FEATS["power-attack"]["prerequisites"])
    strong = character()
    assert meets(strong, FEATS["power-attack"]["prerequisites"])
    assert not meets(strong, FEATS["cleave"]["prerequisites"])
    strong.feats = [{"slug": "power-attack", "choice": None}]
    assert meets(strong, FEATS["cleave"]["prerequisites"])


def test_text_prerequisites_are_never_met_automatically():
    assert not meets(character(level=20), FEATS["leadership"]["prerequisites"])


def test_general_feats_come_at_first_and_every_third_level():
    assert general_feat_levels(1) == [1]
    assert general_feat_levels(12) == [1, 3, 6, 9, 12]


def test_fighters_get_bonus_feats_and_humans_an_extra_one():
    grants = {"bonus": [{"levels": [1, 2, 4], "from": "fighter"}]}
    feats = plan_feats(random.Random(1), "fighter", 4, FEATS, grants,
                       lambda lvl: character(level=lvl, bab=lvl), {}, extra_first_level=1)
    sources = [feat["source"] for feat in feats]
    assert sources.count("fighter bonus") == 3
    assert sources.count("level") == 2  # 1st and 3rd
    assert sources.count("race") == 1   # the human's extra one at 1st
    assert [f["level"] for f in feats if f["source"] == "level"] == [1, 3]
    assert all(FEATS[f["slug"]].get("fighter_bonus")
               for f in feats if f["source"] == "fighter bonus")


def test_granted_feats_are_given_without_a_draw():
    feats = plan_feats(random.Random(2), "wizard", 1, FEATS, {"granted": {"1": ["scribe-scroll"]}},
                       lambda lvl: character(level=lvl, caster=lvl, class_slug="wizard"), {})
    assert feats[0] == {"slug": "scribe-scroll", "choice": None, "source": "class", "level": 1}


def test_people_without_spells_never_take_spell_feats():
    for seed in range(50):
        feat = choose_feat(random.Random(seed), character(), FEATS,
                           ["empower-spell", "scribe-scroll", "alertness"], {"empower-spell": 100}, {})
        assert feat["slug"] == "alertness"


def test_feat_effects_add_to_skills_saves_and_initiative():
    effects = feat_effects([{"slug": "alertness"}, {"slug": "iron-will"},
                            {"slug": "skill-focus", "choice": "Craft (pottery)"}])
    assert skill_bonus(effects, "Spot") == 2
    assert skill_bonus(effects, "Craft (pottery)") == 3
    assert skill_bonus(effects, "Craft (weaving)") == 0
    # A bonus on Craft as a whole counts for every Craft skill.
    racial = [{"target": "skill.craft", "bonus": 2, "type": "racial"}]
    assert skill_bonus(racial + effects, "Craft (pottery)") == 5


def test_bonus_spells_follow_the_ability_table():
    assert bonus_spells(1, 1) == 1
    assert bonus_spells(1, 2) == 0
    assert bonus_spells(5, 1) == 2
    assert bonus_spells(4, 0) == 0


def test_half_casters_have_no_caster_level_before_fourth_level():
    config = {"caster_level_ratio": 0.5}
    assert caster_level(3, config) == 0
    assert caster_level(4, config) == 2
    assert caster_level(7, {}) == 0
    assert caster_level(7, {"ability": "int"}) == 7


def test_spells_per_day_need_the_ability_score():
    row = {"spell_levels": [0, 1, 2], "spells_per_day": [4, 2, 1]}
    config = {"domain_slots": True}
    per_day = spells_per_day(row, 11, config)
    # Wisdom 11 casts 1st level spells but not 2nd: no slot and no domain slot.
    assert per_day == [{"level": 0, "count": 4, "domain": 0},
                       {"level": 1, "count": 2, "domain": 1},
                       {"level": 2, "count": 0, "domain": 0}]
    assert spells_per_day(row, 16, config)[2] == {"level": 2, "count": 2, "domain": 1}


CLASS_LIST = {
    0: {f"cantrip-{n}": ("Evocation", "") for n in range(6)},
    1: {f"first-{n}": ("Abjuration", "") for n in range(10)},
    2: {f"second-{n}": ("Illusion", "") for n in range(10)},
}


def test_spells_known_follow_the_table():
    row = {"spell_levels": [0, 1, 2], "spells_known": [5, 3, 1]}
    known = spells_known(random.Random(3), row, 14, CLASS_LIST)
    assert {level: len(spells) for level, spells in known.items()} == {0: 5, 1: 3, 2: 1}
    assert spells_known(random.Random(3), row, 11, CLASS_LIST).keys() == {0, 1}


def test_a_spellbook_holds_all_cantrips_and_grows_by_level():
    progression = [
        {"spell_levels": [0, 1, 2], "spells_per_day": [3, 1, None]},
        {"spell_levels": [0, 1, 2], "spells_per_day": [4, 2, None]},
        {"spell_levels": [0, 1, 2], "spells_per_day": [4, 2, 1]},
    ]
    book = spellbook(random.Random(4), progression, 3, 16, CLASS_LIST)
    assert len(book[0]) == 6
    assert sum(len(book.get(level, [])) for level in (1, 2)) == 3 + 3 + 2 * 2
    for spells in book.values():
        assert len(spells) == len(set(spells))


def test_domains_are_chosen_from_the_deity():
    chosen = choose_domains(random.Random(5), ["war", "good", "law"], 2)
    assert len(chosen) == 2 and set(chosen) <= {"war", "good", "law"}


FEATURES = [
    {"name": "Rage (Ex)", "slug": "rage-ex", "text": "..."},
    {"name": "Greater Rage (Ex)", "slug": "greater-rage-ex", "text": "..."},
    {"name": "Flurry of Blows (Ex)", "slug": "flurry-of-blows-ex", "text": "..."},
]


def test_feature_keys_drop_counts_and_bonuses():
    assert feature_key("Rage 2/day") == "rage"
    assert feature_key("Sneak attack +3d6") == "sneak attack"
    assert feature_key("2nd favored enemy") == "favored enemy"
    assert link_feature("greater rage", FEATURES) == "greater-rage-ex"
    assert link_feature("greater flurry", FEATURES) == "flurry-of-blows-ex"


def test_later_entries_replace_earlier_ones():
    progression = [
        {"level": 1, "special": ["Rage 1/day", "Bonus feat"]},
        {"level": 2, "special": []},
        {"level": 3, "special": ["Rage 2/day"]},
    ]
    assert features_at(progression, 2, FEATURES) == [
        {"name": "Rage 1/day", "key": "rage", "slug": "rage-ex", "level": 1}]
    assert features_at(progression, 3, FEATURES)[0]["name"] == "Rage 2/day"


# --- alignment ----------------------------------------------------------------

from engine.alignment import (  # noqa: E402
    allowed_for,
    choose_alignment,
    domain_allowed,
    opposed,
    spell_allowed,
    steps,
    within_one_step,
)
from engine.feats import feat_role  # noqa: E402
from engine.spellcasting import _weights  # noqa: E402


def test_alignment_distance_and_opposition():
    assert steps("LG", "LG") == 0 and steps("LG", "NG") == 1 and steps("LG", "CE") == 4
    assert within_one_step("LN", "N") and not within_one_step("LG", "N")
    assert opposed("LG", "CG") and opposed("NG", "NE") and not opposed("LG", "N")


def test_class_and_deity_limit_alignment():
    assert allowed_for(["LG"]) == ["LG"]
    # A cleric of a lawful neutral deity: one step, and not true neutral.
    assert allowed_for([], "LN", devout=True) == ["LG", "LN", "LE"]
    assert "N" in allowed_for([], "N", devout=True)
    for index in range(50):
        assert choose_alignment(9, index, ["LG", "LN", "LE"], "CG") in ("LG", "LN", "LE")


def test_a_paladin_of_an_evil_deity_keeps_the_class_rule():
    assert choose_alignment(1, 1, ["LG"], None, "CE", devout=True) == "LG"


def test_divine_casters_avoid_opposed_spells_and_domains():
    assert not spell_allowed(["Evil"], "LG", strict=True)
    assert spell_allowed(["Evil"], "LG", strict=False)
    assert spell_allowed(["Fire"], "LG", strict=True)
    assert domain_allowed("good", "NG") and not domain_allowed("evil", "NG")
    assert domain_allowed("war", "CE")
    spells = {"smite": ("Evocation", "", ("Evil",)), "light": ("Evocation", "", ())}
    assert set(_weights(random.Random(1), spells, None, "LG", strict=True)) == {"light"}


def test_feat_roles():
    assert feat_role("power-attack", {"fighter_bonus": True}) == "combat"
    assert feat_role("empower-spell", {"types": ["Metamagic"]}) == "casting"
    assert feat_role("alertness", {}) == "skill"
    assert feat_role("endurance", {}) == "general"
