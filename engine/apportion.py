"""Splitting a whole number of people between candidates by weight.

Pure Python, no Django.
"""
from fractions import Fraction


def apportion(total, weights):
    """Split `total` whole units between the keys of `weights`.

    Largest remainder method: every key first gets the whole part of its
    exact share, then the units left over go, one each, to the keys with the
    biggest fractional parts. The counts always add up to `total` exactly.

    weights: dict of key -> weight. Keys with weight 0 (or less) get 0.
    Returns a dict with every key of `weights`, mapped to a whole number.
    Ties are broken by the key's text, never by dict order, so the same
    input always gives the same output.
    """
    if total < 0:
        raise ValueError("Total must not be negative.")

    positive = {key: w for key, w in weights.items() if w > 0}
    if total > 0 and not positive:
        raise ValueError("No candidate has a weight above zero.")

    result = {key: 0 for key in weights}
    if total == 0:
        return result

    # Fraction does exact arithmetic. With ordinary floats, a share that is
    # exactly 3 could come out as 2.9999999999999996, and the whole-number
    # parts would be wrong by one.
    weight_sum = sum(Fraction(w) for w in positive.values())
    quotas = {key: Fraction(total) * Fraction(w) / weight_sum for key, w in positive.items()}

    for key, quota in quotas.items():
        result[key] = quota.numerator // quota.denominator  # the whole part

    leftover = total - sum(result.values())
    # Biggest fractional part first; the key's text decides ties.
    by_remainder = sorted(quotas, key=lambda k: (-(quotas[k] - result[k]), str(k)))
    for key in by_remainder[:leftover]:
        result[key] += 1

    return result


def apportion_at_least_one(total, weights):
    """Like apportion(), but every key with a positive weight gets at least one unit.

    The units are first handed out one each, and the rest are split by weight.
    Raises ValueError if there are fewer units than keys that need one.
    """
    needs_one = {key for key, w in weights.items() if w > 0}
    if total < len(needs_one):
        raise ValueError("Total is smaller than the number of candidates that need one.")

    extra = apportion(total - len(needs_one), weights)
    return {key: extra[key] + (1 if key in needs_one else 0) for key in weights}