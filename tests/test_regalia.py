"""The town's colours on its office holders (engine/regalia.py)."""
import pytest

from engine import regalia
from engine.heraldry import design
from engine.looks import describe, looks
from engine.portrait import portrait

ARMS = design("regalia-town", {"size": 5, "wealth": 60, "tags": [], "resources": [], "races": ["human"], "deity": ""}, 0)


def test_the_most_important_office_decides_and_unofficial_roles_wear_nothing():
    assert regalia.kind_of(["town-clerk", "mayor"]) == "chain"
    assert regalia.kind_of(["sovereign", "high-justice"]) == "mantle"
    assert regalia.kind_of(["guildmaster", "high-priest", "merchant"]) is None
    assert regalia.choose(1, 2, ["innkeeper"], 5, 50) is None
    assert set(regalia.KIND_OF.values()) == set(regalia.KINDS)


def test_the_harbours_officials_wear_a_sign_of_their_own():
    signs = {role: regalia.choose(5, 9, [role], 4, 50)["sign"]
             for role in ("harbourmaster", "harbour-pilot", "water-bailiff", "quay-keeper")}
    assert signs == regalia.SIGNS and len(set(signs.values())) == 4
    assert "sign" not in regalia.choose(5, 9, ["customs-officer"], 4, 50)
    # A higher office's dress comes first, without the sign.
    assert "sign" not in regalia.choose(5, 9, ["quay-keeper", "mayor"], 4, 50)
    person = {"race": "human", "sex": "male", "age": 40, "ages": (15, 35, 53, 70), "str": 11, "class": None, "level": 2,
              "category": "labour", "profession": None, "wealth": 100, "items": set(), "office": False}
    drawn = set()
    for sign, word in (("anchor", "anchor"), ("whistle", "whistle"), ("oar", "oar"), ("rope", "rope"), (None, "badge")):
        for grade in range(4):
            office = {"kind": "badge", "grade": grade, "variant": 0, "crier": False, **({"sign": sign} if sign else {})}
            found = looks(3, 1, {**person, "livery": {"arms": ARMS, "office": office}}, {})
            svg = portrait(found)
            assert "NaN" not in svg and word in regalia.words(office, ARMS)
            assert regalia.words(office, ARMS) in describe(found, "Ada", True)
            drawn.add(svg)
    assert len(drawn) == 20


def test_grade_grows_with_size_wealth_and_a_capital():
    assert regalia.grade(0, 50) == 0 and regalia.grade(7, 50) == 3
    assert regalia.grade(3, 20) < regalia.grade(3, 50) < regalia.grade(3, 95)
    assert regalia.grade(3, 50, capital=True) == regalia.grade(3, 50) + 1
    assert all(0 <= regalia.grade(size, wealth) <= 3 for size in range(8) for wealth in (0, 50, 100))


def test_the_same_office_holder_wears_the_same_every_time():
    one = regalia.choose(5, 9, ["town-crier"], 4, 50)
    assert one == regalia.choose(5, 9, ["town-crier"], 4, 50) and one["crier"]
    assert not regalia.choose(5, 9, ["town-crier", "herald"], 4, 50)["crier"]


@pytest.mark.parametrize("kind", regalia.KINDS)
def test_every_kind_draws_and_is_described_at_every_grade(kind):
    for grade in range(4):
        office = {"kind": kind, "grade": grade, "variant": grade % 3, "crier": kind == "tabard" and grade == 0}
        person = {"race": "human", "sex": "female" if grade % 2 else "male", "age": 40, "ages": (15, 35, 53, 70), "str": 11, "class": None,
                  "level": 2, "category": "government", "profession": None, "wealth": 400, "items": set(), "office": False,
                  "livery": {"arms": ARMS, "office": office}}
        found = looks(3, grade, person, {})
        svg = portrait(found)
        assert svg.count("<svg") == 1 and "NaN" not in svg
        text = regalia.words(office, ARMS)
        assert text and text in describe(found, "Ada", grade % 2 == 0)
    # a mantle of state, a gown or a judge's cape is worn instead of a cloak
    assert all(not looks(3, i, {**person, "livery": {"arms": ARMS, "office": {**office, "kind": "mantle"}}}, {})["clothes"].get("cloak")
               for i in range(20))
