"""Compute class, deity, race and business weights for a settlement.

This is the bridge between the database (rows with weight rules) and the
pure-Python engine (effective_weight). The generator calls these to decide
which classes, deities and businesses appear.
"""
from engine.affinity import affinity_multiplier
from engine.weights import effective_weight

from .models import BusinessType, CharacterClass, ClassType, Deity, Race


def _weights(candidates, parameters, tags, default_base=100):
    """Return {slug: weight}, applying each candidate's rules.

    Candidates without a base_weight field start from default_base.
    """
    return {
        c.slug: effective_weight(
            getattr(c, "base_weight", default_base),
            [rule.to_engine_rule() for rule in c.weight_rules.all()],
            parameters,
            tags,
        )
        for c in candidates
    }


def class_weights(parameters, tags):
    """How likely each active class is in a settlement with these inputs.

    parameters: dict of slider values (use engine.parameters.with_defaults)
    tags:       set of settlement tags
    """
    # Prestige classes are not chosen here: people enter them later in their
    # career (world/generation.py, class paths).
    classes = CharacterClass.objects.filter(class_type__isnull=False, is_active=True).exclude(
        class_type=ClassType.PRESTIGE)
    classes = classes.prefetch_related("weight_rules")
    return _weights(classes, parameters, tags)


def prestige_weights(parameters, tags):
    """How readily people take each active prestige class in a settlement
    with these inputs (its base weight and weight rules)."""
    classes = CharacterClass.objects.filter(class_type=ClassType.PRESTIGE, is_active=True)
    return _weights(classes.prefetch_related("weight_rules"), parameters, tags)


def deity_weights(parameters, tags, race_shares=None):
    """How likely each active deity is in a settlement.

    Starts from the deity's base weight, applies its weight rules, then its
    race affinity.

    race_shares: dict of race slug -> share of the population (0 to 1), or
                 None if the settlement's races are not known, in which case
                 race affinity is ignored.
    """
    deities = list(Deity.objects.filter(is_active=True).prefetch_related("weight_rules"))
    weights = _weights(deities, parameters, tags)
    return {
        deity.slug: weights[deity.slug] * affinity_multiplier(deity.racial_affinity, race_shares)
        for deity in deities
    }


def race_base_weights():
    """{slug: base_weight} for every active race."""
    return dict(Race.objects.filter(is_active=True).values_list("slug", "base_weight"))


def business_multipliers(parameters, tags):
    """{slug: multiplier} for every active business type.

    Starts from 1, so the result is the combined effect of the rules:
    1.0 means no effect, 1.5 means 50% more businesses, 0 means ruled out.
    """
    types = BusinessType.objects.filter(is_active=True).prefetch_related("weight_rules")
    return _weights(types, parameters, tags, default_base=1)

def district_type_weights(types, parameters, tags):
    """How common each district type is in a settlement with these inputs:
    its base weight and weight rules. types: DistrictType rows with their
    weight_rules prefetched."""
    return _weights(types, parameters, tags)
