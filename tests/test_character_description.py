"""Character descriptions (engine/personality_traits.py,
engine/character_wording.py, engine/character_description.py,
world/character_description.py)."""
import re
from itertools import combinations, product

import pytest
from django.urls import reverse

from engine import character_wording as wording
from engine.character_description import (
    CANNOT_HIDE, _noun, _Writer, antonyms, background_factor, choose_traits, describe, opposed,
)
from engine.personality_traits import (
    ALIGNMENT_POOLS, ANTONYMS, BACKGROUND, EVIL_REDEEMING, NEVER, OPPOSED_FAMILIES, POOLS, SLANTS, TRAITS,
)
from world.models import Person

CODES = ["".join(letters) for letters in product("IE", "SN", "TF", "JP")]
MILLER = {"full": "Marta Hobb", "given": "Marta", "male": False, "race": "dwarf", "race_name": "Dwarf",
          "class": "commoner", "npc_class": True, "profession": "Miller", "category": "craft", "wealth": 90,
          "alignment": "N", "age_group": "adult", "marital": "single"}


def own_traits(found):
    return [t for kind in ("core", "secondary") for traits in found[kind].values() for t in traits]


def test_the_catalogue_is_consistent():
    families = {t.family for t in TRAITS.values()}
    used = {slug for pools in POOLS.values() for pool in pools.values() for slug in pool}
    aligned = {slug for pool in ALIGNMENT_POOLS.values() for slug in pool}
    assert used | aligned == set(TRAITS) and not used & aligned
    assert set().union(*NEVER.values(), *SLANTS.values()) <= used and EVIL_REDEEMING <= set(SLANTS["evil"])
    for side, slants in SLANTS.items():
        assert not NEVER[side] & set(slants)
    for pools in POOLS.values():
        own = pools["core"] + pools["secondary"]
        assert len(set(own)) == len(own) and not set(own) & set(pools["contradictory"])
    assert {slug for pair in ANTONYMS for slug in pair} <= set(TRAITS)
    assert {family for pair in OPPOSED_FAMILIES for family in pair} <= families
    for shifts in BACKGROUND.values():
        assert set(shifts) <= families | set(TRAITS)


def _all_wording(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for inner in value.values():
            yield from _all_wording(inner)
    elif isinstance(value, tuple):
        for inner in value:
            yield from _all_wording(inner)


def test_every_sentence_can_be_filled_in():
    phrases = [p for t in [*TRAITS.values(), *SLANTS["evil"].values(), *SLANTS["good"].values()] for p in t.phrases]
    assert len(phrases) == len(set(phrases)) and all(len(t.phrases) >= 3 for t in TRAITS.values())
    phrases += [p for secrets in wording.SECRETS.values() for p in secrets]
    sentences = ["{He} " + p + "." for p in phrases]
    sentences += wording.EVIL_CONFIDANT + wording.GOOD_CONFIDANT[1:]
    sentences += [s for name in ("WORK", "CLASS", "OFFICE", "FRIEND", "FOE", "HOME", "FAITH", "WEALTH", "AGE",
                                 "EVIL_WORK", "EVIL_CLASS", "EVIL_OFFICE", "EVIL_HOME",
                                 "EVIL_AGE", "GOOD_WORK", "GOOD_OFFICE") for s in _all_wording(getattr(wording, name))]
    assert len(sentences) == len(set(sentences))
    for male in (True, False):
        writer = _Writer(1, 1, dict(MILLER, male=male, friend="Tom", foe="Jack", partner="Ann", deity="Pelor",
                                    office="Mayor"))
        for sentence in sentences:
            for opening in (True, False):
                text = writer.say(sentence, opening)
                assert not re.search(r"[\[\]{}|]|  ", text), sentence
                assert text.endswith(".") and text[0].isupper(), sentence


def test_a_contradiction_is_set_against_the_type():
    """"Although she likes order, she ...": both halves are said."""
    usual = ("is usually quiet", "is a practical person", "is mostly guided by reason", "likes order")
    for index in range(80):
        found = describe(4, index, "ISTJ", MILLER)
        text = " ".join(found["paragraphs"])
        for trait in found["contradictions"]:
            assert any(_Writer(4, index, MILLER).fill(p) in text for p in trait.phrases)
        assert sum(text.count(u) for u in usual) == len(found["contradictions"])


@pytest.mark.parametrize("alignment", ["LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"])
def test_the_alignment_shows(alignment):
    sides = ["evil"] * 2 * (alignment[-1] == "E") + ["good"] * 2 * (alignment[-1] == "G")
    sides += ["law"] * (alignment[0] == "L") + ["chaos"] * (alignment[0] == "C")
    banned = set().union(*(NEVER[side] for side, letter in (("evil", "E"), ("good", "G"), ("lawful", "L"),
                                                           ("chaotic", "C")) if letter in alignment))
    for index in range(100):
        person = dict(MILLER, alignment=alignment)
        found = describe(5, index, CODES[index % 16], person)
        assert [t.family for t in found["alignment"]] == sides
        has = [t for row in found["profile"] for t in row["core"] + row["secondary"]] + found["contradictions"]
        assert not banned & {t.slug for t in has}
        if sides:  # said in the second sentence at the latest
            writer = _Writer(5, index, person)
            start = ". ".join(found["paragraphs"][0].split(". ")[:2])
            if found["hidden"]:
                first, second = found["alignment"][:2]
                for trait in (first, second):
                    assert any(writer.fill(p) in found["paragraphs"][0] for p in wording.SECRETS[trait.slug])
                    assert f" {trait.adjective}" not in found["paragraphs"][0].split(". ")[0]
            else:
                assert any(writer.fill(p) in start + "." for p in found["alignment"][0].phrases)


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("alignment", ["N", "LG", "CE"])
def test_traits_follow_the_type_and_fit_together(code, alignment):
    for index in range(60):
        found = choose_traits(7, index, code, dict(MILLER, alignment=alignment))
        for letter in code:
            assert len(found["core"][letter]) == 2 and 1 <= len(found["secondary"][letter]) <= 2
            assert {t.slug for t in found["core"][letter]} <= set(POOLS[letter]["core"])
        own = own_traits(found)
        everything = found["alignment"] + own + [t for _letter, t in found["contradictions"]]
        assert len(everything) == len(set(everything))
        assert not any(opposed(a, b) for a, b in combinations(found["alignment"] + own, 2))
        assert not any(antonyms(a, b) for a, b in combinations(everything, 2))
        assert len(found["contradictions"]) <= 2


def test_the_same_person_always_reads_the_same_and_others_differ():
    assert describe(3, 5, "ISTJ", MILLER) == describe(3, 5, "ISTJ", MILLER)
    texts = {" ".join(describe(3, i, "ISTJ", MILLER)["paragraphs"]) for i in range(200)}
    assert len(texts) == 200


def test_a_changed_fact_leaves_most_traits():
    kept = total = 0
    for index in range(150):
        before = set(own_traits(choose_traits(3, index, "ENFP", MILLER)))
        after = set(own_traits(choose_traits(3, index, "ENFP", dict(MILLER, wealth=900))))
        kept, total = kept + len(before & after), total + len(before)
    assert kept / total > 0.8


def test_the_background_shifts_the_chances():
    def share(slug, code, **facts):
        return sum(TRAITS[slug] in own_traits(choose_traits(9, i, code, dict(MILLER, **facts))) for i in range(400))
    assert share("altruistic", "ENFP", alignment="NG") > share("altruistic", "ENFP") > 0
    assert share("altruistic", "ENFP", alignment="NE") == 0
    assert share("craft-conscious", "ISTJ") > share("craft-conscious", "ISTJ", category="labour", race="human")
    assert background_factor(TRAITS["sociable"], []) == 1


def test_the_text_uses_the_facts():
    sayings = " ".join(" ".join(describe(2, i, "ESTJ", dict(MILLER, foe="Jack Rowe", partner="Ann", marital="married",
                                                          alignment="NE"))["paragraphs"]) for i in range(60))
    assert "Jack Rowe" in sayings and "Ann" in sayings and "dwarven miller" in sayings
    plain = " ".join(" ".join(describe(2, i, "ESTJ", MILLER)["paragraphs"]) for i in range(60))
    assert " he " not in plain and " him " not in plain  # she/her throughout


def test_some_hide_what_they_are():
    def hidden(alignment, count=400):
        return [describe(8, i, CODES[i % 16], dict(MILLER, alignment=alignment, friend="Tom Rowe")) for i in range(count)]
    evil, good = hidden("NE"), hidden("NG")
    assert 0.25 < sum(d["hidden"] for d in evil) / 400 < 0.6
    assert 0.15 < sum(d["hidden"] for d in good) / 400 < 0.5
    assert not any(d["hidden"] for d in hidden("LN", 50))
    for d in evil:
        assert not (d["hidden"] and {t.slug for t in d["alignment"]} & CANNOT_HIDE)
    assert any("Tom Rowe knows" in " ".join(d["paragraphs"]) for d in evil)
    # Everyone who can hide it has secrets to tell.
    for side in ("evil", "good"):
        assert set(ALIGNMENT_POOLS[side]) - CANNOT_HIDE == set(ALIGNMENT_POOLS[side]) & set(wording.SECRETS)


def test_work_reads_by_alignment():
    def text(alignment):
        return " ".join(" ".join(describe(2, i, "ESTJ", dict(MILLER, alignment=alignment))["paragraphs"])
                        for i in range(60))
    assert "charges the poor less" in text("NG") and "bad work at the price of good" not in text("NG")
    assert "bad work at the price of good" in text("CE") and "charges the poor less" not in text("CE")


def test_little_is_known():
    """Someone with nothing but a type still gets a description."""
    assert describe(1, 1, "INFP", {"full": "Bo", "given": "Bo"})["paragraphs"]
    assert describe(1, 1, "", MILLER) is None
    assert _noun({"race": "elf", "race_name": "Elf", "class": "wizard", "class_name": "Wizard"}) == "elven wizard"
    assert _noun({"race": "human", "race_name": "Human", "male": True}) == "man"


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Portraitby", 500, seed=11)


@pytest.mark.django_db
def test_the_person_page_shows_the_character(client, module_owner, town):
    client.force_login(module_owner)
    person = Person.objects.filter(settlement=town).exclude(personality=None).first()
    url = reverse("world:person_detail", args=[town.pk, person.number])
    response = client.get(url)
    character = response.context["character"]
    html = response.content.decode()
    assert len(character["profile"]) == 4 and "All traits" in html and character["profile"][0]["core"][0].name in html
    assert character["paragraphs"] == client.get(url).context["character"]["paragraphs"]
    # It follows a change of type; without a type there is none.
    Person.objects.filter(pk=person.pk).update(personality=None)
    assert client.get(url).context["character"] is None
    # Light records (children, the dead) have none.
    other = Person.records.filter(settlement=town).exclude(presence="resident").first()
    assert client.get(reverse("world:person_detail", args=[town.pk, other.number])).context["character"] is None


@pytest.mark.django_db
def test_the_person_page_links_to_its_parts_and_to_spells_only_for_casters(client, module_owner, town):
    client.force_login(module_owner)
    residents = Person.objects.filter(settlement=town, presence="resident")
    caster = next(p for p in residents if p.spellcasting)
    plain = next(p for p in residents if not p.spellcasting)
    page = client.get(reverse("world:person_detail", args=[town.pk, caster.number])).content.decode()
    for part in ("combat", "skills", "spells", "social"):
        assert f'href="#{part}"' in page and f'id="{part}"' in page
    page = client.get(reverse("world:person_detail", args=[town.pk, plain.number])).content.decode()
    assert 'href="#combat"' in page and 'href="#spells"' not in page
