"""The town's colours on its watch: a tabard in the colours of the settlement's
arms, with the arms on the chest; the holders of the town's offices wear what
engine/regalia.py gives them. Pure Python, no Django; see
docs/generator-design.md, "Looks and portraits".

world/looks.py gives a watch member's looks a "livery" ({"arms", "rank"});
engine/portrait.py draws it over the garment or armour and under shoulder
plates, gorget, straps and necklaces. Investigators go about in their own
clothes with only a badge of the arms.
"""
from . import regalia
from .cloth import cloth
from .drawing import CX, HEIGHT, mirror, smooth, tint
from .heraldry import badge, clean

# The tinctures as dyed cloth: duller than on a painted shield.
CLOTH = {"or": "#c79a32", "argent": "#e4ded0", "ermine": "#e4ded0", "gules": "#9b2a25", "azure": "#2d4f88",
         "vert": "#2f6a3a", "sable": "#2c2825", "purpure": "#5d3468"}
WORDS = {"or": "gold", "argent": "white", "ermine": "white", "gules": "red", "azure": "blue", "vert": "green",
         "sable": "black", "purpure": "purple"}
OFFICERS = ("commander", "captain")  # a gilt edge to the tabard
PLAIN_CLOTHES = ("investigator",)  # a badge, no tabard
GILT = "#c9a647"
COMPANY_SASHES = ("captain", "lieutenant", "second")  # a company's officers wear a sash in its colours


def colours(arms):
    """The livery's two tinctures: the field, and what stands on it (the
    ordinary, else the charge)."""
    arms = clean(arms)
    main = arms["field"]
    second = arms["ordinary_tincture"] if arms["division"] == "plain" and arms["ordinary"] else arms["tincture"]
    if second == main or (second == "ermine" and main == "argent"):
        second = arms["field2"] if arms["field2"] != main else ("argent" if main != "argent" else "gules")
    return main, second


def worn(livery):
    """What the livery is: "tabard", "badge", "office" (engine/regalia.py) or
    None."""
    if not livery or not livery.get("arms"):
        return None
    if livery.get("office"):
        return "office"
    if livery.get("sign"):
        return "group" if livery["sign"]["form"] != "mark" else None
    return "badge" if livery.get("rank") in PLAIN_CLOTHES else "tabard"


def words(livery):
    """For the description: "a red and gold tabard with the town's arms"."""
    kind = worn(livery)
    if kind is None:
        return ""
    if kind == "office":
        return regalia.words(livery["office"], livery["arms"])
    if kind == "group":
        if livery["sign"]["form"] == "badge":
            return "the round badge of the adventuring party"
        if livery.get("rank") in COMPANY_SASHES:
            main, second = colours(livery["arms"])
            if livery["rank"] == "captain":
                return f"a {WORDS[main]} and {WORDS[second]} sash in the company's colours, fringed in gold, with its arms"
            return f"a {WORDS[main]} and {WORDS[second]} sash in the company's colours, and its badge"
        return "the badge of the company"
    if kind == "badge":
        return "a small badge with the town's arms"
    main, second = colours(livery["arms"])
    edge = (", edged in gilt" if main != "or" else ", edged in silver") if livery.get("rank") in OFFICERS else ""
    return f"a {WORDS[main]} and {WORDS[second]} tabard with the town's arms{edge}"


def draw(s, livery):
    """The tabard (or badge) on the portrait's sheet s."""
    kind = worn(livery)
    if kind is None:
        return
    if kind == "office":
        regalia.draw(s, livery["office"], livery["arms"])
        return
    if kind == "group":
        _group(s, livery)
        return
    f = s.face
    base, n = f.neck_y, f.neck
    if kind == "badge":  # pinned on the left breast (the right of the picture)
        badge(s, livery["arms"], CX + n + 18, base + 84, 34, name="badge")
        return
    main, second = colours(livery["arms"])
    cloth_main, cloth_second = CLOTH[main], CLOTH[second]
    # From the shoulders down the front, a round neck, the sides open.
    half = [(0, base + 24), (n * 0.75, base + 18), (n + 8, base - 2), (n + 40, base + 6), (n + 54, base + 56), (n + 50, HEIGHT + 10)]
    right = [(CX + x, y) for x, y in half]
    d = smooth(mirror(right)[::-1][:-1] + right) + "Z"
    cloth(s, d, cloth_main, "livery", rough=True, folds=[[(CX + 36, base + 120), (CX + 40, HEIGHT)], [(CX - 44, base + 110), (CX - 40, HEIGHT)]])
    if livery.get("rank") in OFFICERS:  # a line of gilt (silver on gold) inside the band
        piping = GILT if main != "or" else "#d6dadc"
        s.path(d, stroke=tint(piping, 0.6), width=20, clip="livery")
        s.path(d, stroke=piping, width=18, clip="livery")
    s.path(d, stroke=tint(cloth_second, 0.5), width=14, clip="livery")  # a band of the second colour along the edge
    s.path(d, stroke=cloth_second, width=12, clip="livery")
    s.path(d, stroke=tint(cloth_main, 0.3), width=1.4)
    badge(s, livery["arms"], CX, base + 80, 66, name="tarms")


def _group(s, livery):
    """A mercenary company's badge (and its officers' sash), or an
    adventuring party's round badge, pinned on the left breast."""
    from .org_arms import draw_worn

    f = s.face
    base, n = f.neck_y, f.neck
    sign = livery["sign"]
    if sign["form"] == "banner" and livery.get("rank") in COMPANY_SASHES:
        captain = livery["rank"] == "captain"  # the arms in the sash's rosette, gold at its edges
        regalia.draw(s, {"kind": "sash", "grade": 3 if captain else 1, "variant": 0}, livery["arms"])
        if captain:
            return
    draw_worn(s, sign, livery.get("rank"), CX + n + 22, base + 76, 32 if sign["form"] == "banner" else 28)
