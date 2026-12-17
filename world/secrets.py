"""Secrets of the inhabitants, stored (engine/secrets.py).

A living adult inhabitant's secrets are drawn the first time their page is
opened (ensure_secrets, from views.person_detail) and stored, so the owner
can change them. They follow only from stored facts. The deadly ones can
become a hook (world/hooks.py): for someone whose secrets are not drawn yet,
the hooks work them out the same way and store them with the hook.
"""
import re

from django.db import transaction
from django.db.models import Max, Q
from django.urls import reverse
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

from engine.secrets import draw_secrets, one_more

from .models import AgeGroup, Person, Presence, Relationship, Secret

TOKEN = re.compile(r"\[\[(\w+)\|(\w+)\]\]")


def can_have_secrets(person):
    return person.is_resident and person.age_group != AgeGroup.CHILD


def facts_of(person, ties=None):
    """The person as engine/secrets.py needs them. ties: [(index,
    category)], else their stored relationships."""
    if ties is None:
        ties = list(Relationship.objects.filter(person=person).values_list("other__index", "category"))
    partner = person.partner if person.partner_id else None
    children = list(Person.records.filter(Q(mother=person) | Q(father=person), presence__in=[
        Presence.RESIDENT, Presence.CHILD]).order_by("index").values_list("index", flat=True))
    group = None
    if person.organization_id:
        organization = person.organization
        group = {"kind": organization.kind, "rank": person.organization_rank or "", "name": organization.name}
    return {
        "index": person.index, "male": person.sex == "male", "alignment": person.alignment or "N",
        "class": person.character_class.slug if person.character_class_id else "",
        "race": person.race.slug, "category": person.profession.category if person.profession_id else "",
        "wealth": person.wealth_gp or 0, "marital": person.marital_status or "",
        "partner": partner.index if partner and partner.is_resident else None,
        "partner_male": bool(partner and partner.sex == "male"), "children": children,
        "ties": sorted((index, category) for index, category in ties),
        "offices": [{"name": office.role.name, "category": office.role.category}
                    for office in person.offices.select_related("role").order_by("role__name", "seat")],
        "group": group, "deity": person.deity.name if person.deity_id else "",
        "owner": person.owned_businesses.exists(), "town": person.settlement.name,
    }


def ensure_secrets(person, facts=None):
    """Draw and store the person's secrets if that has not been done.
    Returns True if it drew them."""
    if person.secrets_made or not can_have_secrets(person):
        return False
    store_secrets(person, draw_secrets(person.settlement.seed, facts or facts_of(person)))
    return True


def store_secrets(person, drawn, draw=0):
    """Store drawn secrets instead of the person's old ones."""
    with transaction.atomic():
        # Two requests at once: only one of them stores.
        if not person.secrets_made and not Person.records.filter(pk=person.pk, secrets_made=False).update(
                secrets_made=True):
            person.secrets_made = True
            return
        Person.records.filter(pk=person.pk).update(secrets_made=True)
        person.secrets_made = True
        person.secrets.all().delete()
        Secret.objects.bulk_create([Secret(person=person, number=number, draw=draw, **_fields(secret))
                                    for number, secret in enumerate(drawn, 1)])


def _fields(secret):
    return {key: secret[key] for key in ("severity", "text", "knows", "consequence", "contrary", "people")}


def redraw_secrets(person):
    """Draw all of the person's secrets again, others than before."""
    draw = (person.secrets.aggregate(most=Max("draw"))["most"] or 0) + 1
    person.secrets_made = True
    store_secrets(person, draw_secrets(person.settlement.seed, facts_of(person), draw), draw)


def add_secret(person):
    """One more secret; None if there is nothing left to draw."""
    rows = list(person.secrets.all())
    draw = (max((row.draw for row in rows), default=0)) + 1 + len(rows)
    secret = one_more(person.settlement.seed, facts_of(person), draw, [row.text for row in rows])
    if secret is None:
        return None
    number = max((row.number for row in rows), default=0) + 1
    return Secret.objects.create(person=person, number=number, draw=draw, **_fields(secret))


def _names(settlement, secrets):
    indexes = {index for secret in secrets for index in (secret.people or {}).values()}
    return {p.index: p for p in Person.records.filter(settlement=settlement, index__in=indexes).only(
        "index", "given_name", "family_name")}


def render(text, people, names, settlement, link=True):
    """The text with names for its tokens: links, or plain (link=False)."""
    out, last = [], 0
    for match in TOKEN.finditer(text):
        out.append(escape(text[last:match.start()]))
        person = names.get(people.get(match.group(1)))
        if person is None:
            name = "someone"
            out.append(name)
        else:
            name = (person.given_name if match.group(2) == "given" else person.full_name) or f"#{person.number}"
            out.append(format_html('<a href="{}">{}</a>', reverse(
                "world:person_detail", args=[settlement.pk, person.number]), name) if link else escape(name))
        last = match.end()
    out.append(escape(text[last:]))
    return mark_safe("".join(out))


def plain(text, people, names):
    """The text with full names for its tokens, for the edit form."""
    def name(match):
        person = names.get(people.get(match.group(1)))
        return person.full_name if person else "someone"
    return TOKEN.sub(name, text)


def tokens_back(text, people, names):
    """An edited text with the full names of its people as tokens again."""
    for role, index in sorted((people or {}).items(), key=lambda item: -len(
            names[item[1]].full_name if item[1] in names else "")):
        person = names.get(index)
        if person and person.full_name:
            text = text.replace(person.full_name, f"[[{role}|full]]")
    return text


def secret_rows(person):
    """The person's secrets for their page."""
    rows = list(person.secrets.all())
    names = _names(person.settlement, rows)
    for row in rows:
        people = row.people or {}
        row.html = render(row.text, people, names, person.settlement)
        row.knows_html = render(row.knows, people, names, person.settlement)
        row.consequence_html = render(row.consequence, people, names, person.settlement)
    return rows


def edit_values(secret):
    """The secret's texts with names, for the edit form."""
    names = _names(secret.person.settlement, [secret])
    people = secret.people or {}
    return {"severity": secret.severity, "text": plain(secret.text, people, names),
            "knows": plain(secret.knows, people, names), "consequence": plain(secret.consequence, people, names)}


def save_edit(secret, data):
    names = _names(secret.person.settlement, [secret])
    people = secret.people or {}
    secret.severity = data["severity"]
    for key in ("text", "knows", "consequence"):
        setattr(secret, key, tokens_back(data[key], people, names))
    secret.save()
