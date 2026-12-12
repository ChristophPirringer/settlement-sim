"""Guilds: which of a settlement's trades have one, and who is its master.

Pure maths with seeded randomness; no Django. The catalogue is rules.Guild
(rules/data/srd/guilds.json): {slug: {"businesses": [type slugs], "minimum":
n, "skill": "Craft (...)"}}. All numbers are project decisions.

- A guild forms in a settlement of at least MIN_SIZE once it has `minimum`
  businesses of the guild's types between them. Every business of those
  types then belongs to it.
- Its master is one of the owners of those businesses, drawn among the best
  few by level, age (elders are preferred) and how well their business does.
  Nobody masters two guilds. The master holds the guild's skill as a second
  profession skill.
"""
import re

from engine.demographics import COMMUNITY_SIZE_NAMES

MIN_SIZE = "Small town"
SHORTLIST = 4
AGE = {"adult": 0.6, "middle": 1.5, "old": 1.8, "venerable": 1.0}
FORTUNE_STEP = 0.2                 # a thriving owner (+2) counts x1.4
SKILL_FORMAT = re.compile(r"^(Craft|Profession) \([^()]+\)$")


def active_guilds(guilds, business_counts, size):
    """The slugs of the guilds this settlement has, in catalogue order.

    business_counts: {business type slug: number}; size: the size name."""
    if COMMUNITY_SIZE_NAMES.index(size) < COMMUNITY_SIZE_NAMES.index(MIN_SIZE):
        return []
    return [slug for slug, guild in guilds.items()
            if sum(business_counts.get(t, 0) for t in guild["businesses"]) >= guild["minimum"]]


def guild_of_types(guilds, active):
    """{business type slug: guild slug} for the active guilds."""
    return {t: slug for slug in active for t in guilds[slug]["businesses"]}


def choose_masters(rng, guilds, active, owned, candidates):
    """{guild slug: owner index or None (no owner to choose from)}.

    owned:      {guild slug: [(owner index, fortune)]}, one per business;
    candidates: {index: {"level", "age_group"}}."""
    masters, taken = {}, set()
    for slug in active:
        scores = {}
        for index, fortune in owned.get(slug, ()):
            if index in taken:
                continue
            person = candidates[index]
            score = (1 + person["level"]) ** 1.3 * AGE.get(person["age_group"], 1.0) \
                * (1 + FORTUNE_STEP * fortune)
            scores[index] = max(scores.get(index, 0), score)
        ranked = sorted(scores, key=lambda i: (-scores[i], i))[:SHORTLIST]
        if not ranked:
            masters[slug] = None
            continue
        master = rng.choices(ranked, [scores[i] for i in ranked])[0]
        masters[slug] = master
        taken.add(master)
    return masters


def with_guild_skill(skills, guild_skill):
    """A profession's skills with the guild's skill as the second one."""
    skills = list(skills)
    if guild_skill in skills:
        return skills
    return skills[:1] + [guild_skill] + skills[1:]


def validate_guild(guild, business_slugs=None):
    """Raise ValueError if a guild entry is malformed."""
    types = guild.get("businesses")
    if not isinstance(types, list) or not types or not all(isinstance(t, str) for t in types):
        raise ValueError("businesses must be a list of business type slugs")
    if business_slugs is not None and set(types) - business_slugs:
        raise ValueError(f"unknown business type(s) {sorted(set(types) - business_slugs)}")
    if not SKILL_FORMAT.match(guild.get("skill") or ""):
        raise ValueError('skill must look like "Craft (blacksmithing)" or "Profession (merchant)"')
