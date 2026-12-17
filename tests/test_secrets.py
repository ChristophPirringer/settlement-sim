"""Secrets of the inhabitants (engine/secrets.py, world/secrets.py,
world/secret_views.py) and the hooks they feed."""
import re
from collections import Counter

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from engine.hook_wording import KINDS
from engine.secrets import (
    CONTRARY, PEOPLE, SEVERITIES, TABLES, _fill, _words, draw_secrets, dread, one_more,
)
from world.hooks import ensure_hooks
from world.models import AgeGroup, Hook, HookLink, Person, Secret
from world.secrets import facts_of
from world.transfer import import_settlement, read_upload, settlement_zip

CLASSES = ("commoner", "expert", "wizard", "cleric", "rogue", "fighter", "paladin", "aristocrat", "bard", "monk")
CATEGORIES = ("craft", "trade", "service", "healing", "farming", "labour", "learned", "magical", "martial",
              "criminal", "religious", "civic", "wilderness")
GROUPS = (None, {"kind": "criminals", "rank": "boss", "name": "The Black Hand"},
          {"kind": "watch", "rank": "watchman", "name": "The Watch"},
          {"kind": "mercenaries", "rank": "captain", "name": "The Iron Company"},
          {"kind": "adventurers", "rank": "front", "name": "The Lanterns"})


def facts(i, offices=False, alignment=None):
    return {
        "index": i, "male": i % 2 == 0, "alignment": alignment or ("LG", "N", "CE", "NE", "CG")[i % 5],
        "class": CLASSES[i % len(CLASSES)], "race": ("human", "dwarf", "elf", "half-orc")[i % 4],
        "category": CATEGORIES[i % len(CATEGORIES)], "wealth": (10, 200, 3000)[i % 3],
        "marital": ("married", "single", "widowed", "courting")[i % 4], "partner": 1000 + i if i % 4 in (0, 3) else None,
        "partner_male": i % 2 == 1, "children": [2000 + i] if i % 3 == 0 else [],
        "ties": [(3000 + i, "close"), (4000 + i, "hostile"), (5000 + i, "amicable")] if i % 2 else [],
        "offices": [{"name": "Mayor", "category": "government"}] if offices else [],
        "group": GROUPS[i % len(GROUPS)], "deity": "Pelor" if i % 3 else "", "owner": i % 7 == 0, "town": "Testford",
    }


# --- The engine ----------------------------------------------------------------------

def test_most_adults_have_two_or_three_and_office_holders_three_to_five():
    plain = Counter(len(draw_secrets(5, facts(i))) for i in range(600))
    assert plain[2] + plain[3] > 0.7 * 600 and max(plain) <= 4
    holders = [draw_secrets(5, facts(i, offices=True)) for i in range(300)]
    assert {len(found) for found in holders} <= {3, 4, 5}
    assert all(any(secret["severity"] != "embarrassing" for secret in found) for found in holders)


def test_serious_secrets_are_rarer_and_follow_alignment():
    def severities(alignment):
        return Counter(s["severity"] for i in range(400) for s in draw_secrets(9, facts(i, alignment=alignment)))
    neutral, evil, good = severities("N"), severities("CE"), severities("LG")
    assert neutral["embarrassing"] > neutral["ruinous"] > neutral["deadly"] > 0
    assert evil["deadly"] / sum(evil.values()) > 2 * good["deadly"] / sum(good.values())


def test_the_same_person_has_the_same_secrets_and_another_draw_others():
    assert draw_secrets(3, facts(7)) == draw_secrets(3, facts(7))
    assert any(draw_secrets(3, facts(i)) != draw_secrets(3, facts(i), draw=1) for i in range(10))
    have = [s["text"] for s in draw_secrets(3, facts(7))]
    more = one_more(3, facts(7), 1, have)
    assert more and more["text"] not in have


def test_some_are_against_the_grain():
    found = [s for i in range(700) for s in draw_secrets(11, facts(i))]
    contrary = [s for s in found if s["contrary"]]
    assert 0.03 * 700 < len(contrary) < 0.3 * 700


def test_every_entry_fills_in_and_names_only_known_people():
    words = _words(facts(1))
    for table in (TABLES, CONTRARY):
        for key, entries in table.items():
            for entry in entries:
                text = _fill(entry.text, words)
                assert "{" not in text and text.endswith("."), (key, entry.text)
                assert set(re.findall(r"\[\[(\w+)\|", text)) <= set(PEOPLE), entry.text
                assert entry.severity in SEVERITIES
                if entry.severity == "deadly":
                    assert dread({"severity": "deadly", "text": text}), entry.text


def test_the_people_named_are_the_persons_own():
    for i in range(200):
        f = facts(i)
        allowed = {f["partner"], *f["children"], *(other for other, _c in f["ties"])}
        for secret in draw_secrets(1, f):
            assert set(secret["people"].values()) <= allowed
            for role in re.findall(r"\[\[(\w+)\|", secret["text"] + secret["knows"]):
                assert role in secret["people"]


def test_deadly_ones_become_a_phrase_for_hooks():
    assert dread({"severity": "deadly", "text": "She poisoned a rival years ago."}) == "poisoned a rival years ago"
    assert dread({"severity": "ruinous", "text": "She poisoned a rival years ago."}) is None
    assert "dark-secret" in KINDS


# --- Stored ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def town(make_town):
    return make_town("Secretby", 400, 33, parameters={})


@pytest.fixture
def owner_client(client, module_owner):
    client.force_login(module_owner)
    return client


def page(client, town, person):
    return client.get(reverse("world:person_detail", args=[town.pk, person.number]))


@pytest.mark.django_db
def test_they_are_drawn_when_the_page_is_first_opened(owner_client, town):
    person = Person.objects.filter(settlement=town, secrets_made=False).exclude(age_group=AgeGroup.CHILD).first()
    assert not person.secrets.exists()
    response = page(owner_client, town, person)
    assert response.status_code == 200 and b'id="secrets"' in response.content
    person.refresh_from_db()
    rows = list(person.secrets.all())
    assert person.secrets_made and 1 <= len(rows) <= 5
    page(owner_client, town, person)
    assert list(person.secrets.values_list("text", flat=True)) == [row.text for row in rows]
    # Not on the sheet: the PDF does not know them.
    assert rows[0].text.encode() not in owner_client.get(
        reverse("world:person_sheet_pdf", args=[town.pk, person.number])).content


@pytest.mark.django_db
def test_the_people_named_are_links(owner_client, town):
    for person in Person.objects.filter(settlement=town).order_by("index")[:80]:
        page(owner_client, town, person)
    secret = Secret.objects.filter(person__settlement=town, text__contains="[[").first()
    assert secret is not None
    content = page(owner_client, town, secret.person).content.decode()
    assert "[[" not in content
    other = Person.records.get(settlement=town, index=next(iter(secret.people.values())))
    assert reverse("world:person_detail", args=[town.pk, other.number]) in content


@pytest.mark.django_db
def test_children_have_none(owner_client, town):
    child = Person.records.filter(settlement=town, age_group=AgeGroup.CHILD).first()
    response = page(owner_client, town, child)
    assert response.status_code == 200 and b'id="secrets"' not in response.content
    assert not Secret.objects.filter(person=child).exists()


@pytest.mark.django_db
def test_edit_remove_add_and_draw_again(owner_client, town):
    person = Person.objects.filter(settlement=town).order_by("index")[5]
    page(owner_client, town, person)
    first = person.secrets.first()
    url = reverse("world:secret_edit", args=[town.pk, person.number, first.number])
    assert owner_client.get(url).status_code == 200
    owner_client.post(url, {"severity": "deadly", "text": "He sank a boat.", "knows": "", "consequence": ""})
    first.refresh_from_db()
    assert (first.severity, first.text) == ("deadly", "He sank a boat.")
    count = person.secrets.count()
    owner_client.post(reverse("world:secret_add", args=[town.pk, person.number]))
    assert person.secrets.count() == count + 1
    owner_client.post(reverse("world:secret_delete", args=[town.pk, person.number, first.number]))
    assert not person.secrets.filter(pk=first.pk).exists()
    owner_client.post(reverse("world:secrets_redraw", args=[town.pk, person.number]))
    assert person.secrets.exists() and not person.secrets.filter(text="He sank a boat.").exists()


@pytest.mark.django_db
def test_an_edit_keeps_the_names_as_links(owner_client, town):
    for person in Person.objects.filter(settlement=town).order_by("index")[:80]:
        page(owner_client, town, person)
    secret = Secret.objects.filter(person__settlement=town, text__contains="[[").first()
    url = reverse("world:secret_edit", args=[town.pk, secret.person.number, secret.number])
    text = owner_client.get(url).context["form"].initial["text"]
    assert "[[" not in text
    owner_client.post(url, {"severity": secret.severity, "text": text + " Still.", "knows": "", "consequence": ""})
    secret.refresh_from_db()
    assert "[[" in secret.text and secret.text.endswith(" Still.")


@pytest.mark.django_db
def test_only_the_owner_sees_and_changes_them(member_client, town):
    person = Person.objects.filter(settlement=town).first()
    assert member_client.post(reverse("world:secrets_redraw", args=[town.pk, person.number])).status_code == 404


@pytest.mark.django_db
def test_the_page_draws_what_the_hooks_would(town):
    from world.relationships import ensure_relationships

    person = Person.objects.filter(settlement=town, secrets_made=False).order_by("-index").first()
    person.settlement = town
    ensure_relationships(person)
    drawn = draw_secrets(town.seed, facts_of(person))
    from world.secrets import ensure_secrets
    ensure_secrets(person)
    assert [s["text"] for s in drawn] == list(person.secrets.values_list("text", flat=True))


@pytest.mark.django_db
def test_deadly_secrets_feed_hooks_and_are_kept(town):
    ensure_hooks(town)
    hooks = list(Hook.objects.filter(settlement=town, kind="dark-secret"))
    while not hooks and town.hook_draws < 8:
        from world.hooks import redraw_hooks
        redraw_hooks(town)
        hooks = list(Hook.objects.filter(settlement=town, kind="dark-secret"))
    assert hooks, "no dark-secret hook in several draws"
    hook = hooks[0]
    culprit = HookLink.objects.get(hook=hook, role="culprit")
    person = Person.objects.get(settlement=town, index=int(culprit.key) - 1)
    assert person.secrets_made and person.secrets.filter(severity="deadly").exists()
    assert any(rumour["verdict"] == "true" for rumour in hook.rumours)


@pytest.mark.django_db
def test_they_travel_with_the_settlement_zip(owner_client, town, module_owner):
    person = Person.objects.filter(settlement=town).order_by("index")[9]
    page(owner_client, town, person)
    secret = person.secrets.first()
    secret.text = "She keeps a ledger of the gang."
    secret.save()
    copy, _report = import_settlement(module_owner, read_upload(SimpleUploadedFile("town.zip", settlement_zip(town))))
    twin = Person.objects.get(settlement=copy, index=person.index)
    assert twin.secrets_made and twin.secrets.filter(text="She keeps a ledger of the gang.").exists()
    untouched = Person.objects.filter(settlement=town, secrets_made=False).first()
    assert not Person.objects.get(settlement=copy, index=untouched.index).secrets_made
