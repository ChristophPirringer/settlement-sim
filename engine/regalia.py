"""The town's colours on the holders of its offices: what each kind of office
wears, finer the larger and richer the settlement. Pure Python, no Django;
see docs/generator-design.md, "Looks and portraits".

Only official positions wear them (government, law, the army, envoys, the
town's clerks and keepers); priests, guildmasters, merchants and the
underworld do not. Members of the watch wear its tabard instead
(engine/livery.py). world/looks.py gives the looks a "livery" of
{"arms", "office": {"kind", "grade", "variant"}}; engine/livery.py hands the
drawing on to draw() here.

The kinds, from the most to the least important (a person with several
offices wears the first):
  mantle   rulers: a mantle of state in the colours, fur and then ermine
  chain    heads of the town: a chain of office with the arms on its badge
  judge    judges: a shoulder cape in the colours, edged with white fur
  gown     councillors: an open overgown with facings in the second colour
  sash     commanders and officers: a sash over the shoulder
  tabard   heralds and criers: the arms large on a tabard or a parti-coloured coat
  ribbon   envoys: a medallion with the arms on a ribbon in the colours
  stole    clerks, treasurers, the learned and the town's mages: a stole
  badge    keepers of markets, tolls, the harbour, the water and the like;
           the harbour's officials with a sign of their own (SIGNS)
"""
import math

from .cloth import body, cloth
from .drawing import CX, HEIGHT, f_, mirror, mix, smooth, tint
from .heraldry import badge
from .rng import make_rng

KINDS = ("mantle", "chain", "judge", "gown", "sash", "tabard", "ribbon", "stole", "badge")

ROLES = {
    "mantle": ("sovereign", "emperor", "noble-ruler", "noble-governor", "crown-prince"),
    "chain": ("mayor", "lord-mayor", "headman", "reeve", "district-reeve", "chancellor", "grand-chancellor", "grand-vizier",
              "president-of-the-council", "high-seneschal", "steward", "chamberlain", "lord-chamberlain", "estate-steward", "landowner"),
    "judge": ("magistrate", "chief-magistrate", "chief-justice", "high-justice", "advocate-general", "chief-prosecutor", "sheriff",
              "high-sheriff", "bailiff", "estate-bailiff"),
    "gown": ("city-council", "town-council", "village-council", "elder-council", "ruling-council", "privy-council", "high-councillor",
             "minister-of-the-interior", "interior-minister", "minister-of-agriculture", "minister-of-public-works", "public-works-minister",
             "minister-of-trade", "trade-minister", "treasury-minister", "minister-of-public-health", "foreign-secretary"),
    "sash": ("garrison-commander", "commander-in-chief", "supreme-commander", "high-marshal", "marshal-of-the-army",
             "captain-general-of-the-guard", "militia-captain", "militia-commander", "militia-leader", "commander-of-the-city-militia",
             "admiral", "high-admiral", "constable", "high-constable", "master-of-fortifications", "quartermaster", "quartermaster-general",
             "minister-of-war", "road-warden", "scout-commander", "commander-of-scouts", "captain-of-the-watch", "commander-of-the-watch",
             "commander-of-the-city-watch", "district-watch-captain", "watch-sergeant", "watchman", "chief-investigator", "investigator",
             "jailer", "prison-governor", "prisons-director", "fire-brigade-commander", "district-prefect", "defence-scout", "monster-warden",
             "master-of-the-arsenal", "chief-of-military-intelligence", "chief-of-internal-security", "master-of-internal-security",
             "chief-of-counterintelligence"),
    "tabard": ("herald", "chief-herald", "high-herald", "town-crier"),
    "ribbon": ("chief-ambassador", "consul", "foreign-ambassador", "master-of-legations", "diplomatic-envoy", "chief-diplomat",
               "interpreter-general", "master-of-ceremonies"),
    "stole": ("town-clerk", "chief-clerk", "archivist", "master-of-archives", "master-of-civil-appointments", "census-commissioner",
              "tax-assessor", "tax-commissioner", "tax-master", "treasurer", "treasury-master", "master-of-the-mint", "mint-director",
              "court-wizard", "court-magister", "master-of-magical-law", "master-of-magical-regulation", "magical-registry-keeper",
              "magical-law-officer", "master-of-wards", "containment-master", "university-chancellor", "chief-historian", "royal-historian",
              "chief-cartographer", "master-of-the-observatory", "public-health-commissioner", "master-of-the-arts"),
    "badge": ("tax-collector", "customs-master", "customs-commissioner", "customs-officer", "toll-keeper", "toll-officer", "harbourmaster",
              "quay-keeper", "water-bailiff", "harbour-pilot",
              "market-master", "master-of-markets", "master-of-the-markets", "market-keeper", "market-reeve", "grain-supply-director",
              "food-distribution-director", "waterworks-director", "waterworks-master", "waterworks-keeper", "public-works-director",
              "public-works-overseer", "chief-engineer", "sanitation-director", "courier-service-director"),
}
KIND_OF = {slug: kind for kind, slugs in ROLES.items() for slug in slugs}
CRIERS = ("town-crier",)
# The harbour's officials wear a sign of their own with the town's badge
# (someone with two of these offices, the first).
SIGNS = {"harbourmaster": "anchor", "harbour-pilot": "whistle", "water-bailiff": "oar", "quay-keeper": "rope"}
ROPE = "#b59a68"

# The tinctures as dyed cloth (as engine/livery.py), and the metals.
CLOTH = {"or": "#c79a32", "argent": "#e4ded0", "ermine": "#e4ded0", "gules": "#9b2a25", "azure": "#2d4f88",
         "vert": "#2f6a3a", "sable": "#2c2825", "purpure": "#5d3468"}
WORDS = {"or": "gold", "argent": "white", "ermine": "white", "gules": "red", "azure": "blue", "vert": "green",
         "sable": "black", "purpure": "purple"}
METAL = {"gold": "#c9a647", "silver": "#b4b8bb", "pewter": "#8f9192", "bronze": "#9a6c3c"}
ERMINE, MINIVER, FUR = "#efebe0", "#dcdcd6", "#6a5038"


def kind_of(roles):
    """The kind of dress for a person's offices (role slugs), None if none of
    them is an official position."""
    kinds = [KIND_OF[slug] for slug in roles if slug in KIND_OF]
    return min(kinds, key=KINDS.index) if kinds else None


def grade(size, wealth, capital=False):
    """How fine the town's regalia are, 0 to 3: by its size (0 thorp to 7
    metropolis), its wealth (the slider, 0-100), one more for a capital."""
    value = (size - 1) / 2 + (wealth - 50) / 35 + (1 if capital else 0)
    return max(0, min(3, round(value)))


def choose(seed, index, roles, size, wealth, capital=False):
    """{"kind", "grade", "variant", "crier"} for an office holder, for the
    harbour's officials also "sign" (SIGNS), else None."""
    kind = kind_of(roles)
    if kind is None:
        return None
    rng = make_rng(seed, "regalia", index)
    office = {"kind": kind, "grade": grade(size, wealth, capital), "variant": rng.randrange(3),
              "crier": kind == "tabard" and not any(slug in KIND_OF and slug not in CRIERS and KIND_OF[slug] == "tabard" for slug in roles)}
    sign = next((sign for slug, sign in SIGNS.items() if slug in roles), None)
    if kind == "badge" and sign:
        office["sign"] = sign
    return office


def sign_metal(office):
    """The metal of an anchor, whistle or oar: silver, in the poorest towns pewter."""
    return "silver" if office["grade"] else "pewter"


def colours(arms):
    from .livery import colours as livery_colours

    return livery_colours(arms)


def metal_of(office):
    g = office["grade"]
    return ("pewter", "silver", "gold", "gold")[g] if office["kind"] != "badge" else ("pewter", "silver", "silver", "gold")[g]


# --- Words ------------------------------------------------------------------------------------


def words(office, arms):
    """For the description: "a red and gold sash over the shoulder"."""
    main, second = (WORDS[t] for t in colours(arms))
    pair = f"{main} and {second}"
    kind, g = office["kind"], office["grade"]
    metal = metal_of(office)
    if kind == "mantle":
        trim = ("bordered in " + second, "with a fur collar", "with a cape of ermine", "with a cape of ermine and a gold collar of the town's arms")[g]
        return f"a {main} mantle of state {trim}"
    if kind == "chain":
        if g == 3:
            return f"a heavy gold collar of office with the town's arms, over a {main} gown faced with fur"
        return f"a {metal} chain of office with the town's arms" + (" in enamel" if g == 2 else "")
    if kind == "judge":
        return (f"a black cape edged in {main}", f"a {main} shoulder cape", f"a {main} shoulder cape edged with white fur",
                f"a {main} shoulder cape and hood lined with white fur, clasped in gold")[g]
    if kind == "gown":
        return (f"a {main} hood lined in {second}", f"a {main} gown faced in {second}", f"a {main} gown faced with fur",
                f"a {main} gown faced with ermine, the town's arms on the breast")[g]
    if kind == "sash":
        return f"a {pair} sash over the shoulder" + ("", "", " with a rosette", " fringed in gold, with the town's arms")[g]
    if kind == "tabard":
        if office.get("crier"):
            return f"a coat halved {pair}, with the town's arms"
        return f"a {main} herald's tabard with the town's arms large on the front" + (", edged in gold" if g >= 2 else "")
    if kind == "ribbon":
        return f"a {metal} medallion with the town's arms on a {pair} ribbon"
    if kind == "stole":
        return f"a {pair} stole" + ("", "", " with the town's arms", " with the town's arms, edged in gold")[g]
    text = (f"a cloth badge with the town's arms", f"a pewter badge with the town's arms", f"a silver badge with the town's arms on a {pair} rosette",
            f"a gilt badge with the town's arms on a {pair} rosette")[g]
    signs = {"anchor": f"a {sign_metal(office)} anchor on the other side of the chest", "whistle": f"a pilot's {sign_metal(office)} whistle on a cord",
             "oar": f"a small {sign_metal(office)} oar pinned across the chest", "rope": "a coil of mooring rope over the shoulder"}
    return f"{text} and {signs[office['sign']]}" if office.get("sign") else text


# --- Drawing --------------------------------------------------------------------------------


def _band(s, line, colour, width, edge=None):
    s.path(smooth(line), stroke=tint(colour, 0.35), width=width + 2.4)
    s.path(smooth(line), stroke=colour, width=width)
    if edge:
        s.path(smooth(line), stroke=edge, width=1.3, opacity=0.9, extra=f' stroke-dasharray="{f_(width * 0.25)} {f_(width * 0.35)}"')


def _fur(s, outer, inner, colour, spots=False, count=420):
    """A band of fur between two lines (both from one end to the other)."""
    d = smooth(outer) + "L" + smooth(inner[::-1])[1:] + "Z"
    s.path(d, fill=tint(colour, 0.82))
    from .drawing import along

    hairs = {}
    for _k in range(count):
        share, deep = s.rng.random(), s.rng.random()
        (a, b), (c, d2) = along(inner, share), along(outer, share)
        x, y, long = a + (c - a) * deep, b + (d2 - b) * deep, 4 + 4 * s.rng.random()
        way = math.atan2(d2 - b + 10, c - a) + s.wobble(0.4)
        shade = tint(colour, 0.7) if s.rng.random() < 0.3 else colour if s.rng.random() < 0.7 else mix(colour, "#ffffff", 0.4)
        hairs.setdefault(shade, []).append(f"M{f_(x)} {f_(y)}l{f_(math.cos(way) * long)} {f_(math.sin(way) * long)}")
    for shade, lines in hairs.items():
        s.path("".join(lines), stroke=shade, width=1.3, opacity=0.9)
    s.path(smooth(outer), stroke=tint(colour, 0.55), width=0.9, opacity=0.7)
    if spots:  # ermine tails
        tails = []
        for k in range(1, 12):
            share = k / 12
            (a, b), (c, d2) = along(inner, share), along(outer, share)
            x, y = a + (c - a) * (0.35 + 0.3 * (k % 2)), b + (d2 - b) * (0.35 + 0.3 * (k % 2))
            tails.append(f"M{f_(x)} {f_(y - 3)}l0 6.5M{f_(x - 2.2)} {f_(y + 5)}l2.2 -2.4 2.2 2.4")
            s.add(f'<circle cx="{f_(x)}" cy="{f_(y - 3.5)}" r="1.5" fill="#1d1a18"/>')
        s.path("".join(tails), stroke="#1d1a18", width=1.5)


def _medal(s, arms, x, y, r, metal, name, ribbon=None):
    """A round metal medal with the arms enamelled on it; y is its middle."""
    colour = METAL[metal]
    s.spot(x + 2, y + 4, r + 2, r + 1, "#120c08", 0.35, 3)
    s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="{f_(r)}" fill="{colour}" stroke="{tint(colour, 0.35)}" stroke-width="1.4"/>'
          f'<circle cx="{f_(x)}" cy="{f_(y)}" r="{f_(r - 2.6)}" fill="none" stroke="{mix(colour, "#ffffff", 0.45)}" stroke-width="0.8" opacity="0.8"/>')
    height = r * 1.2
    badge(s, arms, x, y - height * 0.44, height, name=name)  # a pointed shield looks centred a little low


def _shield_badge(s, arms, x, y, height, metal, name):
    """The arms in a metal rim: x, y the middle of the shield's top edge."""
    from .heraldry import H, clean, outline

    colour = METAL[metal]
    k = (height + 5) / H
    rim = [(x + (px - 100) * k, y - 2.5 + py * k) for px, py in outline(clean(arms)["shape"])]
    d = "M" + "L".join(f"{f_(px)} {f_(py)}" for px, py in rim) + "Z"
    s.spot(x + 2, y + height * 0.6, height * 0.5, height * 0.55, "#120c08", 0.35, 3)
    s.path(d, fill=colour, stroke=tint(colour, 0.35), width=1.2)
    badge(s, arms, x, y, height, name=name)


def _box(x, y, half_w, half_h):
    return f"M{f_(x - half_w)} {f_(y - half_h)}L{f_(x + half_w)} {f_(y - half_h)}L{f_(x + half_w)} {f_(y + half_h)}L{f_(x - half_w)} {f_(y + half_h)}Z"


def _links(s, line, metal, main, second, variant, big=False):
    colour = METAL[metal]
    from .drawing import evenly

    length = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    step = 15 if big else 17
    count = max(8, round(length / step) // 2 * 2)
    s.path(smooth(line), stroke=tint(colour, 0.35), width=3.5)
    points = evenly(line, count)
    for k, (x, y) in enumerate(points):
        if k == count // 2:
            continue
        r = 6.6 if big else 5.6
        if variant == 1 or (big and k % 2):  # square plates, enamelled in the colours
            fill = (main if k % 2 else second) if big else colour
            s.path(_box(x, y, r, r * 0.8), fill=colour, stroke=tint(colour, 0.3), width=1.1)
            if big:
                s.path(_box(x, y, r - 2.4, r * 0.8 - 2.4), fill=fill)
        elif variant == 2:  # knots
            s.path(f"M{f_(x - r)} {f_(y)}c{f_(r * 0.6)} {f_(-r)} {f_(r * 1.4)} {f_(r)} {f_(2 * r)} 0", stroke=tint(colour, 0.3), width=3.6)
            s.path(f"M{f_(x - r)} {f_(y)}c{f_(r * 0.6)} {f_(-r)} {f_(r * 1.4)} {f_(r)} {f_(2 * r)} 0", stroke=colour, width=2.2)
        else:  # round links with a boss
            s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="{f_(r)}" fill="{colour}" stroke="{tint(colour, 0.3)}" stroke-width="1.2"/>'
                  f'<circle cx="{f_(x)}" cy="{f_(y)}" r="{f_(r * 0.4)}" fill="{tint(colour, 0.55)}"/>')
    return points


def _hanging(reach, top, low):
    return [(CX + reach * k / 10, low - (low - top) * abs(k / 10) ** 1.6) for k in range(-10, 11)]


def _facings(s, main, facing, fur=None, spots=False, name="gown"):
    """An open overgown over the garment: two panels from the shoulders, its
    front edges turned back in the facing colour or fur."""
    f = s.face
    base, n, out = f.neck_y, f.neck, f.shoulder
    for side, part in ((1, "r"), (-1, "l")):
        inner = [(CX + side * (n + 4), base - 20), (CX + side * (n + 8), base + 20), (CX + side * (n + 6), base + 70), (CX + side * (n + 2), HEIGHT + 10)]
        outer = [(CX + side * (out + 14), HEIGHT + 10), (CX + side * (out + 6), base + 70), (CX + side * (out * 0.9), base + 26), (CX + side * (n + 30), base - 10),
                 (CX + side * (n + 10), base - 24)]
        d = smooth(inner) + "L" + smooth(outer)[1:] + "Z"
        cloth(s, d, main, name + part, rough=False, folds=[[(CX + side * (n + 50), base + 20), (CX + side * (n + 60), HEIGHT)]])
        edge = [(CX + side * (n + 4), base - 20), (CX + side * (n + 8), base + 20), (CX + side * (n + 6), base + 70), (CX + side * (n + 2), HEIGHT + 10)]
        wide = [(x + side * 20, y) for x, y in edge]
        if fur:
            _fur(s, wide, edge, fur, spots, count=260)
        else:
            s.path(smooth(edge) + "L" + smooth(wide[::-1])[1:] + "Z", fill=facing, stroke=tint(facing, 0.35), width=1.2)
            s.path(smooth([(x + side * 19, y) for x, y in edge]), stroke=tint(facing, 0.5), width=1.4, opacity=0.7)


def _mantle(s, arms, office, main, second):
    f = s.face
    base, n, out = f.neck_y, f.neck, f.shoulder
    g = office["grade"]
    for side, part in ((1, "r"), (-1, "l")):
        edge = [(CX + side * (n + 6), base - 23), (CX + side * (n + 16), base + 14), (CX + side * (n + 34), base + 64), (CX + side * (n + 40), HEIGHT + 10)]
        outer = [(CX + side * (out + 34), HEIGHT + 10), (CX + side * (out + 24), base + 64), (CX + side * (out * 0.92 + 8), base + 16), (CX + side * (n + 22), base - 17)]
        cloth(s, smooth(edge) + "L" + smooth(outer)[1:] + "Z", CLOTH[main], "mantle" + part, rough=g < 2, folds=[
            [(CX + side * (n + 50), base + 10), (CX + side * (n + 70), base + 60), (CX + side * (n + 74), HEIGHT)],
            [(CX + side * (n + 74), base + 8), (CX + side * (out - 2), base + 56), (CX + side * (out + 8), HEIGHT)]])
        lining = [(x + side * 2, y) for x, y in edge]
        _band(s, lining, CLOTH[second], 9, edge=mix(CLOTH[second], "#fff0c0", 0.4) if g else None)
    if g == 0:  # a cord across the chest
        s.path(smooth([(CX - n - 18, base + 14), (CX, base + 26), (CX + n + 18, base + 14)]), stroke=tint(CLOTH[second], 0.4), width=4.6)
        s.path(smooth([(CX - n - 18, base + 14), (CX, base + 26), (CX + n + 18, base + 14)]), stroke=CLOTH[second], width=3)
        return
    # A cape over the shoulders: fur, or ermine from grade 2.
    low = [(-(out * 0.92 + 4), base + 40), (-(n + 34), base + 58), (0, base + 64), (n + 34, base + 58), (out * 0.92 + 4, base + 40)]
    high = [(-(n + 22), base - 18), (-(n + 4), base - 2), (0, base + 6), (n + 4, base - 2), (n + 22, base - 18)]
    outer, inner = [(CX + x, y) for x, y in low], [(CX + x, y) for x, y in high]
    _fur(s, outer, inner, ERMINE if g >= 2 else FUR, spots=g >= 2, count=700)
    if g == 3:  # a gold collar with the arms
        line = _hanging(n + 26, base - 6, base + 60)
        _links(s, line, "gold", CLOTH[main], CLOTH[second], 1, big=True)
        _medal(s, arms, CX, base + 76, 17, "gold", "mantlearms")
    else:
        for side in (-1, 1):
            s.add(f'<circle cx="{f_(CX + side * (n + 14))}" cy="{f_(base + 22)}" r="6" fill="{METAL["gold" if g >= 2 else "bronze"]}" stroke="#4d3812" stroke-width="1.2"/>')


def _chain(s, arms, office, main, second):
    f = s.face
    base, n = f.neck_y, f.neck
    g, variant = office["grade"], office["variant"]
    metal = metal_of(office)
    if g == 3:
        _facings(s, CLOTH[main], None, fur=FUR, name="chaingown")
    low = base + (62 if g == 3 else 56)
    line = _hanging(n + (24 if g == 3 else 18), base - (8 if g == 3 else 12), low)
    _links(s, line, metal, CLOTH[main], CLOTH[second], 1 if g == 3 else variant, big=g >= 2)
    if g >= 2:
        _medal(s, arms, CX, low + 20, 18 if g == 3 else 15, metal, "chainarms")
    else:
        s.add(f'<circle cx="{CX}" cy="{f_(low + 6)}" r="3" fill="{METAL[metal]}"/>')
        _shield_badge(s, arms, CX, low + 6, 30, metal, "chainarms")


def _judge(s, arms, office, main, second):
    f = s.face
    base, n, out = f.neck_y, f.neck, f.shoulder
    g = office["grade"]
    colour = CLOTH["sable"] if g == 0 else CLOTH[main]
    low = [(-(out * 0.95 + 4), base + 56), (-(out * 0.55), base + 86), (0, base + 94), (out * 0.55, base + 86), (out * 0.95 + 4, base + 56)]
    up = [(out * 0.88, base + 26), (n + 40, base + 2), (n + 14, base - 16), (n + 4, base - 24), (0, base - 6)]
    right = [(CX + x, y) for x, y in up]  # from the right shoulder in to the throat
    top = mirror(right) + right[::-1][1:]  # left shoulder, throat, right shoulder
    d = smooth([(CX + x, y) for x, y in low]) + "L" + smooth(top[::-1])[1:] + "Z"
    cloth(s, d, colour, "judgecape", rough=g < 2, folds=[[(CX + n + 30, base + 10), (CX + n + 46, base + 80)], [(CX - n - 30, base + 10), (CX - n - 46, base + 80)]])
    hem = [(CX + x, y) for x, y in low]
    if g == 0:
        _band(s, hem, CLOTH[main], 6)
    elif g >= 2:
        _fur(s, [(x, y + 7) for x, y in hem], [(x, y - 7) for x, y in hem], MINIVER, count=360)
    else:
        _band(s, hem, CLOTH[second], 6)
    s.path(f"M{CX} {f_(base - 6)}V{f_(base + 92)}", stroke=tint(colour, 0.3), width=1.6)
    for k in range(4 if g < 3 else 3):
        s.add(f'<circle cx="{CX}" cy="{f_(base + 14 + 18 * k)}" r="3" fill="{METAL["gold"] if g == 3 else CLOTH[second]}" stroke="#2b2118" stroke-width="0.8"/>')
    if g == 3:
        _medal(s, arms, CX, base + 76, 12, "gold", "judgearms")


def _gown(s, arms, office, main, second):
    f = s.face
    base, n, out = f.neck_y, f.neck, f.shoulder
    g = office["grade"]
    if g == 0:  # a hood lying on the shoulders, lined in the second colour
        low = [(0, base + 66), (n + 8, base + 56), (n + 52, base + 30), (n + 58, base + 12), (n + 30, base - 12), (n + 8, base - 32)]
        inner = [(n + 3, base - 22), (n * 0.62, base + 6), (0, base + 16)]
        right, rim = [(CX + x, y) for x, y in low], [(CX + x, y) for x, y in inner]
        cloth(s, smooth(mirror(right)[::-1][:-1] + right) + "L" + smooth(rim + mirror(rim)[::-1][1:])[1:] + "Z", CLOTH[main], "hood", rough=True)
        s.path(smooth(rim + mirror(rim)[::-1][1:]), stroke=CLOTH[second], width=6)
        return
    if g == 1:
        _facings(s, CLOTH[main], CLOTH[second])
    else:
        _facings(s, CLOTH[main], None, fur=ERMINE if g == 3 else FUR, spots=g == 3)
    if g == 3:
        _shield_badge(s, arms, CX + n + 40, base + 62, 30, "gold", "gownarms")


def _sash(s, arms, office, main, second):
    f = s.face
    base, n, out = f.neck_y, f.neck, f.shoulder
    g, variant = office["grade"], office["variant"]
    side = 1 if variant < 2 else -1  # over the right shoulder (left of the picture) mostly
    line = [(CX - side * (n + 30), base - 6), (CX - side * (n * 0.2), base + 40), (CX + side * (out * 0.55), base + 104), (CX + side * (out * 0.75), HEIGHT + 10)]
    width = 20 if g == 0 else 28
    cm, cs = CLOTH[main], CLOTH[second]
    s.path(smooth([(x + 2, y + 4) for x, y in line]), stroke="#120c08", width=width + 2, opacity=0.25, blur=3)
    s.path(smooth(line), stroke=tint(cm, 0.35), width=width + 2.4)
    if variant == 1:  # three stripes: second, main, second
        s.path(smooth(line), stroke=cs, width=width)
        s.path(smooth(line), stroke=cm, width=width * 0.45)
    else:  # halved along its length
        s.path(smooth(line), stroke=cm, width=width)
        s.path(smooth([(x + side * width * 0.2, y - width * 0.18) for x, y in line]), stroke=cs, width=width * 0.48)
    if g == 3:
        for k in (-1, 1):
            s.path(smooth([(x + side * k * width * 0.42, y + k * width * 0.38) for x, y in line]), stroke=METAL["gold"], width=1.8)
    if g >= 2:  # a rosette where it crosses the chest, the arms in it at grade 3
        x, y = CX + side * (out * 0.3), base + 78
        for k in range(12):
            a = k * math.tau / 12
            s.add(f'<ellipse cx="{f_(x + math.cos(a) * 9)}" cy="{f_(y + math.sin(a) * 9)}" rx="6" ry="3.4" transform="rotate({f_(math.degrees(a))} {f_(x + math.cos(a) * 9)} {f_(y + math.sin(a) * 9)})" fill="{cs if k % 2 else cm}" stroke="{tint(cm, 0.4)}" stroke-width="0.6"/>')
        if g == 3:
            _medal(s, arms, x, y, 10, "gold", "sasharms")
        else:
            s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="5" fill="{METAL["silver"]}" stroke="#3a3a3a" stroke-width="0.8"/>')


def _tabard(s, arms, office, main, second):
    f = s.face
    base, n = f.neck_y, f.neck
    g = office["grade"]
    half = [(0, base + 24), (n * 0.75, base + 18), (n + 8, base - 2), (n + 40, base + 6), (n + 56, base + 56), (n + 52, HEIGHT + 10)]
    right = [(CX + x, y) for x, y in half]
    left = mirror(right)
    if office.get("crier"):  # a coat halved in the two colours
        for part, colour, points in (("r", CLOTH[second], right), ("l", CLOTH[main], left)):
            d = smooth(points) + f"L{CX} {HEIGHT + 10}Z"
            cloth(s, d, colour, "crier" + part, rough=True)
        s.path(f"M{CX} {f_(base + 24)}V{HEIGHT}", stroke="#2a221a", width=1.2, opacity=0.6)
        _shield_badge(s, arms, CX + n * 0.6, base + 52, 34, "bronze" if g < 2 else "silver", "crierarms")
        return
    d = smooth(left[::-1][:-1] + right) + "Z"
    cloth(s, d, CLOTH[main], "herald", rough=g < 2)
    if g >= 2:
        s.path(d, stroke=tint(METAL["gold"], 0.6), width=10, clip="herald")
        s.path(d, stroke=METAL["gold"], width=8, clip="herald")
    s.path(d, stroke=CLOTH[second], width=5 if g >= 2 else 12, clip="herald", opacity=1)
    s.path(d, stroke=tint(CLOTH[main], 0.3), width=1.4)
    badge(s, arms, CX, base + 40, 104, name="heraldarms")


def _ribbon(s, arms, office, main, second):
    f = s.face
    base, n = f.neck_y, f.neck
    metal = metal_of(office)
    low = base + 50
    for side in (-1, 1):
        line = [(CX + side * (n + 8), base - 18), (CX + side * (n * 0.7), base + 16), (CX + side * 6, low)]
        _band(s, line, CLOTH[main], 10)
        s.path(smooth(line), stroke=CLOTH[second], width=3.6)
    _medal(s, arms, CX, low + 14, 15 if office["grade"] >= 2 else 13, metal, "ribbonarms")


def _stole(s, arms, office, main, second):
    f = s.face
    base, n = f.neck_y, f.neck
    g = office["grade"]
    for side, colour, other in ((-1, CLOTH[main], CLOTH[second]), (1, CLOTH[second] if office["variant"] == 2 else CLOTH[main], CLOTH[main] if office["variant"] == 2 else CLOTH[second])):
        line = [(CX + side * (n + 6), base - 22), (CX + side * (n * 0.85 + 6), base + 10), (CX + side * (n * 0.7 + 10), base + 60), (CX + side * (n * 0.7 + 12), HEIGHT + 10)]
        width = 18 + 4 * min(g, 2)
        _band(s, line, colour, width)
        if g >= 1:  # bars of the other colour across it
            for y in (base + 92, base + 104):
                x = CX + side * (n * 0.7 + 11)
                s.path(f"M{f_(x - width / 2 + 1)} {f_(y)}L{f_(x + width / 2 - 1)} {f_(y)}", stroke=other, width=4)
        if g == 3:
            for k in (-1, 1):
                s.path(smooth([(x + k * (width / 2 - 1.2), y) for x, y in line[1:]]), stroke=METAL["gold"], width=1.6)
        if g >= 2 and side == 1:
            badge(s, arms, CX + side * (n * 0.7 + 11), base + 40, width * 1.15, name="stolearms")


def _anchor(s, x, y, size, metal):
    """An anchor: x, y the middle of its ring."""
    colour = METAL[metal]
    k = size / 24
    d = (f"M{f_(x)} {f_(y + 3 * k)}L{f_(x)} {f_(y + 22 * k)}M{f_(x - 6 * k)} {f_(y + 7 * k)}L{f_(x + 6 * k)} {f_(y + 7 * k)}"
         f"M{f_(x - 9 * k)} {f_(y + 14 * k)}C{f_(x - 8 * k)} {f_(y + 20 * k)} {f_(x - 4 * k)} {f_(y + 22 * k)} {f_(x)} {f_(y + 22 * k)}"
         f"C{f_(x + 4 * k)} {f_(y + 22 * k)} {f_(x + 8 * k)} {f_(y + 20 * k)} {f_(x + 9 * k)} {f_(y + 14 * k)}"
         f"M{f_(x - 12 * k)} {f_(y + 17 * k)}L{f_(x - 9 * k)} {f_(y + 13 * k)}L{f_(x - 5.5 * k)} {f_(y + 16 * k)}"
         f"M{f_(x + 12 * k)} {f_(y + 17 * k)}L{f_(x + 9 * k)} {f_(y + 13 * k)}L{f_(x + 5.5 * k)} {f_(y + 16 * k)}")
    for stroke, width in ((tint(colour, 0.3), 4.6 * k), (colour, 2.6 * k)):
        s.add(f'<circle cx="{f_(x)}" cy="{f_(y)}" r="{f_(3 * k)}" fill="none" stroke="{stroke}" stroke-width="{f_(width * 0.8)}"/>')
        s.path(d, stroke=stroke, width=width)


def _whistle(s, office):
    """A pilot's call on a cord round the neck: a pipe with a ball below it."""
    f = s.face
    base, n = f.neck_y, f.neck
    colour, x, y = METAL[sign_metal(office)], CX - 4, base + 60
    for side in (-1, 1):
        cord = [(CX + side * (n + 6), base - 16), (CX + side * n * 0.72, base + 14), (x, y)]
        s.path(smooth(cord), stroke=tint(ROPE, 0.35), width=4)
        s.path(smooth(cord), stroke=mix(ROPE, "#ffffff", 0.25), width=2.4)
    s.spot(x + 2, y + 16, 12, 14, "#120c08", 0.3, 3)
    pipe = f"M{f_(x - 14)} {f_(y + 6)}L{f_(x + 6)} {f_(y + 9)}C{f_(x + 13)} {f_(y + 10)} {f_(x + 15)} {f_(y + 14)} {f_(x + 14)} {f_(y + 19)}"
    s.path(pipe, stroke=tint(colour, 0.3), width=7.4)
    s.path(pipe, stroke=colour, width=5)
    s.path(f"M{f_(x - 13)} {f_(y + 5)}L{f_(x + 6)} {f_(y + 7.8)}", stroke=mix(colour, "#ffffff", 0.6), width=1.3)
    s.add(f'<circle cx="{f_(x + 13)}" cy="{f_(y + 21)}" r="6" fill="{colour}" stroke="{tint(colour, 0.3)}" stroke-width="1.3"/>'
          f'<circle cx="{f_(x + 11)}" cy="{f_(y + 19)}" r="1.7" fill="{mix(colour, "#ffffff", 0.7)}"/>')
    s.path(f"M{f_(x)} {f_(y - 1)}L{f_(x)} {f_(y + 6)}", stroke=tint(colour, 0.45), width=2.2)


def _oar(s, office):
    """The water bailiff's oar, slanting across the other side of the chest."""
    f = s.face
    base, n = f.neck_y, f.neck
    colour = METAL[sign_metal(office)]
    (x0, y0), (x1, y1) = (CX - n - 52, base + 88), (CX - n + 14, base + 36)   # blade, grip
    long = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / long, (y1 - y0) / long

    def at(a, b):
        return f"{f_(x0 + ux * a - uy * b)} {f_(y0 + uy * a + ux * b)}"

    blade = (f"M{at(0, -4)}C{at(-3, -2)} {at(-3, 2)} {at(0, 4)}L{at(24, 5.5)}C{at(30, 5)} {at(33, 2)} {at(36, 1.6)}"
             f"L{at(36, -1.6)}C{at(33, -2)} {at(30, -5)} {at(24, -5.5)}Z")
    shaft, grip = f"M{at(34, 0)}L{at(long, 0)}", f"M{at(long, -4)}L{at(long, 4)}"
    s.path(f"M{at(2, 5)}L{at(long, 5)}", stroke="#120c08", width=4, opacity=0.25)
    s.path(shaft + grip, stroke=tint(colour, 0.3), width=5.4)
    s.path(blade, fill=colour, stroke=tint(colour, 0.3), width=1.3)
    s.path(shaft + grip, stroke=colour, width=3.2)
    s.path(f"M{at(3, 0)}L{at(long - 2, 0)}", stroke=mix(colour, "#ffffff", 0.6), width=1)


def _rope(s):
    """A coil of rope hung over the other shoulder, bound at the front."""
    f = s.face
    x, top = CX - f.neck - 44, f.neck_y - 2
    s.spot(x + 5, top + 60, 34, 60, "#120c08", 0.3, 5)
    for k, (half, drop) in enumerate(((31, 112), (24, 104), (17, 97), (10, 90))):
        turn = [(x + half * 0.45, top + 4 + k), (x - half * 0.7, top + 26), (x - half, top + 62), (x - half * 0.6, top + drop - 8),
                (x, top + drop), (x + half * 0.6, top + drop - 8), (x + half, top + 62), (x + half * 0.8, top + 26), (x + half * 0.45, top + 4 + k)]
        line = smooth(turn)
        s.path(line, stroke=tint(ROPE, 0.35), width=8)
        s.path(line, stroke=ROPE, width=6)
        s.path(line, stroke=tint(ROPE, 0.68), width=6, extra=' stroke-dasharray="1.3 3.6" stroke-linecap="butt"')
    for y in (52, 58, 64):   # the end wound round the turns
        s.path(f"M{f_(x - 33)} {f_(top + y + 2)}C{f_(x - 12)} {f_(top + y + 6)} {f_(x + 12)} {f_(top + y + 6)} {f_(x + 33)} {f_(top + y)}", stroke=tint(ROPE, 0.35), width=7)
        s.path(f"M{f_(x - 33)} {f_(top + y + 2)}C{f_(x - 12)} {f_(top + y + 6)} {f_(x + 12)} {f_(top + y + 6)} {f_(x + 33)} {f_(top + y)}", stroke=mix(ROPE, "#ffffff", 0.15), width=5)


def _badge(s, arms, office, main, second):
    f = s.face
    base, n = f.neck_y, f.neck
    g = office["grade"]
    x, y = CX + n + 24, base + 66
    sign = office.get("sign")
    if sign == "anchor":
        _anchor(s, CX - n - 24, y - 4, 38, sign_metal(office))   # the other side: a fur collar would hide it above
    elif sign == "whistle":
        _whistle(s, office)
    elif sign == "oar":
        _oar(s, office)
    elif sign == "rope":
        _rope(s)
    if g >= 2:  # a rosette in the colours behind it
        for k in range(14):
            a = k * math.tau / 14
            px, py = x + math.cos(a) * 13, y + 14 + math.sin(a) * 13
            s.add(f'<ellipse cx="{f_(px)}" cy="{f_(py)}" rx="7" ry="4" transform="rotate({f_(math.degrees(a))} {f_(px)} {f_(py)})" fill="{CLOTH[second] if k % 2 else CLOTH[main]}" stroke="{tint(CLOTH[main], 0.4)}" stroke-width="0.6"/>')
    if g == 0:  # sewn on, of cloth
        badge(s, arms, x, y, 30, name="clothbadge")
        s.path(f"M{f_(x - 14)} {f_(y + 1)}L{f_(x + 14)} {f_(y + 1)}", stroke="#efe6cf", width=1, opacity=0.7, extra=' stroke-dasharray="2 2"')
        return
    _shield_badge(s, arms, x, y, 30 if g < 3 else 34, metal_of(office), "officebadge")


DRAW = {"mantle": _mantle, "chain": _chain, "judge": _judge, "gown": _gown, "sash": _sash, "tabard": _tabard, "ribbon": _ribbon,
        "stole": _stole, "badge": _badge}


def draw(s, office, arms):
    """The regalia on the portrait's sheet s, over the garment and under
    necklaces, cloak and hair."""
    main, second = colours(arms)
    DRAW[office["kind"]](s, arms, office, main, second)
