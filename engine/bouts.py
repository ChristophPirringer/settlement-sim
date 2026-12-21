"""Bouts and betting: the day's fights in a fighting pit or arena.

Pure Python with a seeded random generator (make_rng); no Django. Which
bouts a place offers is rules data: a stock entry of kind "event" with a
"bout": {"fighters": who enters (martial, magic, any), "sides": [1, 2] (one
against two), "prize_cp": the prize per level of the best fighter, "beasts":
[{"name", "level"}] in place of the second side}. All numbers here are
project decisions: the 3.5 rules have no prizes or odds.

Betting is a shared pot: the house keeps HOUSE_CUT, those who backed the
winner share the rest. So the odds follow how much the crowd bets on each
side, and that follows the chances, more or less (CROWD).
"""
FIGHTERS = ("martial", "magic", "any")
HOUSE_CUT = 0.1
CROWD = 0.12        # how far the crowd's bets stray from the true chances
LEAST_ODDS = 1.05   # a winner always gets the stake back and a little more
MOST_SIDE = 6


def rating(level, ability):
    """What a fighter is worth: the level and half the modifier of the
    ability they fight with (Strength, or the casting ability)."""
    return max(0.5, level + (ability // 2 - 5) / 2)


def winning_chance(first, second):
    """The first side's chance. Two weaker fighters together can be worth
    more than a stronger one: sides count by the square of their sum."""
    a, b = sum(first) ** 2, sum(second) ** 2
    return min(0.97, max(0.03, a / (a + b)))


def day_card(rng, offers, people, count):
    """The bouts of one day, the smallest first: [{"name", "description",
    "sides": [[fighter, ...], [...]], "odds": [a, b], "prize_cp", "winner"}].

    offers: [{"name", "description", "price_cp", "bout"}]; people: [{"key",
    "level", "ability", "magic": bool}], each fights once a day at most; a
    beast is {"beast": its name, "level"}. Kinds of bout for which nobody is
    left are not held."""
    def worth(person):
        return rating(person["level"], person["ability"])

    free = sorted(people, key=lambda p: p["key"])
    rng.shuffle(free)
    card = []
    order = []
    while offers and len(order) < count:
        order += rng.sample(offers, len(offers))
    for offer in order[:count]:
        bout = offer["bout"]
        fitting = [p for p in free if bout["fighters"] == "any" or p["magic"] == (bout["fighters"] == "magic")]
        one, many = bout["sides"]
        if len(fitting) < one + (0 if bout.get("beasts") else many):
            continue
        # The better of a few who want to fight, then opponents to match.
        lead = max(fitting[:4], key=lambda p: p["level"])
        rest = [p for p in fitting if p is not lead]
        rest.sort(key=lambda p: abs(worth(p) - worth(lead)))
        first = [lead, *rest[:one - 1]]
        rest = rest[one - 1:]
        if bout.get("beasts"):
            target = sum(p["level"] for p in first) / many
            beast = min(bout["beasts"], key=lambda b: (abs(b["level"] - target), b["name"]))
            second = [{"beast": beast["name"], "level": beast["level"], "ability": 10}] * many
        else:
            target = sum(worth(p) for p in first) / many
            rest.sort(key=lambda p: abs(worth(p) - target))
            near = rest[:many + 3]
            second = rng.sample(near, many)
        used = {p["key"] for p in first + second if "key" in p}
        free = [p for p in free if p["key"] not in used]
        chance = winning_chance([worth(p) for p in first], [worth(p) for p in second])
        backed = min(0.95, max(0.05, chance + rng.uniform(-CROWD, CROWD)))
        card.append({
            "name": offer["name"], "description": offer.get("description", ""), "sides": [first, second],
            "odds": [max(LEAST_ODDS, round((1 - HOUSE_CUT) / share, 1)) for share in (backed, 1 - backed)],
            "prize_cp": bout["prize_cp"] * max(p["level"] for p in first + second),
            "winner": 0 if rng.random() < chance else 1})
    return sorted(card, key=lambda row: row["prize_cp"])


def validate_bout(bout):
    """Raise ValueError if a stock entry's bout is malformed."""
    def whole(value, low, high):
        return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high

    if not isinstance(bout, dict):
        raise ValueError("bout must be an object")
    if bout.get("fighters") not in FIGHTERS:
        raise ValueError(f"bout: fighters must be one of {', '.join(FIGHTERS)}")
    sides = bout.get("sides")
    if not (isinstance(sides, list) and len(sides) == 2 and all(whole(n, 1, MOST_SIDE) for n in sides)):
        raise ValueError(f"bout: sides must be two numbers from 1 to {MOST_SIDE}, e.g. [1, 2]")
    if not whole(bout.get("prize_cp"), 0, 10 ** 8):
        raise ValueError("bout: prize_cp must be a whole number of copper, 0 or more")
    beasts = bout.get("beasts", [])
    if not isinstance(beasts, list) or not all(
            isinstance(b, dict) and isinstance(b.get("name"), str) and b["name"] and whole(b.get("level"), 1, 30)
            for b in beasts):
        raise ValueError('bout: beasts must be a list like [{"name": "wolf", "level": 1}]')
