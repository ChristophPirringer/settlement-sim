"""The plot hooks of a settlement (engine/hooks.py), stored.

They are drawn the first time the page is opened and stay until the people
are generated again, so a hook does not change while it is being played.
Whom and what a hook names is kept in HookLink rows, which follow their
target like a bookmark does (world/marks.py). The stored text holds tokens
for the names; pages fill in the current ones, linked (HookText).
"""
from collections import namedtuple

from django.db import transaction
from django.db.models import Max, Q
from django.urls import reverse
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _, gettext_lazy

from engine.character_description import _noun, character
from engine.demographics import community_size
from engine.hook_wording import KINDS
from engine.hooks import Town, draw_hooks, tokens
from engine.secrets import draw_secrets, dread

from .character_description import facts
from .marks import LABEL_LENGTH, TRACE_LENGTH, bring_up_to_date, business_mark_key, find, settle
from .models import (
    AgeGroup, Bookmark, Business, Hook, HookLink, MarkKind, Note, Person, Presence, Relationship, Secret, Settlement,
)
from .organizations import rank_key
from .relationships import society
from .secrets import facts_of, store_secrets

GROUPS = {"power": gettext_lazy("Power"), "people": gettext_lazy("People"), "trade": gettext_lazy("Trade"),
          "crime": gettext_lazy("Crime"), "faith": gettext_lazy("Faith"), "place": gettext_lazy("Town and country")}
VERDICTS = {"true": gettext_lazy("true"), "half": gettext_lazy("half true"), "false": gettext_lazy("false")}
KIND_OF = {"person": MarkKind.PERSON, "dead": MarkKind.PERSON, "business": MarkKind.BUSINESS, "place": MarkKind.PLACE}
ROLES = {
    "seeker": gettext_lazy("asks for help"), "culprit": gettext_lazy("behind it"), "rival": gettext_lazy("the other side"),
    "victim": gettext_lazy("concerned"), "suspect": gettext_lazy("accused"), "boss": gettext_lazy("criminal"),
    "witness": gettext_lazy("knows something"), "shop": gettext_lazy("business"), "shop2": gettext_lazy("business"),
    "place": gettext_lazy("place"),
}
HOOKS_MOST = 60  # of one settlement

# A business without a name of its own, in a sentence.
UNNAMED = {
    "aqueducts-and-cisterns": "the waterworks", "courts-of-law": "the court", "fire-wardens": "the fire station",
    "garrisons": "the garrison", "guild-halls": "the guild hall", "harbour-offices": "the harbour office",
    "militia-halls": "the militia hall", "prisons": "the prison", "tax-and-customs-offices": "the tax office",
    "toll-houses": "the toll house", "town-halls-and-chanceries": "the town hall", "watch-houses": "the watch house",
    "gatehouses-and-watchtowers": "the gatehouse", "chapels": "the chapel", "shrines": "the shrine",
    "temples": "the temple", "great-temples": "the great temple", "monasteries": "the monastery",
}

Tie = namedtuple("Tie", "category other")
_Named = namedtuple("_Named", "full_name")


def short_name(name, slug, type_name, deity="", owner=""):
    """A business in a sentence: "The Brass Torch", "the shrine of Pelor",
    "Ulf Stone's business"."""
    if name:
        return name
    if slug in UNNAMED:
        return f"{UNNAMED[slug]} of {deity}" if deity else UNNAMED[slug]
    return f"{owner}'s business" if owner else f"one of the {type_name.lower()}"


# --- Gathering the town --------------------------------------------------------

def _people(settlement):
    """(living adults, the dead) as engine/hooks.Town needs them."""
    people, dead = {}, {}
    rows = Person.records.filter(settlement=settlement, presence__in=[Presence.RESIDENT, Presence.DECEASED]).exclude(
        age_group=AgeGroup.CHILD).order_by("index").values(
        "pk", "index", "given_name", "family_name", "sex", "presence", "race__slug", "race__name", "character_class__slug",
        "character_class__name", "level", "alignment", "profession__name", "profession__category", "wealth_gp",
        "marital_status", "partner__index", "mother__index", "father__index", "household", "district__name",
        "workplace_id", "died_years_ago")
    for row in rows.iterator(chunk_size=2000):
        full = " ".join(filter(None, [row["given_name"], row["family_name"]])) or f"#{row['index'] + 1}"
        entry = {"pk": row["pk"], "index": row["index"], "full": full, "given": row["given_name"],
                 "family": row["family_name"] or full, "male": row["sex"] == "male", "partner": row["partner__index"]}
        if row["presence"] == Presence.DECEASED:
            dead[row["index"]] = {**entry, "years": row["died_years_ago"]}
            continue
        noun = _noun({"race": row["race__slug"], "race_name": row["race__name"], "male": entry["male"],
                      "profession": row["profession__name"], "class": row["character_class__slug"],
                      "class_name": row["character_class__name"]})
        people[row["index"]] = {
            **entry, "noun": "" if noun in ("man", "woman") else noun.removeprefix("human "),
            "category": row["profession__category"] or "",
            "class": row["character_class__slug"] or "", "level": row["level"], "alignment": row["alignment"],
            "wealth": row["wealth_gp"], "marital": row["marital_status"], "mother": row["mother__index"],
            "father": row["father__index"], "household": row["household"], "district": row["district__name"] or "",
            "work": row["workplace_id"], "owns": []}
    return people, dead


def gather(settlement):
    """The settlement as an engine/hooks.Town."""
    from .generation import GENERATION_LIMIT
    from .previews import resource_catalog, settlement_guilds, settlement_resources
    from engine.resources import needs_and_surplus

    people, dead = _people(settlement)
    index_of = {person["pk"]: index for index, person in people.items()}
    guilds = settlement_guilds(settlement)
    businesses, key_of, counts = {}, {}, {}
    for business in settlement.businesses.select_related("business_type", "deity", "district").order_by("pk"):
        key, kind = business_mark_key(business), business.business_type
        key_of[business.pk] = key
        counts[kind.slug] = counts.get(kind.slug, 0) + 1
        guild, office = guilds.get(kind.slug, (None, None))
        deity = business.deity.name if business.deity else ""
        owner = people.get(index_of.get(business.owner_id), {}).get("full", "")
        businesses[key] = {
            "key": key, "type": kind.slug, "group": kind.trade_group, "staff": [], "fortune": business.fortune,
            "name": short_name(business.name, kind.slug, kind.name, deity, owner), "owner": index_of.get(business.owner_id),
            "deity": deity, "district": business.district.name if business.district else "",
            "guild": guild.name if guild else "", "master": index_of.get(office.holder_id) if office else None}
        if business.owner_id in index_of:
            people[index_of[business.owner_id]]["owns"].append(key)
    for index, person in people.items():
        person["work"] = key_of.get(person["work"])
        if person["work"]:
            businesses[person["work"]]["staff"].append(index)
    dead_of = {person["pk"]: index for index, person in dead.items()}
    offices = [{"name": office.role.name, "category": office.role.category, "importance": office.role.importance or 3,
                "holder": index_of.get(office.holder_id), "vacancy": office.vacancy,
                "predecessor": dead_of.get(office.predecessor_id)}
               for office in settlement.offices.select_related("role").order_by("role__slug", "seat")]
    catalog = resource_catalog()
    needs, _surplus = needs_and_surplus(settlement_resources(settlement, catalog), catalog, counts, settlement.population)
    places = []
    if settlement.population <= GENERATION_LIMIT:  # larger cities are drawn in blocks, without open places
        from .townmap import district_rows, ensure_map, open_places

        data = ensure_map(settlement)
        places = [{"key": str(number), "name": place["name"]}
                  for number, place in enumerate(open_places(settlement, data, district_rows(settlement)))]
    minds = _Minds(settlement, people)
    mind, ties = minds.both()
    groups = {}
    for organization in settlement.organizations.select_related("base__business_type").order_by("number"):
        groups[organization.pk] = {"kind": organization.kind, "name": organization.name, "members": {}, "leader": None,
                                   "base": key_of.get(organization.base_id)}
    for pk, group_id, rank in Person.objects.filter(settlement=settlement, organization__isnull=False).order_by(
            "index").values_list("pk", "organization_id", "organization_rank"):
        if pk in index_of and group_id in groups:
            groups[group_id]["members"][index_of[pk]] = rank
    for group in groups.values():
        ranked = sorted(group["members"], key=lambda i: (rank_key(group["members"][i]), -people[i]["level"], i))
        group["leader"] = ranked[0] if ranked else None
    town = Town(settlement.seed, settlement.name, community_size(settlement.population), settlement.tag_set, people,
                dead, businesses, offices, places,
                [{"name": catalog[slug]["name"], "users": list(catalog[slug]["users"])} for slug in needs], mind, ties,
                list(groups.values()), minds.dread)
    town.keep_secrets = minds.keep_secrets
    return town


class _Minds:
    """Character and relationships of the people looked at, as their own page
    shows them (world/character_description.py, world/relationships.py)."""

    def __init__(self, settlement, people):
        self.settlement, self.people = settlement, people
        self.found, self.minds, self.rows = society(settlement), {}, {}
        self.secrets, self.drawn, self.loaded = {}, {}, {}
        self.stored = set(Person.records.filter(settlement=settlement, related=True).values_list("index", flat=True))

    def both(self):
        return self.mind, self.ties

    def ties(self, index):
        if index not in self.rows:
            self.rows[index] = (
                list(Relationship.objects.filter(person_id=self.people[index]["pk"]).order_by("other__index")
                     .values_list("other__index", "category", "source"))
                if index in self.stored else self.found.relationships(index))
        return self.rows[index]

    def dread(self, index):
        """Their deadly secrets (engine/hooks.Town): the stored ones, else
        drawn as their page would draw them."""
        if index not in self.secrets:
            person = self._person(index)
            if person.secrets_made:
                found = [{"severity": row.severity, "text": row.text, "people": row.people or {}}
                         for row in person.secrets.filter(severity=Secret.Severity.DEADLY)]
            else:
                person.settlement = self.settlement
                found = draw_secrets(self.settlement.seed, facts_of(
                    person, [(other, category) for other, category, _source in self.ties(index)]))
                self.drawn[index] = (person, found)
            self.secrets[index] = [{"phrase": dread(secret), "people": secret["people"]}
                                   for secret in found if dread(secret)]
        return self.secrets[index]

    def keep_secrets(self, index):
        """Store the secrets drawn for someone a hook is about."""
        if index in self.drawn:
            person, found = self.drawn.pop(index)
            store_secrets(person, found)

    def _person(self, index):
        if index not in self.loaded:
            self.loaded[index] = Person.records.select_related(
                "race", "character_class", "profession", "partner", "deity", "personality", "settlement",
                "organization").get(pk=self.people[index]["pk"])
        return self.loaded[index]

    def mind(self, index):
        if index not in self.minds:
            person = Person.records.select_related(
                "race", "character_class", "profession", "partner", "deity", "personality", "settlement").get(
                pk=self.people[index]["pk"])
            order = list(Relationship.Category.values)
            ties = [Tie(category, _Named(self.people[other]["full"])) for other, category, _source in sorted(
                self.ties(index), key=lambda row: (order.index(row[1]), row[0])) if other in self.people]
            offices = list(person.offices.select_related("role").order_by("role__name", "seat"))
            self.minds[index] = character(self.settlement.seed, index, person.personality.code if person.personality else "",
                                          facts(person, ties, offices))
        return self.minds[index]


# --- Storing -------------------------------------------------------------------

def _store(settlement, town, drawn, draw):
    number = settlement.hooks.aggregate(most=Max("number"))["most"] or 0
    links, hooks = [], []
    for row in drawn:
        number += 1
        hook = Hook.objects.create(
            settlement=settlement, number=number, draw=draw, kind=row["kind"], title=row["title"][:200],
            situation=row["situation"], truth=row["truth"], clue=row["clue"], stakes=row["stakes"], rumours=row["rumours"])
        hooks.append(hook)
        for role, (kind, key) in row["cast"].items():
            key = str(key + 1) if kind in ("person", "dead") else key
            links.append(HookLink(settlement=settlement, hook=hook, role=role, kind=KIND_OF[kind], key=key))
    targets = find(settlement, {(link.kind, link.key) for link in links})
    for link in links:
        target = targets.get((link.kind, link.key))
        if target is None:
            link.lost = True
            continue
        link.label, link.trace = target.label[:LABEL_LENGTH], target.trace[:TRACE_LENGTH]
        link.short = (town.businesses[link.key]["name"] if link.kind == MarkKind.BUSINESS
                      else _given(town, link.key) if link.kind == MarkKind.PERSON else target.label)[:LABEL_LENGTH]
    HookLink.objects.bulk_create(links)
    return hooks


def _given(town, key):
    index = int(key) - 1
    row = town.people.get(index) or town.dead.get(index) or {}
    return row.get("given") or row.get("full", "")


def ensure_hooks(settlement):
    """Draw the settlement's hooks if that has not been done since its people
    were generated."""
    if settlement.hook_draws or not settlement.people_fingerprint:
        return
    _draw(settlement, None)


def _draw(settlement, count, drop=()):
    """Draw and store `count` more hooks (None: as many as its size gives),
    instead of those with the primary keys `drop`. Returns them."""
    if not settlement.people_fingerprint:
        return []
    draw = settlement.hook_draws
    kept = list(settlement.hooks.exclude(pk__in=drop))
    town = gather(settlement)
    used = {int(key) - 1 for key in HookLink.objects.filter(
        hook__in=kept, kind=MarkKind.PERSON, lost=False).values_list("key", flat=True)}
    if count is None:
        from engine.hooks import HOOKS_BY_SIZE
        count = max(0, HOOKS_BY_SIZE[town.size] - sum(not hook.used for hook in kept))
    drawn = draw_hooks(town, min(count, HOOKS_MOST - len(kept)), draw, used, [hook.kind for hook in kept])
    with transaction.atomic():
        # Two requests at once: only one of them stores its hooks.
        if not Settlement.objects.filter(pk=settlement.pk, hook_draws=draw).update(hook_draws=draw + 1):
            settlement.refresh_from_db(fields=["hook_draws"])
            return []
        settlement.hook_draws = draw + 1
        settlement.hooks.filter(pk__in=drop).delete()
        for row in drawn:
            if row["kind"] == "dark-secret":
                town.keep_secrets(row["cast"]["culprit"][1])
        return _store(settlement, town, drawn, draw)


def add_hook(settlement):
    """One more hook, None if the town has no more situations."""
    return next(iter(_draw(settlement, 1)), None)


def replace_hook(settlement, hook):
    """Another hook instead of this one, None (and the old one stays) if
    there is no other."""
    new = add_hook(settlement)
    if new:
        remove_hook(hook)
    return new


def remove_hook(hook):
    settlement = hook.settlement
    hook.delete()
    settle(settlement, [MarkKind.HOOK])


def kept_hooks(settlement):
    """Those that stay when hooks are drawn anew: used ones, and those with a
    bookmark or note of the owner."""
    marked = {int(key) for model in (Bookmark, Note) for key in model.objects.filter(
        settlement=settlement, kind=MarkKind.HOOK, lost=False).values_list("key", flat=True) if key.isdecimal()}
    return settlement.hooks.filter(Q(used=True) | Q(number__in=marked))


def reset_hooks(settlement):
    """After the people were generated again: forget the hooks except
    kept_hooks; new ones are drawn when the page is opened."""
    settlement.hooks.exclude(pk__in=list(kept_hooks(settlement).values_list("pk", flat=True))).delete()
    Settlement.objects.filter(pk=settlement.pk).update(hook_draws=0)
    settlement.hook_draws = 0


def redraw_hooks(settlement):
    """Others instead of all but kept_hooks."""
    kept = list(kept_hooks(settlement).values_list("pk", flat=True))
    _draw(settlement, None, list(settlement.hooks.exclude(pk__in=kept).values_list("pk", flat=True)))


# --- Showing --------------------------------------------------------------------

def hook_rows(settlement, hooks):
    """The hooks for a page: {"hook", "group", "situation", "truth", "clue",
    "stakes" (safe HTML with links), "rumours": [{"text", "verdict", "label",
    "where", "dc", "plain"}], "cast": [(what they are in it, link)]}."""
    hooks = list(hooks)
    links = list(HookLink.objects.filter(hook__in=hooks).order_by("pk"))
    bring_up_to_date(settlement, {link.kind for link in links})
    links = list(HookLink.objects.filter(hook__in=hooks).order_by("pk"))
    targets = find(settlement, {(link.kind, link.key) for link in links if not link.lost})
    given = dict(Person.records.filter(
        settlement=settlement, index__in=[int(link.key) - 1 for link in links if link.kind == MarkKind.PERSON]).values_list(
        "index", "given_name"))
    by_hook = {}
    for link in links:
        target = None if link.lost else targets.get((link.kind, link.key))
        full = target.label if target and link.kind != MarkKind.BUSINESS else link.label
        short = given.get(int(link.key) - 1) if target and link.kind == MarkKind.PERSON else link.short
        if link.kind == MarkKind.BUSINESS:
            full = short = link.short or link.label
        by_hook.setdefault(link.hook_id, {})[link.role] = {
            "full": full, "given": short or full, "url": target.url if target else "",
            "detail": target.detail if target else ""}
    return [_row(hook, by_hook.get(hook.pk, {})) for hook in hooks]


def _row(hook, cast):
    def name(role, form):
        found = cast.get(role)
        if not found:
            return "?"
        text = found["given" if form.lower() == "given" else "full"]
        return text[:1].upper() + text[1:] if form[:1].isupper() else text

    def linked(role, form):
        found = cast.get(role)
        if found and found["url"]:
            return format_html('<a href="{}">{}</a>', found["url"], name(role, form))
        return escape(name(role, form))

    def html(text):
        return mark_safe(tokens(escape(text), linked))

    rumours = []
    for rumour in hook.rumours:
        place = cast.get(rumour.get("place") or "")
        rumours.append({
            "text": html(rumour["text"]), "plain": tokens(rumour["text"], name), "verdict": rumour["verdict"],
            "label": VERDICTS[rumour["verdict"]], "where": rumour["where"], "dc": rumour["dc"], "place": place})
    kind = KINDS.get(hook.kind)
    people = [(ROLES[role], cast[role]) for role in ROLES if role in cast]
    return {"hook": hook, "group": GROUPS[kind.group] if kind else "", "label": _(kind.label) if kind else "",
            "situation": html(hook.situation), "truth": html(hook.truth), "clue": html(hook.clue),
            "stakes": html(hook.stakes), "rumours": rumours, "cast": people}


def involved_in(settlement, kind, key):
    """The hooks a person or business is part of, for their page."""
    return settlement.hooks.filter(links__in=HookLink.objects.filter(
        settlement=settlement, kind=kind, key=key, lost=False).exclude(role__startswith="rumour")).distinct()


def hook_url(settlement, number):
    return reverse("world:hook_detail", args=[settlement.pk, number])
