"""Cloth for the portraits (engine/portrait.py, engine/armour.py): a garment's
outline over neck and shoulders, its folds, light and weave. Pure Python."""
from .drawing import CX, HEIGHT, f_, mirror, mix, smooth, tint


def cloth(sheet, d, colour, name, rough=True, folds=()):
    """A piece of cloth with light, shade and folds."""
    s = sheet
    s.clip(name, d)
    s.defs.append(f'<linearGradient id="{s.id}{name}g" x1="0" y1="0" x2="1" y2="0.6"><stop offset="0" stop-color="{mix(colour, "#fff3da", 0.16)}"/>'
                  f'<stop offset="0.5" stop-color="{colour}"/><stop offset="1" stop-color="{tint(colour, 0.58)}"/></linearGradient>')
    s.path(d, fill=f"url(#{s.id}{name}g)")
    s.group(name)
    for fold in folds:
        line = smooth(fold)
        s.path(line, stroke=tint(colour, 0.42), width=7, opacity=0.50, blur=3)
        s.path(smooth([(x - 5, y - 1) for x, y in fold]), stroke=mix(colour, "#fff3da", 0.35), width=4, opacity=0.35, blur=3)
        s.path(line, stroke=tint(colour, 0.28), width=1, opacity=0.28)
    if rough:  # the weave
        lines = "".join(f"M{f_(40 + 8 * k + s.wobble(2))} {HEIGHT}l{f_(s.wobble(6))} -130" for k in range(42))
        s.path(lines, stroke=tint(colour, 0.5), width=0.6, opacity=0.16)
    s.end()
    s.path(d, stroke=tint(colour, 0.25), width=1.4, opacity=0.9)


def body(sheet, collar, dip, wide=0.0, bare=False):
    """The outline of a garment: from the edge of the neck over the shoulders
    and down, so that no skin shows beside it. collar: how wide the neckline
    is, dip: how low in front. bare: it leaves the base of the neck free."""
    f = sheet.face
    n, base = f.neck, f.neck_y
    side = f.over_shoulder(wide)
    if bare:
        side = [(n + collar, base + collar * 0.55 - 19)] + side[3:]
    neckline = [(0, base + dip), (n * 0.45 + collar * 0.4, base + dip * 0.80)] + ([] if bare else [(n + 5, base + dip * 0.12 - 4)]) + [side[0]]
    right = [(CX + x, y) for x, y in neckline]
    arm = [(CX + x, y) for x, y in side]
    d = (smooth(mirror(arm)[::-1]) + "L" + smooth(mirror(right)[::-1] + right[1:])[1:] + "L" + smooth(arm)[1:] + "Z")
    return right + arm[1:], d


def folds(sheet, *rows):
    """Folds given for the right half, mirrored with small differences."""
    out = []
    for row in rows:
        out.append([(CX + x + sheet.wobble(3), y + sheet.wobble(3)) for x, y in row])
        out.append([(CX - x + sheet.wobble(4), y + sheet.wobble(4)) for x, y in row])
    return out
