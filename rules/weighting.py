"""Compute class, deity, race and business weights for a settlement.

This is the bridge between the database (rows with weight rules) and the
pure-Python engine (effective_weight). The generator calls these to decide
which classes, deities and businesses appear.
"""
from engine.weights import effective_weight

from .models import BusinessType, CharacterClass, Deity, Race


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
    classes = CharacterClass.objects.filter(is_active=True).prefetch_related("weight_rules")
    return _weights(classes, parameters, tags)


def deity_weights(parameters, tags):
    """The same for deities, which all start from an equal base weight."""
    deities = Deity.objects.filter(is_active=True).prefetch_related("weight_rules")
    return _weights(deities, parameters, tags)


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