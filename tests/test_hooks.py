"""Plot hooks and rumours (engine/hooks.py, world/hooks.py, world/hook_views.py)."""
import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from engine import hook_people
from engine.character_description import SECRETS
from engine.hook_wording import ENEMIES, HEARD, KINDS, RACKET_TYPES
from engine.hooks import CASTING, HOOKS_BY_SIZE, Caster, Town, _Writer, draw_hooks, reward_of, tokens, write
from engine.rng import make_rng
from world.generation import generate_people
from world.hooks import add_hook, ensure_hooks, gather, hook_rows, redraw_hooks, replace_hook
from world.marks import save_note, set_bookmark
from world.models import Hook, HookLink, Person, Settlement
from world.transfer import import_settlement, read_upload, settlement_zip


def without_help(html):
    """The page without its "?" link to the tutorial, so a "?" left for a missing name stands out."""
    return re.sub(r'<a class="help-link.*?</a>', "", html, flags=re.S)


# --- A town made by hand in which every kind of hook is possible ---------------------

EVIL, GOOD = "CE", "LG"
SHOPS = [  # (type, group, fortune)
    ("taverns-restaurants", "lodging", 2), ("taverns-restaurants", "lodging", -2), ("moneylenders", "trade", 1),
    ("bakers", "food", -2), ("bakers", "food", 2), ("tanners", "cloth", 0), ("mines", "metal", 0), ("shipwrights", "maritime", 0),
    ("temples", "religious", 0), ("shrines", "religious", 0), (sorted(RACKET_TYPES)[0], "crime", 1),
    (sorted(RACKET_TYPES)[1], "crime", 1), ("general-stores", "trade", -1)]


def small_town(alignment=None, tags=("war-torn",), offices=True):
    """150 people; alignment: the same for everyone (default: mixed)."""
    mixed = ["LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"]
    people, dead, businesses, ties = {}, {}, {}, {}
    for i in range(150):
        pair = i ^ 1
        people[i] = {
            "index": i, "full": f"Given{i} Family{i // 2}", "given": f"Given{i}", "family": f"Family{i // 2}",
            "male": i % 2 == 0, "noun": "baker", "category": ("healing", "wilderness", "magical", "farming")[i % 4],
            "class": ("wizard", "cleric", "expert", "ranger")[i % 4], "level": 1 + i % 5, "alignment": alignment or mixed[i % 9],
            "wealth": (20, 500, 5000)[i % 3], "marital": "courting" if i < 30 else "married" if i < 100 else "widowed",
            "partner": pair if i < 100 else 1000 + i, "household": i // 2, "district": "Old Town", "work": None, "owns": [],
            "mother": None, "father": 900 if 100 <= i < 120 else None, "offices": []}
        ties[i] = [((i + 2) % 150, "hostile", "x"), ((i - 2) % 150, "hostile", "x"), ((i + 4) % 150, "close", "x")]
    for i in [900, *range(1100, 1150)]:
        dead[i] = {"index": i, "full": f"Dead{i} Late", "given": f"Dead{i}", "family": "Late", "male": i % 2 == 0, "years": 1,
                   "partner": None if i == 900 else i - 1000}
    for number, (kind, group, fortune) in enumerate(SHOPS):
        staff = list(range(30 + 5 * number, 35 + 5 * number))
        key = f"shop{number}"
        businesses[key] = {"key": key, "type": kind, "group": group, "name": f"the shop {number}", "owner": staff[0],
                           "staff": staff, "fortune": fortune, "deity": f"God {number}" if group == "religious" else "",
                           "district": "Old Town", "guild": "Guild", "master": 120 + number}
        for index in staff:
            people[index]["work"] = key
    posts = [{"name": name, "category": category, "importance": 1, "holder": 135 + n, "vacancy": "", "predecessor": None}
             for n, (name, category) in enumerate([("Mayor", "government"), ("City Council", "government"), ("Sheriff", "law"),
                                                   ("Judge", "law"), ("Harbour Master", "trade")])]
    posts.append({"name": "Treasurer", "category": "government", "importance": 1, "holder": None, "vacancy": "died",
                  "predecessor": 1149})
    slug = {"G": "kind", "E": "cruel"}
    moral = sorted(hook_people.MOTIVES_EVIL)[0]

    def mind(index):
        side = people[index]["alignment"][-1]
        return {"moral": [moral] if side in slug else [], "families": sorted(hook_people.ASKING)[:2],
                "hidden": side in slug, "secrets": ["keeps a ledger nobody has seen"] if side in slug else []}
    groups = [  # members of people otherwise unused, so that every group kind can be cast
        {"kind": "mercenaries", "name": "The Iron Company", "base": None, "leader": 100,
         "members": {100: "captain", 101: "second", 102: "mercenary", 103: "mercenary", 104: "mercenary"}},
        {"kind": "watch", "name": "The Testford Watch", "base": None, "leader": 105,
         "members": {105: "commander", 106: "captain", 107: "sergeant", 108: "watchman", 109: "watchman"}},
        {"kind": "criminals", "name": "The Black Hand", "base": None, "leader": 110,
         "members": {110: "boss", 111: "enforcer", 112: "member"}},
        {"kind": "criminals", "name": "The Grey Rats", "base": None, "leader": 113,
         "members": {113: "boss", 114: "enforcer", 115: "member"}},
        {"kind": "adventurers", "name": "The Bold Lanterns", "base": None, "leader": 116,
         "members": {116: "leader", 117: "healer", 118: "scout", 119: "arcanist"}}]

    def dread(index):
        if index % 10 == 3:
            return [{"phrase": "is slowly poisoning [[partner|full]]", "people": {"partner": index ^ 1,
                                                                                 "threat": (index + 2) % 150}}]
        return [{"phrase": "set fire to a warehouse years ago", "people": {}}] if index % 10 == 7 else []
    return Town(7, "Testford", "Small town", tags, people, dead, businesses, posts if offices else [],
                [{"key": "0", "name": "Well Square"}], [{"name": "Salt", "users": ["bakers"]}], mind, ties.__getitem__,
                groups, dread)


def cast(town, key, number=0):
    return CASTING[key][0](Caster(town, make_rng(3, key, number), ()))


def plain(hook):
    """All its text, with the tokens replaced."""
    rumours = [rumour["text"] for rumour in hook["rumours"]]
    return tokens(" ".join([hook["title"], hook["situation"], hook["truth"], hook["clue"], hook["stakes"], *rumours]),
                  lambda role, form: role if role in hook["cast"] else f"MISSING {role}")


@pytest.mark.parametrize("key", sorted(KINDS))
def test_every_sentence_of_a_kind_can_be_filled_in(key):
    town, kind = small_town(), KINDS[key]
    writer = _Writer(town, make_rng(1), cast(town, key))
    for field in ("titles", "scenes", "evil", "neutral", "good", "clues", "stakes", "true", "half", "false"):
        for sentence in getattr(kind, field):
            text = writer.fill(sentence.lstrip("~"))
            assert "{" not in text and text, sentence
    assert kind.titles and kind.scenes and kind.clues and kind.stakes and kind.true and kind.half and kind.false


@pytest.mark.parametrize("alignment", ["LG", "N", "CE"])
def test_every_kind_is_written_for_every_moral_side(alignment):
    town = small_town(alignment)
    for key, kind in KINDS.items():
        if (alignment, key) in (("LG", "blackmail"), ("N", "blackmail"), ("N", "benefactor"), ("CE", "benefactor")):
            continue  # about evil and good secrets only
        for number in range(6):
            hook = write(town, kind, cast(town, key, number), make_rng(5, key, number))
            text = plain(hook)
            assert not re.search(r"MISSING|\{|\}|\[\[|None|  ", text), text
            for part in ("situation", "truth", "clue", "stakes"):
                assert hook[part][0] in "[ABCDEFGHIJKLMNOPQRSTUVWXYZ\"", hook[part]
            assert 2 <= len(hook["rumours"]) <= 3
            assert {"true", "false"} <= {rumour["verdict"] for rumour in hook["rumours"]}


def filled(pool):
    """The lines as patterns, whatever is filled in."""
    lines = [line for group in (pool.values() if isinstance(pool, dict) else [pool]) for line in group]
    return [re.compile(re.sub(r"\\\{[^}]*\\\}", r".+?", re.escape(line))) for line in lines]


def test_what_is_going_on_follows_the_alignment():
    """Motives and reactions of evil people belong to evil people alone, and
    evil truths are told only of them."""
    for alignment, own in (("LG", "good"), ("CE", "evil"), ("N", "neutral")):
        town = small_town(alignment)
        for key in ("theft", "accused", "missing-person", "family-death"):
            hook = write(town, KINDS[key], cast(town, key), make_rng(2, key))
            truth = tokens(hook["truth"], lambda role, form: "X")
            assert any(p.match(truth) for p in filled([s.lstrip("~") for s in getattr(KINDS[key], own)])) or truth.startswith("He")
            evil = any(p.search(truth) for p in filled(hook_people.CAUGHT_EVIL))
            assert evil == (alignment == "CE"), truth


def test_a_secret_is_the_one_on_their_own_page():
    town = small_town("CE")
    texts = [write(town, KINDS["theft"], cast(town, "theft"), make_rng(n))["truth"] for n in range(30)]
    assert any("keeps a ledger nobody has seen" in text for text in texts)


def test_nobody_is_in_two_hooks_and_the_kinds_differ():
    for draw in range(5):
        hooks = draw_hooks(small_town(), 8, draw)
        people = [key for hook in hooks for kind, key in hook["cast"].values() if kind == "person"]
        assert len(people) == len(set(people))
        kinds = [hook["kind"] for hook in hooks]
        assert len(set(kinds)) == len(kinds) == 8
        groups = [KINDS[kind].group for kind in kinds]
        assert max(map(groups.count, groups)) <= 3


def test_the_same_town_has_the_same_hooks():
    assert draw_hooks(small_town(), draw=1) == draw_hooks(small_town(), draw=1)
    assert draw_hooks(small_town(), draw=1) != draw_hooks(small_town(), draw=2)
    assert len(draw_hooks(small_town())) == HOOKS_BY_SIZE["Small town"]


def test_the_situation_of_the_town_decides_the_kinds():
    def share(kind, tags):
        return sum(kind in [h["kind"] for h in draw_hooks(small_town(tags=tags), 5, draw)] for draw in range(20))
    assert share("bandits", ["bandit-country"]) > share("bandits", []) + 5
    assert share("informer", []) == 0 and not {"bandit-country"} & set(ENEMIES)
    without = [h["kind"] for draw in range(10) for h in draw_hooks(small_town(offices=False), 5, draw)]
    assert not {"vacant-seat", "corrupt-official", "split-council"} & set(without)


def test_a_town_with_nobody_has_no_hooks():
    assert draw_hooks(Town(1, "Empty", "Thorp", [], {}, {}, {}, [], [], [], None, None)) == []


def test_the_reward_follows_the_purse():
    assert reward_of(0, 1) == 2 and reward_of(100, 1) == 8 and reward_of(1000, 1) == 80 and reward_of(10**6, 1) == 2000


def test_names_at_the_start_of_a_sentence_get_a_capital():
    town = small_town()
    writer = _Writer(town, make_rng(1), cast(town, "theft"))
    assert writer.fill("{shop} is closed. {shop} was robbed.") == "[[shop|Full]] is closed. [[shop|Full]] was robbed."
    assert writer.fill("Nobody has seen {seeker}'s cat.") == "Nobody has seen [[seeker|full]]'s cat."


# --- Stored and shown ---------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Hookham", 1500, 21, parameters={})


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def url(name, town, *args):
    return reverse(f"world:{name}", args=[town.pk, *args])


def shown(town):
    return [(h.number, h.title, h.situation, h.truth) for h in town.hooks.all()]


@pytest.mark.django_db
def test_the_list_draws_them_once(owner_client, town):
    assert not town.hooks.exists()
    page = owner_client.get(url("hook_list", town))
    first = shown(town)
    assert len(first) == HOOKS_BY_SIZE["Village" if town.population <= 900 else "Small town"]
    assert owner_client.get(url("hook_list", town)).status_code == 200
    assert shown(town) == first
    text = page.content.decode()
    assert "What is really going on" in text and "[[" not in text
    for hook in town.hooks.all():
        detail = owner_client.get(url("hook_detail", town, hook.number)).content.decode()
        assert "[[" not in detail and ">?<" not in without_help(detail)
    assert "Hooks and rumours" in owner_client.get(url("settlement_detail", town)).content.decode()


@pytest.mark.django_db
def test_hooks_match_the_people(town):
    """Secrets and alignment are those on the person's own page."""
    found, seen = gather(town), 0
    for index, person in list(found.people.items())[:200]:
        mind = found.mind(index)
        assert not mind["secrets"] or (mind["hidden"] and person["alignment"][-1] in "GE")
        seen += bool(mind["secrets"])
    assert seen and SECRETS


@pytest.mark.django_db
def test_people_and_businesses_show_their_hooks(owner_client, town):
    ensure_hooks(town)
    link = HookLink.objects.filter(settlement=town, role="seeker").first()
    page = owner_client.get(url("person_detail", town, int(link.key))).content.decode()
    assert "Involved in" in page and url("hook_detail", town, link.hook.number) in page
    other = Person.records.filter(settlement=town).exclude(
        index__in=[int(key) - 1 for key in HookLink.objects.filter(kind="person").values_list("key", flat=True)]).first()
    assert "Involved in" not in owner_client.get(url("person_detail", town, other.number)).content.decode()


@pytest.mark.django_db
def test_a_new_name_shows_in_the_hook(town):
    ensure_hooks(town)
    link = HookLink.objects.filter(settlement=town, role="seeker").first()
    Person.records.filter(settlement=town, index=int(link.key) - 1).update(given_name="Ulf<b>gar")
    row = hook_rows(town, [link.hook])[0]
    assert "Ulf&lt;b&gt;gar" in row["situation"] and "<b>" not in row["situation"]


@pytest.mark.django_db
def test_the_players_sheet_does_not_tell_the_truth(owner_client, town):
    ensure_hooks(town)
    page = owner_client.get(url("rumour_list", town))
    text = page.content.decode()
    assert len(page.context["rumours"]) == sum(len(h.rumours) for h in town.hooks.all()) > 0
    assert "verdict" not in text and "half true" not in text and "Gather Information" not in text
    for row in hook_rows(town, town.hooks.all()):
        assert str(row["truth"]) not in text
    town.hooks.update(used=True)
    assert "No rumours." in owner_client.get(url("rumour_list", town)).content.decode()


@pytest.mark.django_db
def test_add_replace_remove_and_play(owner_client, town):
    ensure_hooks(town)
    before = town.hooks.count()
    assert owner_client.post(url("hook_add", town)).status_code == 302
    assert town.hooks.count() == before + 1
    people = list(HookLink.objects.filter(settlement=town, kind="person").values_list("key", flat=True))
    assert len(people) == len(set(people))
    first, second, third = town.hooks.all()[:3]
    owner_client.post(url("hook_change", town, first.number), {"do": "replace"})
    assert town.hooks.count() == before + 1 and not Hook.objects.filter(pk=first.pk).exists()
    owner_client.post(url("hook_change", town, second.number), {"do": "remove"})
    assert town.hooks.count() == before
    owner_client.post(url("hook_change", town, third.number), {"do": "used"})
    page = owner_client.get(url("hook_list", town))
    assert [row["hook"] for row in page.context["used"]] == [third]
    owner_client.post(url("hook_change", town, third.number), {"do": "unused"})
    assert not owner_client.get(url("hook_list", town)).context["used"]


@pytest.mark.django_db
def test_drawing_others_keeps_the_played_marked_and_noted(owner_client, town):
    ensure_hooks(town)
    first, second, third, *rest = town.hooks.all()
    Hook.objects.filter(pk=first.pk).update(used=True)
    set_bookmark(town, "hook", str(second.number), True)
    save_note(town, "hook", str(third.number), "Next week")
    size = len(rest) + 3
    owner_client.post(url("hooks_redraw", town))
    assert set(town.hooks.values_list("pk", flat=True)) >= {first.pk, second.pk, third.pk}
    assert not town.hooks.filter(pk__in=[hook.pk for hook in rest]).exists()
    assert town.hooks.filter(used=False).count() == size
    assert "Next week" in owner_client.get(url("hook_list", town)).content.decode()
    # A second click at the same moment does nothing.
    now = shown(town)
    redraw_hooks(town)  # this object does not know of the first click yet
    assert shown(town) == now
    redraw_hooks(town)
    assert shown(town) != now and town.hooks.filter(used=False).count() == size


@pytest.mark.django_db
def test_generating_again_gives_new_hooks_and_keeps_the_played(owner_client, town):
    ensure_hooks(town)
    first, *rest = town.hooks.all()
    Hook.objects.filter(pk=first.pk).update(used=True)
    town.seed += 1
    town.save()
    generate_people(town)
    assert list(town.hooks.all()) == [first] and town.hook_draws == 0
    # Those it names are gone, or others by now: their old names, no links.
    link = first.links.get(role="seeker")
    assert link.lost and link.label
    text = owner_client.get(url("hook_detail", town, first.number)).content.decode()
    assert link.label in text and ">?<" not in without_help(text)
    owner_client.get(url("hook_list", town))
    assert town.hooks.filter(used=False).count() == len(rest) + 1


@pytest.mark.django_db
def test_the_same_people_keep_their_links(town):
    ensure_hooks(town)
    town.hooks.update(used=True)
    generate_people(town)
    assert not HookLink.objects.filter(settlement=town, lost=True).exists()


@pytest.mark.django_db
def test_there_may_be_no_other_hook(owner_client, town, monkeypatch):
    ensure_hooks(town)
    before = shown(town)
    monkeypatch.setattr("world.hooks.draw_hooks", lambda *args: [])
    assert add_hook(town) is None and replace_hook(town, town.hooks.first()) is None
    page = owner_client.post(url("hook_change", town, town.hooks.first().number), {"do": "replace"}, follow=True)
    assert "no other situation" in page.content.decode() and shown(town) == before


@pytest.mark.django_db
def test_only_the_owner_sees_and_changes_them(member_client, town):
    ensure_hooks(town)
    number = town.hooks.first().number
    for name, args in (("hook_list", ()), ("rumour_list", ()), ("hook_detail", (number,))):
        assert member_client.get(url(name, town, *args)).status_code == 404
    for name, args in (("hook_add", ()), ("hooks_redraw", ()), ("hook_change", (number,))):
        assert member_client.post(url(name, town, *args), {"do": "remove"}).status_code == 404
        assert member_client.get(url(name, town, *args)).status_code == 405
    member_client.logout()
    assert member_client.get(url("hook_list", town)).status_code == 302


@pytest.mark.django_db
def test_a_town_without_people_has_no_hooks_yet(owner_client, make_town):
    empty = make_town("Nobodyham", 300, 5, generate=False)
    assert "Generate the people first" in owner_client.get(url("hook_list", empty)).content.decode()
    assert owner_client.post(url("hook_add", empty), follow=True).status_code == 200
    assert not empty.hooks.exists()


@pytest.mark.django_db
def test_a_small_village_has_hooks_too(make_town):
    thorp = make_town("Littleham", 60, 4)
    ensure_hooks(thorp)
    assert thorp.hooks.count() == HOOKS_BY_SIZE["Thorp"]


# --- Export and import ---------------------------------------------------------------

@pytest.mark.django_db
def test_they_travel_with_the_settlement_zip(town, module_owner):
    ensure_hooks(town)
    Hook.objects.filter(pk=town.hooks.first().pk).update(used=True)
    copy, _report = import_settlement(module_owner, read_upload(SimpleUploadedFile("town.zip", settlement_zip(town))))
    assert copy.hook_draws == town.hook_draws == 1
    texts = [[(r["situation"], r["truth"], r["hook"].used, [x["text"] for x in r["rumours"]]) for r in hook_rows(t, t.hooks.all())]
             for t in (town, copy)]
    strip = [re.sub(r'href="[^"]*"', "", str(rows)) for rows in texts]
    assert strip[0] == strip[1]
    assert not HookLink.objects.filter(settlement=copy, lost=True).exists()
    ensure_hooks(copy)  # they are not drawn again
    assert copy.hooks.count() == town.hooks.count()


@pytest.mark.django_db
def test_files_without_or_with_broken_hooks_import(town, module_owner):
    ensure_hooks(town)
    content = read_upload(SimpleUploadedFile("town.zip", settlement_zip(town)))
    row = content["hooks"][0]
    content["hooks"] = [
        {**row, "number": "1", "cast": "not json", "rumours": "[1, {}]"}, {**row, "number": "1"}, {**row, "number": "x"},
        {**row, "number": "2", "kind": "dragon"}, {**row, "number": "3", "cast": '[["seeker", "person", "999999", "A", "A", "", 0], 5]'}]
    copy, _report = import_settlement(module_owner, content)
    assert list(copy.hooks.values_list("number", flat=True)) == [1, 3]
    assert HookLink.objects.get(settlement=copy).lost
    assert len(hook_rows(copy, copy.hooks.all())) == 2
    del content["hooks"]
    copy, _report = import_settlement(module_owner, content)
    assert Settlement.objects.filter(pk=copy.pk).exists() and not copy.hooks.exists()


def test_rumours_are_heard_where_such_a_business_is():
    for draw in range(3):
        town = small_town()
        for hook in draw_hooks(town, 8, draw):
            for rumour in hook["rumours"]:
                if rumour["place"]:
                    shop = town.businesses[hook["cast"][rumour["place"]][1]]
                    assert HEARD[shop["type"]] == rumour["where"]
