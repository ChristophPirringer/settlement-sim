"""Looks and portraits (engine/looks.py, engine/portrait.py, world/looks.py)."""
import xml.etree.ElementTree as ET

import pytest
from django.urls import reverse

from engine import armour, holy_symbols, looks as engine, weapons
from engine.jewellery import PENDANTS, words
from engine.portrait import BASIC, TYPES, Face, portrait, smooth
from world.looks import appearance, looks_of, portrait_svg
from world.models import Person, Presence
from world.portrait_image import lines_of, picture_of

pytestmark = pytest.mark.django_db

PLAIN = {"race": "human", "sex": "male", "age": 25, "ages": (15, 35, 53, 70), "str": 11, "class": "commoner", "level": 1, "category": "craft",
         "profession": "cooper", "wealth": 150, "items": frozenset(), "office": False}


def someone(index=1, parents=None, seed=7, **changes):
    return engine.looks(seed, index, {**PLAIN, **changes}, parents or {})


def test_same_person_same_looks():
    assert someone(4) == someone(4)
    assert portrait(someone(4)) == portrait(someone(4))
    assert someone(4) != someone(5)
    assert someone(4) != someone(4, seed=8)


def test_a_race_without_a_row_has_no_looks():
    assert someone(race="lizardfolk") is None


def test_height_and_weight_stay_within_the_srd_table():
    for sex, low, high, light, heavy in (("male", 60, 78, 124, 280), ("female", 55, 73, 89, 245)):
        found = [someone(i, sex=sex) for i in range(400)]
        assert all(low <= one["inches"] <= high and light <= one["pounds"] <= heavy for one in found)
        mean = sum(one["inches"] for one in found) / len(found)
        assert abs(mean - (low + high) / 2) < 1


def test_height_table_covers_every_throw():
    assert [engine._two_dice(share) for share in (0, 0.5, 0.999999)] == [2, 11, 20]
    assert [engine._two_dice(share, 6) for share in (0, 0.5, 0.999999)] == [2, 7, 12]
    assert engine.feet(67) == "5'7\""


def tones(seed):
    """Tones of a mother (1), father (2) and their children (3 to 8)."""
    parents = {i: (1, 2) for i in range(3, 9)}
    known = {}
    return [engine.shown(seed, i, engine.genes_of(seed, i, parents, known)) for i in range(1, 9)]


def test_children_take_after_their_parents_without_being_copies():
    between = strangers = 0
    for seed in range(60):
        mother, father, *children = tones(seed)
        for child in children:
            middle = (mother["tone"] + father["tone"]) / 2
            between += abs(child["tone"] - middle)
            strangers += abs(tones(seed + 1000)[0]["tone"] - middle)
            assert min(mother["tone"], father["tone"]) - 0.2 < child["tone"] < max(mother["tone"], father["tone"]) + 0.2
        assert len({round(child["nose_width"], 4) for child in children}) == len(children)
    assert between < strangers / 2


def test_a_child_has_one_value_from_each_parent():
    genes = {i: engine.genes_of(3, i, {3: (1, 2)}) for i in (1, 2, 3)}
    for trait in engine.TRAITS:
        if trait in ("tone", "red"):
            continue
        for side, parent in enumerate((1, 2)):
            assert min(abs(genes[3][trait][side] - value) for value in genes[parent][trait]) < 0.25


def test_red_hair_takes_both_parents():
    red = [one for one in (someone(i) for i in range(3000)) if "red" in one["hair_word"] or one["hair_word"] == "auburn"]
    assert 0 < len(red) < 150


def test_wide_range_of_skin_tones():
    assert {someone(i)["skin_word"] for i in range(600)} == set(engine.SKIN_WORDS)


def test_age_greys_and_balds():
    young = [someone(i, age=20) for i in range(150)]
    old = [someone(i, age=72) for i in range(150)]
    assert all(one["grey"] == 0 for one in young)
    assert all(one["grey"] > 0.6 for one in old)
    assert sum(one["hairstyle"] in ("bald", "crown") for one in old) > 3 * sum(one["hairstyle"] in ("bald", "crown") for one in young)
    assert all(one["bald"] == 0 and not one["beard"] for one in (someone(i, sex="female", age=72) for i in range(50)))
    assert [one["inches"] for one in young] == [one["inches"] for one in old]
    assert all(engine.age_share(a, PLAIN["ages"]) <= engine.age_share(a + 1, PLAIN["ages"]) for a in range(15, 100))


def test_clothes_follow_armour_profession_and_wealth():
    plate = [someone(i, items={"full-plate"}, **{"class": "fighter"})["clothes"]["style"] for i in range(60)]
    assert plate.count("plate") == 60
    assert all(someone(i, category="religious")["clothes"]["style"] == "robe" for i in range(20))
    assert all(someone(i, wealth=9000)["clothes"]["style"] == "doublet" for i in range(20))
    assert all(someone(i, wealth=9000, sex="female")["clothes"]["style"] in ("gown", "low_gown") for i in range(20))


def test_marks_follow_the_life_led():
    def share(words, **changes):
        return sum(any(word in mark for mark in someone(i, **changes)["marks"] for word in words) for i in range(300)) / 300
    assert share(["scar"], level=8, **{"class": "fighter"}) > 0.5 > 0.1 > share(["scar"])
    assert share(["dirt"], category="farming", wealth=40) > 0.4
    assert share(["dirt"], wealth=5000) == 0
    assert share(["soot"], profession="blacksmith") > 0.5


@pytest.mark.parametrize("field, values", [
    ("hairstyle", ["bald", "crown", "crop", "tousled", "swept", "tail", "shoulder", "bob", "long", "waves", "half_up", "braid", "bun", "curly", "curls",
                   "parted", "topknot", "bowl", "fringe", "two_braids", "temple_braids", "loose_back", "crown_braid", "wild", "shaved", "locks"]),
    ("beard", ["", "stubble", "short", "full", "long", "goatee", "moustache", "pointed", "braided", "braids", "forked", "sideburns"]),
    ("headgear", ["", "coif", "scarf", "hat", "straw", "cap", "hood", "headband", "helmet", "goggles", "pointed_cap"]),
    ("style", ["tunic", "shirt", "doublet", "gown", "robe", "apron", "cowl", "wrap", "high_collar", *BASIC, *armour.STYLES]),
    ("slung", [[{"kind": kind, "side": side}] for kind in weapons.BOWS + weapons.SPEARS + tuple(weapons.INSTRUMENTS.values()) for side in (-1, 1)]),
    ("tusks", [0.3, 1]),
    ("frame", [(14, 10, -10), (-24, -5, -5)]),
    ("bust", [0, 0.4, 1]),
    ("point", [0, 0.5, 1]),
    ("circlet", [{"kind": kind, "metal": "gold", "stone": "ruby"} for kind in ("circlet", "twisted", "diadem", "leaves")]),
    ("marks", [["freckles"], ["dirt"], ["soot"], ["scar_cheek"], ["scar_brow"], ["scar_lip"]]),
])
def test_every_part_draws_on_thin_and_wide_faces(field, values):
    for value in values:
        for fullness, age in ((-1, 0), (1, 1)):
            found = {**someone(9), "fullness": fullness, "age": age, "headgear_colour": "#6b5a3c"}
            if field == "style":
                found["clothes"] = {**found["clothes"], "style": value, "cloak": "#27406b"}
            else:
                found[field] = value
            if field == "circlet":
                found["headgear"] = "circlet"
            picture = portrait(found)
            ET.fromstring(picture)
            assert "nan" not in picture


def test_types_of_the_parts_are_inherited_unchanged():
    parents = {i: (1, 2) for i in range(3, 30)}
    for seed in range(20):
        types, genes = {}, {}
        for i in range(1, 30):
            engine.types_of(seed, i, parents, genes, types)
        for child in range(3, 30):
            for part in TYPES:
                assert types[child][part][0] in types[1][part] and types[child][part][1] in types[2][part]


def test_every_type_is_found_drawn_and_blended():
    found = [someone(i)["types"] for i in range(300)]
    foreign = {"head": {"angular", "broad", "small", "heavy-jawed"}, "nose": {"bulbous", "upturned"}, "eyes": {"slanted", "deep-set", "big"},
               "mouth": {"heavy"}, "pointed": {"broad", "short"}}  # not among humans
    for part, types in TYPES.items():
        assert {one[part][0] for one in found} == set(types) - foreign.get(part, set())
        for kind in types:
            for share in (1, 0.75):
                changed = {**someone(9), "types": {**someone(9)["types"], part: (kind, next(iter(types)), share)}, "point": 1 if part == "pointed" else 0}
                ET.fromstring(portrait(changed))


def curve(points):
    """Points along the curve the drawing makes of them."""
    numbers = [float(n) for n in smooth(points).replace("M", " ").replace("C", " ").split()]
    at = list(zip(numbers[::2], numbers[1::2]))
    out = []
    for k in range(0, len(at) - 1, 3):
        a, b, c, d = at[k:k + 4]
        for t in (j / 12 for j in range(13)):
            out.append(tuple((1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t * t * r + t ** 3 * s for p, q, r, s in zip(a, b, c, d)))
    return out


def height_at(line, x):
    for (x1, y1), (x2, y2) in zip(line, line[1:]):
        if x1 <= x <= x2 and x2 > x1:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)


def test_clothes_cover_the_shoulders():
    """Reported by the user: skin showed between the neck and the collar."""
    for sex in ("male", "female"):
        for fullness in (-1, -0.5, 0, 0.5, 1):
            for muscle in (-1, 0, 1):
                for length in (-1, 1):
                    one = someone(9, sex=sex)
                    face = Face({**one, "fullness": fullness, "muscle": muscle, "shape": {**one["shape"], "face_length": length}})
                    neck, cloth = curve(face.neck_side), curve(face.over_shoulder())
                    x = face.collar_x + 0.5
                    while x < face.shoulder * 0.97:
                        assert height_at(cloth, x) < height_at(neck, x), (sex, fullness, muscle, x)
                        x += 2
                    for frame in ((12, 10, -10), (-24, -5, -5), (14, 9, -8)):
                        other = Face({**one, "fullness": fullness, "muscle": muscle, "frame": frame})
                        neck, cloth = curve(other.neck_side), curve(other.over_shoulder())
                        assert all(height_at(cloth, x) < height_at(neck, x) for x in range(int(other.collar_x) + 1, int(other.shoulder * 0.97), 3)), (frame, fullness, muscle)


NECKLACES = ("holy", "chain", "layers", "cord", "beads", "pearls", "choker", "torc", "office")
EARRINGS = ("ring", "stud", "drop", "pearl", "hoop", "cuff")
BROOCHES = ("disc", "ring", "leaf", "bar")


def jewel(slot, kind, **changes):
    return {"slot": slot, "kind": kind, "metal": "gold", "stone": "ruby", "pendant": "gem", "strands": 1, "colours": "glass", **changes}


def test_every_piece_of_jewellery_is_drawn_and_named():
    pieces = [jewel("necklace", kind, strands=strands, metal=metal) for kind in NECKLACES for strands in (1, 2) for metal in ("gold", "wood")]
    pieces += [jewel("necklace", kind, pendant=pendant) for pendant in (*PENDANTS, "tooth", "shell", "disc") for kind in ("chain", "cord")]
    pieces += [jewel("earrings", kind) for kind in EARRINGS] + [jewel("brooch", kind) for kind in BROOCHES]
    for style in ("gown", "doublet"):
        for point in (0, 1):
            one = {**someone(9), "point": point, "headgear": "", "accessories": []}
            one["clothes"] = {**one["clothes"], "style": style, "cloak": ""}
            bare = portrait(one)
            for piece in pieces:
                picture = portrait({**one, "accessories": [piece]})
                ET.fromstring(picture)
                assert picture != bare and "nan" not in picture, piece
                assert words(piece) and "None" not in words(piece)
    picture_of(portrait({**one, "accessories": pieces}, background=False), height=200)


def test_jewellery_follows_wealth():
    poor, rich = ([item for i in range(400) for item in someone(i, sex="female", wealth=wealth)["accessories"]] for wealth in (30, 9000))
    assert len(rich) > 1.5 * len(poor)
    assert not any(item["metal"] == "gold" for item in poor)
    assert len({words(item) for item in rich}) > 60


ELF = {"race": "elf", "ages": (110, 175, 263, 350), "age": 150}
HALF = {"race": "half-elf", "ages": (20, 62, 93, 125), "age": 40}


def test_elves_and_half_elves_stay_within_the_srd_table():
    for base, sex, low, high, light, heavy in (
            (ELF, "male", 55, 65, 87, 157), (ELF, "female", 55, 65, 82, 152), (HALF, "male", 57, 71, 104, 228), (HALF, "female", 55, 69, 84, 208)):
        found = [someone(i, sex=sex, **base) for i in range(300)]
        assert all(low <= one["inches"] <= high and light <= one["pounds"] <= heavy for one in found)
        assert abs(sum(one["inches"] for one in found) / 300 - (low + high) / 2) < 1


def test_elven_looks_only_with_elven_blood():
    eyes, hair = {word for _colour, word in engine.ELF_EYES}, {word for _colour, word in engine.ELF_HAIR}
    humans, elves, halves = ([someone(i, **base) for i in range(300)] for base in ({}, ELF, HALF))
    assert not any(one["point"] or one["eye_word"] in eyes or one["hair_word"] in hair for one in humans)
    assert all(one["point"] == 1 and not one["beard"] and one["hairstyle"] not in ("bald", "crown") for one in elves)
    assert all(0 < one["point"] < 1 for one in halves) and any(one["beard"] for one in halves)
    share = [sum(one["eye_word"] in eyes for one in group) / 300 for group in (elves, halves)]
    assert share[0] > share[1] > 0.1
    assert any(one["hair_word"] in hair for one in elves) and not any(one["hair_word"] in hair for one in halves)
    for one in elves[:60] + halves[:60]:
        text = engine.describe(one, "Ada", False)
        assert "ears" in text and "None" not in text
        ET.fromstring(portrait(one))


KIN = {"dwarf": ((40, 125, 188, 250), 60), "gnome": ((40, 100, 150, 200), 60), "halfling": ((20, 50, 75, 100), 30), "half-orc": ((14, 30, 45, 60), 25)}


def test_the_other_races_stay_within_the_srd_table():
    for race, sex, low, high, light, heavy in (
            ("dwarf", "male", 47, 53, 134, 226), ("dwarf", "female", 45, 51, 104, 196), ("gnome", "male", 38, 44, 42, 48), ("gnome", "female", 36, 42, 37, 43),
            ("halfling", "male", 34, 40, 32, 38), ("halfling", "female", 32, 38, 27, 33), ("half-orc", "male", 60, 82, 154, 438), ("half-orc", "female", 55, 77, 114, 398)):
        ages, age = KIN[race]
        found = [someone(i, race=race, sex=sex, ages=ages, age=age) for i in range(250)]
        assert all(low <= one["inches"] <= high and light <= one["pounds"] <= heavy for one in found)
        assert abs(sum(one["inches"] for one in found) / 250 - (low + high) / 2) < 1
        assert len({engine.build_word(one) for one in found}) > 4


def test_what_each_race_has_of_its_own():
    def group(race, sex):
        ages, age = KIN[race]
        return [someone(i, race=race, sex=sex, ages=ages, age=age) for i in range(150)]
    assert all(one["beard"] for one in group("dwarf", "male")) and not any(one["beard"] for one in group("dwarf", "female"))
    assert all(one["point"] == 0 for one in group("dwarf", "male"))
    assert sum(one["hairstyle"] == "wild" for one in group("gnome", "male")) > 20
    assert {one["beard"] for one in group("halfling", "male")} == {"", "sideburns"}
    orcs = group("half-orc", "male") + group("half-orc", "female")
    assert all(one["tusks"] >= 0.25 and one["types"]["pointed"][0] == "short" and "gre" in one["skin_word"] for one in orcs)
    assert not any(someone(i)["tusks"] or someone(i)["frame"] for i in range(50))
    for race in KIN:
        for one in group(race, "female")[:12] + group(race, "male")[:12]:
            text = engine.describe(one, "Ada", False)
            assert "None" not in text
            ET.fromstring(portrait(one))


def test_everyday_clothes_vary():
    for sex in ("male", "female"):
        assert len({someone(i, sex=sex, wealth=100)["clothes"]["style"] for i in range(200)}) >= 7
    found = [someone(i, wealth=30)["clothes"] for i in range(200)]
    assert any(one.get("patch") for one in found) and any(one.get("pattern") for one in found) and any(one.get("kerchief") for one in found)


def test_low_necklines_and_figures_only_from_18():
    """Humans count as adults at 15, half-orcs at 14."""
    for race, ages in (("human", PLAIN["ages"]), ("half-orc", (14, 30, 45, 60))):
        for wealth in (100, 900, 9000):
            for age in (14, 15, 17):
                for one in (someone(i, race=race, ages=ages, sex="female", age=age, wealth=wealth) for i in range(80)):
                    assert one["bust"] == 0 and not one["clothes"].get("low")
            grown = [someone(i, race=race, ages=ages, sex="female", age=24, wealth=wealth) for i in range(80)]
            assert all(one["bust"] > 0 for one in grown) and any(one["clothes"].get("low") for one in grown)
    assert not any(someone(i)["bust"] for i in range(50))
    # The drawing keeps to it too.
    one = {**someone(9, sex="female"), "bust": 0}
    assert portrait({**one, "clothes": {**one["clothes"], "style": "low_gown", "low": True}}) == portrait({**one, "clothes": {**one["clothes"], "style": "low_gown", "low": False}})


def test_a_half_elf_takes_after_the_human_and_the_elf():
    parents, races = {3: (1, 2)}, {1: "human", 2: "elf", 3: "half-elf"}
    for seed in range(40):
        genes = {i: engine.genes_of(seed, i, parents, None, races) for i in (1, 2, 3)}
        assert genes[3]["elf_eyes"][0] == 0 and genes[3]["elf_eyes"][1] in genes[2]["elf_eyes"]
        types = {i: engine.types_of(seed, i, parents, {}, None, races) for i in (1, 2, 3)}
        assert all(types[3][part][0] in types[1][part] and types[3][part][1] in types[2][part] for part in TYPES)


def test_necklaces_lie_under_collars_and_earrings_over_the_ears():
    """Reported by the user: a chain ended on the front of the collar."""
    gold = 'stroke="#c79d3d" stroke-width="2"'
    for style, above in (("doublet", "collar"), ("cowl", "cowl"), ("tunic", "cloakr")):
        one = {**someone(9), "accessories": [jewel("necklace", "chain"), jewel("earrings", "ring")]}
        one["clothes"] = {**one["clothes"], "style": style, "second": "#80602f", "cloak": "#27406b" if style == "tunic" else ""}
        picture = portrait(one).split("</defs>")[1]
        assert picture.index(gold) < picture.index(f"{above}g)")
        assert picture.index('r="4" fill="none"') > picture.index("skin)")


def test_every_drawn_look_has_words():
    for i in range(300):
        for sex in ("male", "female"):
            text = engine.describe(someone(i, sex=sex, age=15 + i % 70, wealth=40 + 20 * i), "Ada", sex == "male")
            assert text.startswith("Ada is ") and text.endswith(".") and "None" not in text


def test_the_picture_for_the_pdf_is_cut_out():
    for style in ("doublet", "mail", "plate", "fur", "kirtle"):  # dashes, arcs, gradients
        one = someone(9)
        picture = picture_of(portrait({**one, "accessories": [jewel("necklace", "chain"), jewel("brooch", "disc")], "clothes": {**one["clothes"], "style": style}}, background=False), height=240)
        alpha = picture.getchannel("A")
        assert picture.mode == "RGBA" and picture.width == 192
        assert alpha.getpixel((2, 2)) == 0 and alpha.getpixel((picture.width // 2, picture.height // 2)) == 255
        skin = [int(one["skin"][k:k + 2], 16) for k in (1, 3, 5)]
        forehead = picture.getpixel((picture.width // 2, 45))[:3]
        assert all(abs(a - b) < 60 for a, b in zip(forehead, skin))


def test_the_heaviest_armour_owned_is_worn_and_named():
    for slug, style in armour.WORN.items():
        found = [someone(i, items={slug, "padded"}, **{"class": "fighter"}) for i in range(40)]
        assert all(one["clothes"]["style"] == style for one in found), slug  # owned armour always shows
        one = next(one for one in found if one["clothes"]["style"] == style)
        assert armour.WORDS[style] in engine.describe(one, "Ada", True)
        assert one["clothes"]["leather"] in armour.LEATHERS and one["clothes"]["metal"] in armour.SCALES
        assert not any(item["kind"] != "holy" for item in one["accessories"] if item["slot"] == "necklace")
    assert armour.worn({"leather", "full-plate", "chain-shirt"}) == "plate" and armour.worn({"longsword"}) is None


def test_spears_bows_and_crossbows_are_slung_over_the_shoulders():
    for kind in weapons.BOWS + weapons.SPEARS:
        one = someone(3, items={kind, "arrows-20"})
        assert [item["kind"] for item in one["slung"]] == [kind]
        assert one["quiver"] == (kind in ("longbow", "longbow-composite", "shortbow", "shortbow-composite"))
        assert weapons.WORDS[kind] in engine.describe(one, "Ada", True)
        ET.fromstring(portrait(one))
    both = [someone(i, items={"spear", "longbow", "arrows-20", "lance", "crossbow-hand"}) for i in range(30)]
    assert all([item["kind"] for item in one["slung"]] == ["longbow", "spear"] and not one["quiver"] for one in both)
    assert all(one["slung"][0]["side"] == -one["slung"][1]["side"] for one in both)
    assert {one["slung"][0]["side"] for one in both} == {-1, 1}
    assert someone(3, items={"longsword", "lance", "crossbow-hand"})["slung"] == []
    assert "carries" not in engine.describe(someone(3), "Ada", True)


def test_an_instrument_goes_on_a_free_shoulder():
    for perform, kind in (("string", "lute"), ("wind", "bagpipes"), ("percussion", "drum"), ("sing", "lute"), (None, "lute")):
        one = someone(3, items={"musical-instrument-common"}, perform=perform)
        assert one["slung"] == [{"kind": kind, "side": one["slung"][0]["side"]}]
        assert weapons.WORDS[kind] in engine.describe(one, "Ada", True)
    with_bow = someone(3, items={"musical-instrument-masterwork", "longbow", "arrows-20"}, perform="wind")
    assert [item["kind"] for item in with_bow["slung"]] == ["longbow", "bagpipes"] and not with_bow["quiver"]
    assert with_bow["slung"][0]["side"] == -with_bow["slung"][1]["side"]
    full = someone(3, items={"musical-instrument-common", "longbow", "spear"})
    assert [item["kind"] for item in full["slung"]] == ["longbow", "spear"]  # both shoulders taken


def test_slung_weapons_show_beside_long_hair():
    import re
    from engine.portrait import _Sheet
    for frame, fullness, muscle, sex in (((14, 10, -10), 1, 1, "male"), ((-24, -5, -5), -1, -1, "female"), (None, 0, 0, "female")):
        one = {**someone(9, sex=sex), "frame": frame, "fullness": fullness, "muscle": muscle}
        for kind in weapons.BOWS + weapons.SPEARS + tuple(weapons.INSTRUMENTS.values()):
            for side in (-1, 1):
                sheet = _Sheet(one)
                weapons.draw_back(sheet, [{"kind": kind, "side": side}], quiver=True)
                points = [point for d in re.findall(r'd="([^"]+)"', "".join(sheet.out)) for line, _closed in lines_of(d) for point in line]
                # Life-size, long weapons leave the picture; what is in it and above
                # the shoulder shows beside hair that falls to the shoulders.
                high = [x for x, y in points if 0 <= x <= 400 and 0 <= y < sheet.face.neck_y - 60]
                beside = [abs(x - 200) > sheet.face.skull + 30 for x in high]
                # Most of it; a crossbow's arms and a halberd's blade reach in towards the head.
                assert high and sum(beside) / len(beside) > (0.2 if kind.startswith("crossbow") else 0.7), (kind, side, frame, sum(beside) / len(beside))


def test_every_deity_has_its_holy_symbol():
    import json
    from pathlib import Path
    deities = json.loads((Path(__file__).parents[1] / "rules/data/srd/deities.json").read_text(encoding="utf-8"))
    assert set(holy_symbols.SLUGS) == {deity["slug"] for deity in deities}
    plain = holy_symbols._emblem(None, "#a9adb0")
    for slug in holy_symbols.SLUGS + (None,):
        parts = holy_symbols._emblem(slug, "#a9adb0")
        assert slug is None or parts != plain
        for part in parts:
            if part[0] == "leaf":
                continue
            for points, _closed in lines_of(holy_symbols.moved(part[0], 0, 0)):
                assert all(-16 <= x <= 16 and -3 <= y <= 32 for x, y in points), slug  # within the pendant's frame
    assert holy_symbols.moved("M1 2L3 4A2 2 0 0 1 5 6H7V8Z", 10, 20, 2) == "M12 24L16 28A4 4 0 0 1 20 32H24V36Z"


def test_a_holy_symbol_hangs_below_another_necklace():
    owner = {"items": {"holy-symbol-silver"}, "deity": {"slug": "pelor", "name": "Pelor"}, "sex": "female", "wealth": 9000}
    found = [someone(i, **owner) for i in range(60)]
    assert all(any(item["kind"] == "holy" and item["deity"] == "pelor" for item in one["accessories"]) for one in found)
    both = [one for one in found if len([item for item in one["accessories"] if item["slot"] == "necklace"]) == 2]
    assert both  # worn together with a necklace of another kind
    assert "a silver holy symbol of Pelor" in engine.describe(both[0], "Ada", False)
    assert words({"slot": "necklace", "kind": "holy", "metal": "wood"}) == "a wooden holy symbol"
    one = {**someone(9), "accessories": [jewel("necklace", "chain", pendant="medallion"), jewel("necklace", "holy", metal="silver", deity="pelor")]}
    picture = portrait(one)
    # The medallion's middle and the sun's rays: the symbol hangs lower.
    medallion = max(float(y) for y in __import__("re").findall(r'<circle cx="200" cy="([\d.]+)" r="9"', picture))
    assert min(y for d in __import__("re").findall(r'd="([^"]+)" fill="#d7a93a"', picture) for points, _c in lines_of(d) for _x, y in points) > medallion + 9


def test_paths_are_read():
    assert lines_of("M1 2L3 4Z") == [([(1, 2), (3, 4)], True)]
    assert lines_of("M1 2l3-4V9") == [([(1, 2), (4, -2), (4, 9)], False)]
    [(half, closed)] = lines_of("M0 0a5 5 0 0 1 10 0")  # over the top
    assert not closed and half[-1] == (10, 0) and min(y for _x, y in half) == pytest.approx(-5)


# --- The page --------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Facefield", 400, 12, parameters={"homogeneity": 100})


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def human(town):
    return Person.objects.filter(settlement=town, race__slug="human", mother__isnull=False).select_related("race", "settlement").first()


def test_the_page_describes_and_draws_on_demand(owner_client, town):
    person = human(town)
    args = [town.pk, person.number]
    page, picture, button = (reverse(f"world:{name}", args=args) for name in ("person_detail", "person_portrait_svg", "person_portrait"))
    html = owner_client.get(page).content.decode()
    assert "Create portrait" in html and "Appearance" in html and picture not in html
    assert " cm)" in html and " kg)" in html
    assert owner_client.get(picture).status_code == 404  # not asked for yet

    assert owner_client.get(button).status_code == 405
    assert owner_client.post(button, {"on": "1"}).status_code == 302
    html = owner_client.get(page).content.decode()
    assert 'data-lightbox="portrait-large"' in html and '<dialog class="lightbox" id="portrait-large"' in html
    assert picture in html and "Remove portrait" in html and "Create portrait" not in html
    assert 'width="180" height="225"' in html  # as large as the placeholder
    answer = owner_client.get(picture)
    assert answer["Content-Type"] == "image/svg+xml" and answer.content.startswith(b"<svg")
    packed = owner_client.get(picture, HTTP_ACCEPT_ENCODING="gzip")
    assert packed["Content-Encoding"] == "gzip" and len(packed.content) < len(answer.content) / 3

    # The actions stand in one row, as buttons.
    row = html.split('<div class="mark-line">')[1].split("</div>")[0]
    for name in ("person_edit", "outbreak_create", "cult_create"):
        link = row.split(reverse(f"world:{name}", args=args if name == "person_edit" else args[:1]))[0]
        assert link.endswith('<a class="button button-small" href="')

    owner_client.post(button, {"on": "0"})
    assert "Create portrait" in owner_client.get(page).content.decode()


def test_only_the_owner_gets_a_portrait(member_client, town):
    person = human(town)
    Person.objects.filter(pk=person.pk).update(has_portrait=True)
    args = [town.pk, person.number]
    assert member_client.post(reverse("world:person_portrait", args=args)).status_code == 404
    assert member_client.get(reverse("world:person_portrait_svg", args=args)).status_code == 404


def test_every_race_of_the_rules_has_looks(town):
    from rules.models import Race
    assert set(Race.objects.values_list("slug", flat=True)) <= set(engine.RACES)


def test_other_races_children_and_the_dead_keep_the_placeholder(owner_client, town, monkeypatch):
    person = human(town)
    monkeypatch.setattr(engine, "RACES", {"elf": engine.RACES["elf"]})
    html = owner_client.get(reverse("world:person_detail", args=[town.pk, person.number])).content.decode()
    assert "Create portrait" not in html and "later version" in html
    owner_client.post(reverse("world:person_portrait", args=[town.pk, person.number]), {"on": "1"})
    assert not Person.objects.get(pk=person.pk).has_portrait

    for other in Person.records.filter(settlement=town).exclude(presence=Presence.RESIDENT).select_related("race", "settlement")[:5]:
        assert appearance(other) is None and portrait_svg(other) is None


def test_parents_shape_the_looks_in_a_town(town):
    """The family tree of the database reaches the engine."""
    person = human(town)
    before = looks_of(person)
    Person.objects.filter(pk=person.pk).update(mother=None, father=None)
    assert looks_of(human_by(person.pk))["shape"] != before["shape"]


def test_the_best_perform_skill_picks_the_instrument(town):
    from world.looks import _perform
    person = human(town)
    person.skills = {"Perform (sing)": 2, "Perform (wind instruments)": 5, "Listen": 9}
    assert _perform(person) == "wind"
    person.skills = {"Listen": 9}
    assert _perform(person) is None


def test_the_deity_reaches_the_holy_symbol(town):
    from rules.models import Deity
    person = human(town)
    deity = Deity.objects.get(slug="moradin")
    Person.objects.filter(pk=person.pk).update(deity=deity, equipment=[{"slug": "holy-symbol-wooden", "name": "Holy symbol, wooden"}])
    holy = [item for item in looks_of(human_by(person.pk))["accessories"] if item["kind"] == "holy"]
    assert holy == [{"slot": "necklace", "kind": "holy", "metal": "wood", "deity": "moradin", "god": "Moradin"}]


def human_by(pk):
    return Person.objects.select_related("race", "settlement").get(pk=pk)


def test_pendants_are_worn_over_armour_too():
    worn = [someone(i, items={"full-plate"}, wealth=9000, sex="female", **{"class": "fighter"}) for i in range(40)]
    assert all(one["clothes"]["style"] == "plate" for one in worn)
    with_pendant = [one for one in worn if any(piece["slot"] == "necklace" for piece in one["accessories"])]
    assert len(with_pendant) > 10
    assert "dasharray" in portrait(with_pendant[0])  # the chain is drawn


def test_slung_weapons_are_drawn_near_life_size_within_the_picture():
    """About 6.5 picture units to the centimetre (a crossbow once looked like
    a toy), yet all of them stay within the picture (at full life size, long
    weapons left it by far)."""
    import re
    from engine.portrait import _Sheet

    def extent(kind, side=1, one=None):
        sheet = _Sheet(one or someone(9))
        weapons.draw_back(sheet, [{"kind": kind, "side": side}])
        points = [point for d in re.findall(r'd="([^"]+)"', "".join(sheet.out)) for line, _closed in lines_of(d) for point in line]
        xs, ys = [x for x, y in points if y < 480], [y for _, y in points]
        return min(xs), max(xs), min(ys), max(xs) - min(xs)
    assert extent("crossbow-light")[3] > 180 and extent("crossbow-heavy")[3] > extent("crossbow-light")[3]
    assert extent("longbow")[2] < 20 < 50 < extent("shortbow")[2]
    assert extent("spear")[2] < 20 and extent("halberd")[2] < 20
    for frame, fullness, muscle, sex in (((20, 15, 0), 1, 1, "male"), ((-24, -5, -5), -1, -1, "female")):
        one = {**someone(9, sex=sex), "frame": frame, "fullness": fullness, "muscle": muscle}
        for kind in weapons.BOWS + weapons.SPEARS + tuple(weapons.INSTRUMENTS.values()):
            for side in (-1, 1):
                left, right, top, _ = extent(kind, side, one)
                assert left >= 0 and right <= 400 and top >= 0, (kind, side, left, right, top)


def test_the_sick_show_their_disease_and_nothing_else_changes():
    well = someone(4)
    for disease, infection, sign in (("filth-fever", "injury", "pustules"), ("red-ache", "injury", "rash"), (None, "contact", "pustules"),
                                     (None, "ingested", "pallor")):
        sick = someone(4, illness={"disease": disease, "infection": infection, "state": "ill"})
        assert sign in sick["sickness"]["signs"] and not sick["sickness"]["bedridden"]
        assert {k: v for k, v in sick.items() if k not in ("sickness", "skin")} == {k: v for k, v in well.items() if k not in ("sickness", "skin")}
        assert "looks ill" in engine.describe(sick, "Ada", False)
        assert len(portrait(sick)) > len(portrait(well))
    bedridden = someone(4, illness={"disease": "mummy-rot", "infection": "contact", "state": "helpless"})
    assert bedridden["sickness"]["bedridden"] and bedridden["skin"] != well["skin"] and "lies ill in bed" in engine.describe(bedridden, "Ada", False)
    assert someone(4, illness={"disease": "filth-fever", "infection": "injury", "state": "incubating"}) == well
    healed = someone(4, illness={"disease": "filth-fever", "infection": "injury", "state": "recovered"})
    assert healed["marks"] == well["marks"] + ["pockmarks"] and "pockmarks" in engine.describe(healed, "Ada", False)
    assert "pockmarks" not in someone(4, illness={"disease": "shakes", "infection": "contact", "state": "recovered"})["marks"]


TOWN_ARMS = {"field": "azure", "ordinary": "fess", "ordinary_tincture": "or", "charge": "star", "tincture": "or"}


def test_the_watch_wears_the_town_colours_and_officers_a_gilt_edge():
    from engine import livery

    assert livery.colours(TOWN_ARMS) == ("azure", "or")
    plain = someone(5, items=frozenset({"full-plate"}), **{"class": "fighter"})
    watchman = someone(5, items=frozenset({"full-plate"}), livery={"arms": TOWN_ARMS, "rank": "sergeant"}, **{"class": "fighter"})
    captain = someone(5, items=frozenset({"full-plate"}), livery={"arms": TOWN_ARMS, "rank": "captain"}, **{"class": "fighter"})
    sleuth = someone(5, livery={"arms": TOWN_ARMS, "rank": "investigator"})
    assert {k: v for k, v in watchman.items() if k != "livery"} == {k: v for k, v in plain.items() if k != "livery"}
    assert "blue and gold tabard with the town's arms" in engine.describe(watchman, "Ada", False)
    assert "edged in gilt" in engine.describe(captain, "Ada", False) and "edged in gilt" not in engine.describe(watchman, "Ada", False)
    assert "small badge with the town's arms" in engine.describe(sleuth, "Ada", False)
    drawn, officer = portrait(watchman), portrait(captain)
    assert livery.CLOTH["azure"] in drawn and livery.CLOTH["azure"] not in portrait(plain)
    assert livery.GILT in officer and livery.GILT not in drawn
    assert "badgesh" in portrait(sleuth) and livery.CLOTH["azure"] not in portrait(sleuth).replace(livery.CLOTH["azure"], "", 0)
    picture_of(drawn)  # the PDF sheet can draw it


def test_a_chain_on_full_plate_lies_under_the_gorget():
    from engine import jewellery

    for index in range(1, 400):
        found = someone(index, items=frozenset({"full-plate"}), wealth=4000, **{"class": "fighter"})
        if found["clothes"]["style"] == "plate" and any(item["slot"] == "necklace" for item in found["accessories"]):
            break
    else:
        pytest.skip("nobody in plate with a necklace")
    drawn = portrait(found)
    gorget = drawn.index('gorgetg)"')  # where the gorget is filled
    metal = jewellery.METALS[next(item for item in found["accessories"] if item["slot"] == "necklace")["metal"]]
    assert drawn.index(f'stroke="{metal}"') < gorget  # drawn first, so the gorget covers the chain


def test_buckles_turn_with_their_strap():
    from engine.drawing import buckle

    class Sheet:
        def __init__(self):
            self.paths = []

        def path(self, d, **_more):
            self.paths.append(d)

    s = Sheet()
    buckle(s, [(0, 0), (100, 100)], 0.5, 10)
    numbers = [float(v) for v in s.paths[0].replace("M", " ").replace("L", " ").replace("Z", " ").split()]
    (x0, y0), (x1, y1) = numbers[0:2], numbers[2:4]
    assert abs((x1 - x0) - (y1 - y0)) < 0.2  # the frame's side runs along the strap, at 45 degrees


def test_a_races_palette_from_the_rules_sets_skin_hair_and_eyes():
    from engine.looks import clean_palette, default_palette

    assert clean_palette({}, "elf") == (default_palette("elf"), [])
    assert default_palette("human")["special_eyes"] == [] and default_palette("elf")["special_hair"]
    broken, errors = clean_palette({"skin": [["#fff", "x"]], "nonsense": []}, "human")
    assert broken["skin"] == default_palette("human")["skin"] and len(errors) == 2
    plain = someone(3)
    palette = {**default_palette("human"), "skin": [["#00ff00", "green"], ["#00ff00", "green"]], "hair": [["#0000ff", "blue"]],
               "light_eyes": [["#ff0000", "red"]], "dark_eyes": [["#ff0000", "red"]]}
    painted = someone(3, palettes={"human": palette})
    assert painted["skin_word"] == "green" and painted["skin"] != plain["skin"]
    assert painted["hair_word"] in ("blue",) + tuple(word for _c, word in default_palette("human")["red_hair"])
    assert painted["eye_word"] == "red" and painted["shape"] == plain["shape"]  # only the colours change
