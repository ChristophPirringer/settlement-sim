"""Calculations shared by the settlement detail page and the generator."""
from engine.businesses import business_count
from engine.demographics import community_size, devout_population, size_minimum
from engine.faiths import distribute_faiths, racial_patrons
from engine.classes import class_expectations, highest_level
from engine.noise import NOISE, jitter_weights
from engine.presence import distribute
from engine.quotas import seeded_quotas
from engine.race_buildings import stage_at
from engine.races import noisy_dominant_share, race_weights
from engine.resources import business_factors, draw_resources, needs_and_surplus
from engine.rng import make_rng
from rules.models import BusinessType, CharacterClass, ClassType, Deity, Guild, Race, Resource
from rules.weighting import business_multipliers, class_weights, deity_weights, race_base_weights


def race_counts(settlement):
    """How many inhabitants of each race the settlement has.

    Returns (counts, dominant_slugs). counts is a dict of race slug -> number,
    adding up to the population; it is empty if no dominant race is chosen.

    The seed varies the result in three ways: the combined share of the
    dominant race(s) around the slider's value, the split between several
    dominant races, and the minority races against each other.
    """
    dominant_slugs = [race.slug for race in settlement.dominant_races.filter(is_active=True)]
    if not dominant_slugs:
        return {}, []

    seed = settlement.seed
    homogeneity = settlement.effective_parameters["homogeneity"]

    share = noisy_dominant_share(seed, homogeneity, NOISE["dominant_share"])
    split = jitter_weights(
        seed, "dominant-split", {slug: 1.0 for slug in dominant_slugs}, NOISE["dominant_split"]
    )
    weights = race_weights(
        homogeneity, dominant_slugs, race_base_weights(), share=share, split=split
    )
    weights = jitter_weights(
        seed, "races", weights, NOISE["races"], skip=dominant_slugs, keep_total=True,
    )
    counts = distribute(seed, "races", settlement.population, weights, always=dominant_slugs)
    return counts, dominant_slugs


def highest_levels(settlement):
    """The highest level of each active class in this settlement (DMG: the
    class's dice plus the community modifier). 0 or less: no members."""
    return {
        slug: highest_level(settlement.seed, slug, dice, settlement.size_class)
        for slug, dice in CharacterClass.objects.filter(is_active=True).exclude(
            class_type=ClassType.PRESTIGE).values_list(
            "slug", "highest_level_dice")
    }


def class_counts(settlement):
    """How many inhabitants of each class the settlement has, exactly.

    The settlement page and the generator both use this, so they always agree.
    Returns an empty dict if no class is available. Zero counts are included.
    A class whose highest level is 0 or less (DMG) has no members here.
    """
    base = class_weights(settlement.effective_parameters, settlement.tag_set)
    tops = highest_levels(settlement)
    base = {slug: weight if tops.get(slug, 1) > 0 else 0 for slug, weight in base.items()}
    if not any(weight > 0 for weight in base.values()):
        return {}

    # The most common class is not varied: after the other classes are, it
    # simply takes up whatever is left.
    commonest = max(base, key=lambda slug: (base[slug], slug))
    weights = jitter_weights(
        settlement.seed, "classes", base, NOISE["classes"], skip=[commonest]
    )

    sizes, _ = race_counts(settlement)
    if sizes:
        affinities = {
            race.slug: race.class_affinity
            for race in Race.objects.filter(slug__in=list(sizes))
        }
    else:
        # Settlements without a dominant race: nobody has a race preference.
        sizes, affinities = {None: settlement.population}, {}

    expected = class_expectations(sizes, weights, affinities)
    return seeded_quotas(settlement.seed, ("classes",), expected, settlement.population)


def resource_catalog():
    """The active resources as engine/resources.py expects them: {slug: {...}}."""
    return {
        r.slug: {"name": r.name, "category": r.category, "rarity": r.rarity, "terrains": r.terrains,
                 "climates": r.climates, "producers": r.producers, "users": r.users, "goods": r.goods,
                 "staple": r.staple}
        for r in Resource.objects.filter(is_active=True)
    }


def settlement_resources(settlement, catalog=None):
    """The settlement's local resources: {slug: abundance} (1 local, 2
    plentiful, 3 abundant). Those picked by hand, then drawn ones by size,
    terrain and climate (engine/resources.py)."""
    if catalog is None:
        catalog = resource_catalog()
    chosen = list(settlement.chosen_resources.values_list("slug", flat=True)) if settlement.pk else []
    return draw_resources(make_rng(settlement.seed, "resources"), catalog,
                          community_size(settlement.population), settlement.tag_set,
                          chosen, settlement.resources_only)


def settlement_multipliers(settlement):
    """Business multipliers from the weight rules and the local resources."""
    multipliers = business_multipliers(settlement.effective_parameters, settlement.tag_set)
    catalog = resource_catalog()
    factors = business_factors(settlement_resources(settlement, catalog), catalog)
    return {slug: value * factors.get(slug, 1.0) for slug, value in multipliers.items()}


def resource_summary(settlement, business_counts):
    """What the settlement page shows: its resources, a top 10 of needs, and
    what it is known for.

    business_counts: {business slug: count}. Returns a dict with "local"
    [(resource, abundance)], "needs" [resource] and "known_for" [resource];
    resources are rules.Resource rows with "suitable" set."""
    from engine.resources import known_for, suitable

    catalog = resource_catalog()
    local = settlement_resources(settlement, catalog)
    needs, _surplus = needs_and_surplus(local, catalog, business_counts, settlement.population)
    rows = {r.slug: r for r in Resource.objects.filter(slug__in=set(local) | set(needs))}
    tags = settlement.tag_set
    for slug, row in rows.items():
        row.suitable = suitable(catalog[slug], tags)
    order = sorted(local, key=lambda slug: (-local[slug], rows[slug].name))
    return {
        "local": [(rows[slug], local[slug]) for slug in order],
        "needs": [rows[slug] for slug in needs],
        "known_for": [rows[slug] for slug in known_for(local, catalog)],
    }


def race_stages(settlement):
    """{type slug: (number, stage)}: the buildings of the peoples here, one
    per active type of a dominant race (engine/race_buildings.py)."""
    types = BusinessType.objects.filter(
        is_active=True, race__is_active=True, race__in=settlement.dominant_races.all()).values_list("slug", "stages")
    size, tags = settlement.size_class, settlement.tag_set
    found = {slug: stage_at(stages or [], size, tags) for slug, stages in types}
    return {slug: (number, stage) for slug, (number, stage) in found.items() if stage}


def business_rows(settlement):
    """How many businesses of each kind the settlement supports, one of each
    building of a dominant race included.

    Returns (rows, ruled_out): rows are sorted by count, biggest first, and
    leave out kinds with a count of zero; ruled_out is the number of kinds
    that a requires/forbids rule excludes entirely.
    """
    multipliers = settlement_multipliers(settlement)

    rows = []
    peoples = race_stages(settlement)
    for business in BusinessType.objects.filter(is_active=True, holy_site=False):
        if business.race_id:
            if business.slug in peoples:
                rows.append({"slug": business.slug, "name": business.name, "count": 1, "basic": False})
            continue
        count = business_count(
            settlement.seed,
            business.slug,
            settlement.population,
            business.support_value,
            multipliers[business.slug],
            size_minimum(business.basic_from) if business.basic_from else None,
        )
        if count:
            rows.append({
                "slug": business.slug,
                "name": business.name,
                "count": count,
                # A settlement basic that this settlement is big enough for.
                "basic": bool(business.basic_from)
                and settlement.population >= size_minimum(business.basic_from),
            })

    rows.sort(key=lambda row: (-row["count"], row["name"]))
    ruled_out = sum(1 for multiplier in multipliers.values() if multiplier == 0)
    return rows, ruled_out

def faith_counts(settlement):
    """The settlement's faiths: how many inhabitants follow each deity.

    Only some inhabitants follow one (the religiosity slider). A settlement
    has a handful of established faiths (engine/faiths.py), chosen by weight,
    and everyone who is devout follows one of them. The weights depend on the
    deity's rank, the weight rules, how common its tied races are here, and a
    little seeded noise. Every sizeable race (and every dominant race) has its
    racial patron among the established faiths.

    Returns a dict: counts (deity slug -> followers, zero counts included),
    devout, patrons, possible (deities with a weight above 0) and weights.
    """
    parameters = settlement.effective_parameters
    population = settlement.population
    counts, dominant_slugs = race_counts(settlement)
    # None means "races unknown": deity race affinity is then ignored.
    race_shares = {slug: count / population for slug, count in counts.items()} if counts else None

    weights = jitter_weights(
        settlement.seed, "faiths",
        deity_weights(parameters, settlement.tag_set, race_shares), NOISE["faiths"],
    )
    possible = [slug for slug, weight in weights.items() if weight > 0]
    devout = devout_population(population, parameters["religiosity"]) if possible else 0

    affinities = dict(Deity.objects.filter(is_active=True).values_list("slug", "racial_affinity"))
    patrons = (
        racial_patrons(race_shares, affinities, weights, always=dominant_slugs)
        if race_shares else []
    )
    followers = (
        distribute_faiths(settlement.seed, "deities", devout, weights, patrons=patrons)
        if devout else {}
    )
    return {"counts": followers, "devout": devout, "patrons": patrons,
            "possible": possible, "weights": weights}


# A faith needs at least this share of a holy site's support value in
# followers for one (shrines and other basics excepted): no great temple by
# a lucky roll for a few hundred followers.
HOLY_SITE_MINIMUM = 0.5


def holy_site_rows(settlement, followers=None):
    """The holy sites (shrines, temples, ...) of each faith.

    Like businesses, but counted per faith, with its followers in place of
    the population: a faith with 1,500 followers supports one temple (SV
    1500). A holy site type that is a basic from some community size gives
    every faith of a settlement that big at least one. Other holy sites need
    at least HOLY_SITE_MINIMUM of their support value in followers.

    followers: dict of deity slug -> followers (default: faith_counts).
    Returns rows sorted by type and deity: slug, name, deity, deity_name, count.
    """
    if followers is None:
        followers = faith_counts(settlement)["counts"]
    multipliers = settlement_multipliers(settlement)
    deity_names = dict(Deity.objects.values_list("slug", "name"))

    rows = []
    for site in BusinessType.objects.filter(is_active=True, holy_site=True):
        basic = bool(site.basic_from) and settlement.population >= size_minimum(site.basic_from)
        for deity, count in sorted(followers.items()):
            if count <= 0 or (not basic and count < site.support_value * HOLY_SITE_MINIMUM):
                continue
            sites = business_count(
                settlement.seed, f"{site.slug}:{deity}", count, site.support_value,
                multipliers[site.slug], 1 if basic else None,
            )
            if sites:
                rows.append({"slug": site.slug, "name": site.name, "deity": deity,
                             "deity_name": deity_names[deity], "count": sites,
                             "support_value": site.support_value})
    rows.sort(key=lambda row: (row["support_value"], row["name"], row["deity_name"]))
    return rows


def settlement_guilds(settlement):
    """The guilds of a generated settlement, from its stored businesses
    (engine/guilds.py): {business type slug: (rules.Guild, its Guildmaster
    office or None)}."""
    from collections import Counter

    from engine.guilds import active_guilds, guild_of_types

    entries = {g.slug: g for g in Guild.objects.filter(is_active=True).order_by("slug")}
    catalog = {slug: {"businesses": g.businesses, "minimum": g.minimum} for slug, g in entries.items()}
    counts = Counter(settlement.businesses.values_list("business_type__slug", flat=True))
    active = active_guilds(catalog, counts, community_size(settlement.population))
    offices = {office.guild_id: office for office in
               settlement.offices.filter(guild__isnull=False).select_related("holder")}
    return {type_slug: (entries[slug], offices.get(entries[slug].pk))
            for type_slug, slug in guild_of_types(catalog, active).items()}
