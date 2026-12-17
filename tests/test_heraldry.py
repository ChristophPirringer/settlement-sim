"""The coats of arms: engine/heraldry.py, engine/heraldry_charges.py,
world/heraldry.py and its pages."""
import xml.etree.ElementTree as ET

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from engine import heraldry as h
from engine.heraldry_charges import DRAWINGS, VARIANTS, moved, transform
from world.heraldry import arms_of, facts, stored
from world.portrait_image import _Picture, lines_of
from world.transfer import import_settlement, read_upload, settlement_zip

THORP = {"size": 0, "wealth": 20, "tags": ["plains"], "resources": [("wheat", "grain")], "races": ["human"], "deity": ""}
METROPOLIS = {"size": 7, "wealth": 90, "tags": ["capital", "river", "fortress"], "resources": [("gold", "precious")],
              "races": ["human"], "deity": ""}
HOLY = {"size": 4, "wealth": 50, "tags": ["holy-city", "hills"], "resources": [("vineyards", "produce")], "races": ["dwarf"],
        "deity": "moradin"}


def parsed(picture):
    root = ET.fromstring(picture)
    # Only shapes the PDF rasterizer knows, and never any words.
    tags = {node.tag.split("}")[-1] for node in root.iter()}
    assert tags <= {"svg", "defs", "filter", "feGaussianBlur", "clipPath", "g", "path", "circle", "ellipse"}
    return root


def drawable(picture):
    """The picture goes through world/portrait_image.py's rasterizer."""
    drawing = _Picture(picture.replace(' xmlns="http://www.w3.org/2000/svg"', "", 1), 0.5)
    for node in drawing.root:
        if node.tag != "defs":
            drawing.draw(node)


# --- The engine -------------------------------------------------------------------------------

def test_every_charge_has_its_drawings_and_they_fit_their_frame():
    for kind, draw in DRAWINGS.items():
        seen = set()
        for variant in range(VARIANTS):
            parts = draw(variant)
            assert parts, kind
            text = "".join(d for _role, d, _width in parts)
            seen.add(text)
            numbers = [abs(v) for d in text.split('M')[1:] for points, _closed in lines_of('M' + d) for point in points for v in point]
            assert max(abs(v) for v in numbers) < 62, (kind, variant)
        assert len(seen) == VARIANTS, kind  # each drawing differs


def test_transform_moves_turns_and_mirrors_paths():
    assert transform("M10 0L20 0", 100, 50, 2) == "M120 50L140 50"
    assert transform("M10 0H20V5", flip=True) == "M-10 0L-20 0L-20 5"
    turned = transform("M10 0", turn=90)
    assert turned == "M0 10"
    assert moved([("b", "M0 0L1 1", 3)], k=2)[0][2] == 6


def test_same_settlement_same_arms_and_another_draw_differs():
    assert h.design(5, METROPOLIS) == h.design(5, METROPOLIS)
    draws = {repr(h.design(5, METROPOLIS, draw)) for draw in range(12)}
    assert len(draws) >= 10


def test_larger_and_richer_towns_get_more_elaborate_arms():
    def features(arms):
        return sum((arms["division"] != "plain", bool(arms["ordinary"]), arms["line"] != "straight", bool(arms["chief"]),
                    bool(arms["bordure"]), bool(arms["escutcheon"]), arms["diaper"], bool(arms["crown"]),
                    bool(arms["branches"]), bool(arms["behind"])))
    small = [h.design(seed, THORP) for seed in range(60)]
    large = [h.design(seed, METROPOLIS) for seed in range(60)]
    assert sum(map(features, small)) / 60 < 1.2 < 4 < sum(map(features, large)) / 60
    assert all(not arms["crown"] and not arms["branches"] and not arms["bordure"] for arms in small)
    assert all(arms["crown"] == 5 or arms["helmet"] for arms in large)  # a helmet takes the crown's place
    assert sum(bool(arms["branches"]) for arms in large) > 30
    # Size alone: a large town has a crown of three towers.
    assert h.design(1, dict(THORP, size=4))["crown"] == 3


def test_what_the_town_is_known_for_shows_on_its_arms():
    wine = dict(THORP, size=3, resources=[("vineyards", "produce")], tags=[], races=[])
    mains = [h.design(seed, wine)["charge"] for seed in range(80)]
    assert mains.count("grapes") > 40
    port = dict(THORP, size=3, resources=[], tags=["port"], races=[])
    assert [h.design(seed, port)["charge"] for seed in range(40)].count("ship") > 25


def test_holy_cities_always_bear_their_gods_emblem_in_varying_places():
    places = set()
    for seed in range(60):
        arms = h.design(seed, HOLY)
        assert arms["holy"] in ("chief", "centre", "canton", "inescutcheon") and arms["deity"] == "moradin"
        places.add(arms["holy"])
        # The emblem is always on a colour (it is of metal).
        holder = {"chief": arms["chief"], "canton": arms["canton"], "inescutcheon": arms["escutcheon"], "centre": arms["field"]}[arms["holy"]]
        assert holder in h.COLOURS, arms
        plain = h.svg(dict(arms, holy=""))
        assert h.svg(arms) != plain
    assert len(places) == 4
    assert not h.design(1, dict(HOLY, tags=["hills"]))["holy"]  # an ordinary town: no emblem
    assert not h.design(1, dict(HOLY, deity=""))["holy"]  # no faith: none


def test_charges_keep_the_rule_of_tincture():
    for seed in range(150):
        for facts_ in (THORP, METROPOLIS, HOLY, dict(METROPOLIS, size=4, wealth=50)):
            arms = h.design(seed, facts_)
            for x, y, _size, which in h.spots(arms):
                if which != "holy":
                    below = h.under(arms, x, y)
                    assert h.metal(h.on(arms["tincture"], below, arms)) != h.metal(below), (seed, arms)
            if arms["chief"] and not arms["holy"]:
                assert h.metal(arms["chief"]) != h.metal(arms["field"]), arms
            if arms["bordure"]:
                assert arms["bordure"] not in (arms["field"], arms["field2"]), arms


@pytest.mark.parametrize("division", h.DIVISIONS)
def test_every_division_draws_on_every_shape_and_as_a_banner(division):
    for i, shape in enumerate(h.SHAPES):
        arms = dict(h.DEFAULTS, shape=shape, division=division, line=h.LINES[i + 1], field="ermine", field2="gules",
                    escutcheon="or" if division in h.PATTERNED else "", diaper=True)
        for banner in (False, True):
            picture = h.svg(arms, banner=banner)
            parsed(picture)
        drawable(picture)


@pytest.mark.parametrize("ordinary", h.ORDINARIES[1:])
def test_every_ordinary_and_ornament_draws(ordinary):
    for i, line in enumerate(h.LINES):
        arms = dict(h.DEFAULTS, ordinary=ordinary, line=line, chief="argent", chief_count=3, bordure="or", roundels=True,
                    canton="gules", crown=h.CROWNS[i % 4], crown_gold=bool(i % 2), branches=h.BRANCHES[i % 4],
                    behind=h.BEHIND[i % 5], holy=h.HOLY_PLACES[i % 5], deity="pelor")
        parsed(h.svg(arms))
    drawable(h.svg(arms))


def test_helmets_crests_and_supporters_draw_and_keep_their_rules():
    from engine import heraldry_ornaments as o

    for i, helmet in enumerate(o.HELMETS[1:]):
        for crest in o.CRESTS:
            arms = h.clean(dict(h.DEFAULTS, helmet=helmet, mantling=True, crest=crest, supporters=o.SUPPORTERS[1 + i], crown=4,
                                branches="laurel", charge="lion"))
            assert arms["crown"] == 0 and arms["branches"] == ""  # the helmet and the supporters take their places
            parsed(h.svg(arms))
    drawable(h.svg(arms))
    bare = h.clean(dict(h.DEFAULTS, mantling=True, crest="plumes", supporters="dragons"))
    assert not bare["mantling"] and not bare["crest"] and not bare["supporters"]  # no helmet, no such beast
    large = [h.design(seed, METROPOLIS) for seed in range(80)]
    assert 0 < sum(bool(a["supporters"]) for a in large) < 80 and any(a["helmet"] and a["crest"] for a in large)
    assert not any(a["supporters"] or a["helmet"] for a in (h.design(seed, THORP) for seed in range(40)))


def test_every_charge_draws_in_arms():
    for kind in DRAWINGS:
        for variant in range(VARIANTS):
            parsed(h.svg(dict(h.DEFAULTS, charge=kind, variant=variant, count=3, tincture="sable", field="or")))


def test_charges_keep_clear_of_lines_edges_and_each_other():
    """The user's wish: nothing overlaps what it should not, and what lies
    in a part of the field keeps a margin from its borders."""
    from engine.heraldry_fit import Shape, _far_from, apart, margin_for

    checked = 0
    for seed in range(80):
        for facts_ in (THORP, METROPOLIS, HOLY, dict(METROPOLIS, size=5, tags=["port", "pilgrimage-site"], deity="pelor")):
            arms = h.design(seed, facts_)
            for banner in (False, True):
                frame = Shape(h.outline(arms["shape"], banner))
                items = h.layout(arms, banner)
                for one in items:
                    assert one["fits"], (seed, arms, one["area"], one["kind"])
                    points = one["points"]
                    edge_room = margin_for(one["size"]) + (h.BORDURE if arms["bordure"] else 0) - 0.5
                    assert all(frame.contains(p) for p in points[::5]) and _far_from(points, [(a, b) for a, b, *_box in frame.edges], edge_room)
                    if one["area"] == "field" and arms["chief"]:
                        assert min(y for _x, y in points) > h.CHIEF + 2
                    if one["area"] == "chief":
                        assert max(y for _x, y in points) < h.CHIEF - 2
                    checked += 1
                for i, one in enumerate(items):
                    for other in items[i + 1:]:
                        assert apart(one["points"], other["points"], 2.0), (seed, arms)
    assert checked > 500


def test_crowded_hand_made_arms_leave_out_what_has_no_room():
    arms = dict(h.DEFAULTS, division="per_saltire", bordure="gules", escutcheon="azure", charge="bull", chief="argent", chief_count=3)
    items = h.layout(arms)
    from engine.heraldry_fit import apart

    drawn = [one for one in items if one["fits"]]
    assert drawn
    assert all(apart(one["points"], other["points"], 2.0) for i, one in enumerate(drawn) for other in drawn[i + 1:])
    parsed(h.svg(arms))


def test_stored_or_edited_arms_are_checked():
    assert h.clean(None) == h.DEFAULTS
    odd = h.clean({"field": "pink", "count": 9, "diaper": "yes", "crown": True, "deity": "x" * 200, "charge": "dragon", "extra": 1})
    assert odd == h.DEFAULTS
    assert h.clean({"field": "gules", "crown": 4, "diaper": True})["field"] == "gules"


# --- The settlement ---------------------------------------------------------------------------

pytestmark = pytest.mark.django_db(transaction=False)


@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Arms Hollow", 3000, 77, generate=False)


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def test_the_facts_come_from_the_settlement(town):
    found = facts(town)
    assert found["size"] == 4 and found["races"][0] == "human"  # 3000 people: a large town
    assert found["resources"] and all(isinstance(category, str) for _slug, category in found["resources"])
    town.tags = ["holy-city"]
    town.parameters = {"religiosity": 90}
    assert facts(town)["deity"]
    assert arms_of(town)["holy"]


def test_the_settlement_page_shows_the_shield_and_the_map_the_banner(owner_client, town):
    page = owner_client.get(reverse("world:settlement_detail", args=[town.pk])).content.decode()
    assert reverse("world:arms_svg", args=[town.pk]) in page and reverse("world:arms_redraw", args=[town.pk]) in page
    picture = owner_client.get(reverse("world:arms_svg", args=[town.pk]))
    assert picture["Content-Type"] == "image/svg+xml"
    parsed(picture.content.decode())
    banner = owner_client.get(reverse("world:arms_svg", args=[town.pk]) + "?banner=1").content.decode()
    assert banner != picture.content.decode()
    town_map = owner_client.get(reverse("world:town_map", args=[town.pk])).content.decode()
    assert 'class="map-banner"' in town_map and 'clipPath id="bannersh"' in town_map


def test_only_the_owner_sees_or_changes_the_arms(client, django_user_model, town):
    client.force_login(django_user_model.objects.create_user("stranger", password="x"))
    assert client.get(reverse("world:arms_svg", args=[town.pk])).status_code == 404
    assert client.get(reverse("world:arms_edit", args=[town.pk])).status_code == 404
    assert client.post(reverse("world:arms_redraw", args=[town.pk])).status_code == 404


def test_draw_another_makes_new_arms(owner_client, town):
    before = arms_of(town)
    assert owner_client.get(reverse("world:arms_redraw", args=[town.pk])).status_code == 405  # changes only by POST
    response = owner_client.post(reverse("world:arms_redraw", args=[town.pk]))
    assert response.status_code == 302
    town.refresh_from_db()
    assert stored(town) == {"draw": 1}
    assert arms_of(town) != before


def _fields(arms):
    return {key: ("on" if value else "") if isinstance(value, bool) else str(value) for key, value in arms.items()}


def test_the_editor_saves_checks_and_drops_hand_edits(owner_client, town):
    url = reverse("world:arms_edit", args=[town.pk])
    page = owner_client.get(url).content.decode()
    assert 'name="division"' in page and "csrfmiddlewaretoken" in page
    wanted = dict(arms_of(town), field="purpure", field2="or", division="per_pale", charge="bee", tincture="argent", crown=4)
    owner_client.post(url, _fields(wanted))
    town.refresh_from_db()
    assert arms_of(town)["field"] == "purpure" and arms_of(town)["charge"] == "bee" and arms_of(town)["crown"] == 4
    # A value that is not on the list is refused; nothing changes.
    response = owner_client.post(url, dict(_fields(wanted), field="pink"))
    assert response.status_code == 200 and "field" in response.context["form"].errors
    town.refresh_from_db()
    assert arms_of(town)["field"] == "purpure"
    # The live picture shows edits without saving them.
    preview = owner_client.get(reverse("world:arms_svg", args=[town.pk]), dict(_fields(dict(wanted, field="vert")), preview="1"))
    assert h.TINCTURES["vert"] in preview.content.decode()
    town.refresh_from_db()
    assert arms_of(town)["field"] == "purpure"
    owner_client.post(url, {"action": "reset"})
    town.refresh_from_db()
    assert "design" not in stored(town)


def test_the_arms_travel_with_the_settlement_zip(town, module_owner):
    town.arms = {"draw": 3, "design": dict(h.DEFAULTS, field="vert", charge="boar")}
    town.save()
    copy, _report = import_settlement(module_owner, read_upload(SimpleUploadedFile("town.zip", settlement_zip(town))))
    assert stored(copy) == stored(town)
    assert arms_of(copy)["charge"] == "boar"
