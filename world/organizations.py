"""The organized groups of a settlement (engine/organizations.py), stored:
mercenary companies, the city watch, criminal organizations (the owner's
opt-in, Settlement.criminal_groups) and adventuring parties."""
from django.utils.translation import gettext_lazy as _

from engine.demographics import community_size
from engine.organizations import plan

from .models import Organization, Person

RANK_LABELS = {
    "captain": _("Captain"), "lieutenant": _("Lieutenant"), "second": _("Second in command"),
    "paymaster": _("Paymaster"), "scout-captain": _("Captain of scouts"), "chaplain": _("Chaplain"),
    "quartermaster": _("Quartermaster"), "healer": _("Healer"), "sergeant": _("Sergeant"), "mercenary": _("Mercenary"),
    "commander": _("Commander of the watch"), "investigator": _("Investigator"), "watchman": _("Watchman"),
    "boss": _("Boss"), "spymaster": _("Spymaster"), "treasurer": _("Treasurer"), "fence": _("Fence"),
    "enforcer": _("Enforcer"), "member": _("Member"),
    "leader": _("Leader"), "front": _("Front line"), "arcanist": _("Arcanist"), "scout": _("Scout"),
}
# The order ranks are listed in: as engine.organizations.RANKS, then the members.
RANK_ORDER = ["captain", "commander", "boss", "leader", "lieutenant", "second", "spymaster", "paymaster", "treasurer",
              "scout-captain", "chaplain", "quartermaster", "healer", "investigator", "fence", "sergeant", "enforcer",
              "front", "arcanist", "scout", "mercenary", "watchman", "member"]


def rank_label(rank):
    return RANK_LABELS.get(rank, rank.replace("-", " ").capitalize() if rank else "")


def rank_key(rank):
    return RANK_ORDER.index(rank) if rank in RANK_ORDER else len(RANK_ORDER)


def store(settlement, people, businesses, saved, stored):
    """Plans the groups and stores them. people and businesses as
    engine.organizations.plan takes them; saved: {index: person id};
    stored: {business key: Business}."""
    groups = plan(settlement.seed, community_size(settlement.population), settlement.name, people, businesses,
                  settlement.criminal_groups)
    for number, group in enumerate(groups, 1):
        base = stored.get(group["base"]) if group["base"] else None
        organization = Organization.objects.create(settlement=settlement, number=number, kind=group["kind"],
                                                   name=group["name"][:120], base=base)
        by_rank = {}
        for index, rank in group["members"].items():
            by_rank.setdefault(rank, []).append(saved[index])
        for rank, ids in by_rank.items():
            Person.records.filter(pk__in=ids).update(organization=organization, organization_rank=rank)
    return len(groups)


def members(organization):
    """Its members, highest rank first, then by level."""
    rows = list(organization.members.select_related("character_class", "race", "profession"))
    return sorted(rows, key=lambda p: (rank_key(p.organization_rank), -p.level, p.index))


def leader(organization, rows=None):
    rows = members(organization) if rows is None else rows
    return rows[0] if rows else None


def sign_of(organization):
    """The group's sign (engine/org_arms.py): a company's banner, a party's
    badge, the criminals' chalk mark; None for the watch, which bears the
    town's arms. A party's badge follows what its members do (their ranks)."""
    from engine.org_arms import design

    roles = ()
    if organization.kind == Organization.Kind.ADVENTURERS:
        roles = sorted(organization.members.values_list("organization_rank", flat=True))
    return design(organization.settlement.seed, organization.number, organization.kind, organization.name, roles)
