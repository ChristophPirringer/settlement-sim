"""The D&D 3.5 character record sheet as a filled-in PDF.

The blank sheet (settings.CHARACTER_SHEET_PDF, two pages, 702 x 891 points)
has no form fields, so the values are drawn at the positions of its boxes and
lines (measured from the PDF) on a second, transparent PDF that is laid over
the sheet. Coordinates below are PDF points from the top left of a page; the
drawing turns them around (PDF counts from the bottom).

Left empty on purpose: the player, wounds and nonlethal damage, temporary scores.
"""
import io
from pathlib import Path

from django.conf import settings
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, NameObject
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

from engine.character_sheet import sheet_skill_rows

PAGE_HEIGHT = 891
FONT = "Helvetica"
BOLD = "Helvetica-Bold"
# On page one, left, top, right, bottom: the logo with "Character Record Sheet"
# below it, and where a portrait goes in their place.
LOGO = (424, 104, 600, 160)
PORTRAIT = (424, 62, 588, 168)
PATH = {b"m", b"l", b"c", b"v", b"y", b"re", b"h"}
PAINT = {b"f", b"F", b"f*", b"S", b"s", b"B", b"B*", b"b", b"b*"}
SHOW_TEXT = {b"Tj", b"TJ", b"'", b'"'}


class SheetMissing(Exception):
    """The blank character sheet PDF is not where the settings say."""


def template_path():
    return Path(settings.CHARACTER_SHEET_PDF)


class _Page:
    """Drawing helpers in top-left coordinates."""

    def __init__(self, pdf):
        self.pdf = pdf

    def text(self, x, baseline, value, size=7, font=FONT, align="left", width=None):
        if value is None or value == "":
            return
        value = str(value)
        if width:
            # Shrink to fit the width, down to 4 points.
            while size > 4 and self.pdf.stringWidth(value, font, size) > width:
                size -= 0.25
        self.pdf.setFont(font, size)
        y = PAGE_HEIGHT - baseline
        if align == "center":
            self.pdf.drawCentredString(x, y, value)
        elif align == "right":
            self.pdf.drawRightString(x, y, value)
        else:
            self.pdf.drawString(x, y, value)

    def box(self, x0, top, x1, bottom, value, size=8, font=BOLD):
        """A value centred in a box."""
        if value is None or value == "":
            return
        height = bottom - top
        baseline = bottom - (height - size * 0.72) / 2
        self.text((x0 + x1) / 2, baseline, value, size, font, "center", width=(x1 - x0) - 2)

    def lines(self, x, first_baseline, step, count, width, values, size=6):
        """Values flowed onto ruled lines, one entry after another."""
        rows = []
        for value in values:
            rows += simpleSplit(str(value), FONT, size, width) or [""]
        for index, row in enumerate(rows[:count]):
            self.text(x, first_baseline + index * step, row, size, width=width)
        return rows[count:]


def _signed(number):
    return "" if number is None else f"{number:+d}"


def _number(number):
    return "" if number is None else str(number)


def render_sheet(person, sheet, feats, magic, equipment, settlement_name, looks=None, picture=None):
    """The filled-in sheet as PDF bytes. looks: world/looks.appearance,
    for height, weight, eyes, hair and skin. picture: the portrait (PIL), which
    takes the place of the logo. Raises SheetMissing without the blank sheet."""
    path = template_path()
    if not path.is_file():
        raise SheetMissing(str(path))
    overlay = io.BytesIO()
    pdf = canvas.Canvas(overlay, pagesize=(702, PAGE_HEIGHT))
    _page_one(_Page(pdf), person, sheet, looks)
    if picture:
        _portrait(pdf, picture)
    pdf.showPage()
    _page_two(_Page(pdf), person, sheet, feats, magic, equipment, settlement_name)
    pdf.showPage()
    pdf.save()

    drawn = PdfReader(io.BytesIO(overlay.getvalue()))
    writer = PdfWriter(clone_from=str(path))
    while len(writer.pages) > 2:
        writer.remove_page(len(writer.pages) - 1)
    if picture:
        _remove_drawn(writer, writer.pages[0], LOGO)
    for blank, values in zip(writer.pages, drawn.pages):
        blank.merge_page(values)
    writer.add_metadata({"/Title": f"{person.full_name} - D&D 3.5 character sheet"})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _portrait(pdf, picture):
    """As large as fits, centred, standing on the lower edge of its place."""
    left, top, right, bottom = PORTRAIT
    size = min((right - left) / picture.width, (bottom - top) / picture.height)
    width, height = picture.width * size, picture.height * size
    pdf.drawImage(ImageReader(picture), (left + right - width) / 2, PAGE_HEIGHT - bottom, width, height, mask="auto")


def _remove_drawn(writer, page, area):
    """Take out of a page what is drawn wholly inside an area (left, top,
    right, bottom, from the top left): filled or stroked paths, and text that
    is placed there."""
    left, top, right, bottom = area
    content = ContentStream(page.get_contents(), writer)

    def inside(x, y):
        return left <= x <= right and top <= PAGE_HEIGHT - y <= bottom

    kept, path, points, matrix, saved, hidden = [], [], [], (1, 0, 0, 1, 0, 0), [], False

    def placed(x, y):
        a, b, c, d, e, f = matrix
        return x * a + y * c + e, x * b + y * d + f

    for operands, operator in content.operations:
        if operator in PATH:
            values = [float(v) for v in operands]
            if operator == b"re":
                x, y, width, height = values
                points += [placed(x, y), placed(x + width, y + height)]
            else:
                points += [placed(x, y) for x, y in zip(values[::2], values[1::2])]
            path.append((operands, operator))
            continue
        if path:
            # Its painting follows (or a clip, which stays).
            if not (operator in PAINT and all(inside(x, y) for x, y in points)):
                kept += path + [(operands, operator)]
            path, points = [], []
            continue
        if operator == b"q":
            saved.append(matrix)
        elif operator == b"Q" and saved:
            matrix = saved.pop()
        elif operator == b"cm":
            a, b, c, d, e, f = (float(v) for v in operands)
            g, h, i, j, k, m = matrix
            matrix = (a * g + b * i, a * h + b * j, c * g + d * i, c * h + d * j, e * g + f * i + k, e * h + f * j + m)
        elif operator == b"Tm":
            hidden = inside(*placed(float(operands[4]), float(operands[5])))
        elif operator == b"BT":
            hidden = False
        if not (hidden and operator in SHOW_TEXT):
            kept.append((operands, operator))
    content.operations = kept
    page[NameObject("/Contents")] = writer._add_object(content)


def _page_one(page, person, sheet, looks=None):
    # Header: name, class and level, race, alignment, deity, size, age, gender.
    page.text(80, 115.8, person.full_name, 9, width=163)
    page.text(80, 135.2, person.class_label, 8, width=165)
    page.text(252, 135.2, person.race.name, 8, width=58)
    page.text(314.5, 135.2, person.get_alignment_display() if person.alignment else "", 6.5, width=52)
    page.text(370, 135.2, person.deity.name if person.deity else "", 7, width=50)
    page.text(80, 154.6, person.race.get_size_display(), 7, width=36)
    page.text(121, 154.6, person.age, 7, width=34)
    page.text(163, 154.6, person.get_sex_display(), 7, width=36)
    if looks:
        for x, width, key in ((205, 42, "height_ft"), (252, 37, "weight_lb"), (293, 41, "eyes"), (338, 41, "hair_word"), (382.5, 38, "skin")):
            page.text(x, 154.6, looks[key], 7, width=width)

    # Abilities: score and modifier; with magic items, the temporary columns.
    for row, ability in zip((185.9, 202.5, 219.1, 235.8, 252.4, 269.0), sheet["abilities"]):
        page.box(123.7, row, 142.9, row + 12.6, ability["score"])
        page.box(149.5, row, 168.7, row + 12.6, _signed(ability["modifier"]))
        if ability["temp_score"]:
            page.box(176.3, row + 0.5, 193.7, row + 12.1, ability["temp_score"])
            page.box(203.0, row + 0.5, 220.5, row + 12.1, _signed(ability["temp_modifier"]))

    # Hit points, speed, armor class and its parts, touch, flat-footed.
    page.box(270.0, 185.9, 289.2, 198.5, sheet["hp"])
    page.box(494.6, 185.9, 591.8, 198.5, f"{sheet['speed']} ft.")
    ac = sheet["ac"]
    page.box(270.0, 202.5, 289.2, 215.1, ac["total"])
    for (x0, x1), value in zip(((324.7, 343.9), (356.1, 375.8), (388.2, 407.4), (419.8, 439.0),
                                (451.4, 470.6), (483.0, 502.2), (514.6, 533.8)),
                               (ac["armor"], ac["shield"], ac["dex"], ac["size"], ac["natural"],
                                ac["deflection"], ac["misc"])):
        page.box(x0, 202.1, x1, 214.7, value)
    page.box(270.0, 235.6, 289.2, 248.1, ac["touch"])
    page.box(352.4, 235.6, 371.6, 248.1, ac["flat_footed"])

    # Initiative.
    initiative = sheet["initiative"]
    page.box(294.9, 260.3, 314.1, 272.9, _signed(initiative["total"]))
    page.box(322.1, 260.3, 341.3, 272.9, _signed(initiative["dex"]))
    page.box(349.3, 260.3, 368.5, 272.9, _signed(initiative["misc"]) if initiative["misc"] else "")

    # Saving throws.
    for top, save in zip((302.2, 318.8, 335.5), sheet["saves"]):
        bottom = top + 12.6
        page.box(156.0, top, 175.2, bottom, _signed(save["total"]))
        page.box(182.8, top, 202.0, bottom, _signed(save["base"]))
        page.box(209.7, top, 228.9, bottom, _signed(save["ability"]))
        page.box(236.5, top, 255.7, bottom, _signed(save["magic"]) if save["magic"] else "")
        page.box(262.4, top, 281.6, bottom, _signed(save["misc"]) if save["misc"] else "")
    page.lines(317, 300, 7, 7, 52, sheet.get("conditional", ()), size=4.5)

    # Base attack bonus, spell resistance, grapple.
    page.box(221.3, 362.3, 250.0, 374.8, sheet["bab_text"], size=7)
    grapple = sheet["grapple"]
    page.box(175.9, 388.1, 200.4, 400.7, _signed(grapple["total"]))
    page.box(213.7, 388.1, 242.9, 400.7, _signed(grapple["bab"]))
    page.box(255.7, 388.1, 274.9, 400.7, _signed(grapple["str"]))
    page.box(289.0, 388.1, 308.2, 400.7, _signed(grapple["size"]))

    # Five attack blocks.
    for top, attack in zip((427.6, 501.6, 575.6, 649.5, 723.5), sheet["attacks"]):
        values = top + 8.3
        page.box(81.6, values, 189.1, values + 16.6, attack["name"], size=7.5)
        page.box(189.1, values, 272.2, values + 16.6, attack["attack"], size=8)
        page.box(272.2, values, 322.1, values + 16.6, attack["damage"], size=7.5)
        page.box(322.1, values, 371.5, values + 16.6, attack["critical"], size=7.5)
        second = top + 33.3
        page.box(81.1, second, 114.3, second + 16.6, attack["range"], size=6.5)
        page.box(114.3, second, 159.5, second + 16.6, attack["type"], size=6.5)
        page.box(159.5, second, 371.5, second + 16.6, attack["notes"], size=6, font=FONT)
        if attack["ammunition"]:
            ammo = attack["ammunition"]
            page.text(125, top + 60.0, f"{ammo['name']} x{ammo['count']}", 5.5, width=75)

    # Skills: maximum ranks, then one row per skill of the sheet.
    page.box(566.3, 235.5, 576.0, 246.2, person.level + 3, size=6)
    page.box(577.5, 235.5, 590.6, 246.2, _half(person.level + 3), size=6)
    for index, (label, row) in enumerate(sheet_skill_rows(sheet["skills"])):
        top = 269.6 + index * 10.2
        baseline = top + 7.6
        if row is None:
            continue
        if row["class_skill"]:
            page.text(382.1, top + 8.0, "x", 6, BOLD, "center")
        if label in ("Craft", "Knowledge", "Perform", "Profession"):
            subject = row["name"][len(label) + 2:-1]
            page.text(474, baseline - 0.6, subject, 5, align="right", width=50)
        elif label == "":
            page.text(389, baseline, row["name"], 6, width=78)
            page.text(480, baseline, row["ability"], 6)
        page.box(499.8, top, 519.3, top + 9.7, _signed(row["total"]), size=7)
        page.text(535.0, baseline, _signed(row["modifier"]), 6, align="center")
        page.text(557.6, baseline, f"{row['ranks']:g}", 6, align="center")
        if row["misc"]:
            page.text(580.5, baseline, _signed(row["misc"]), 6, align="center")


def _half(value):
    return f"{value / 2:g}"


def _page_two(page, person, sheet, feats, magic, equipment, settlement_name):
    page.text(110, 131.0, settlement_name, 8, width=250)
    # Experience: the least a character of this level has (3.5 table).
    level = person.level
    page.box(108.1, 148.0, 361.7, 163.4, f"{level * (level - 1) * 500:,}", size=8, font=FONT)

    armor = sheet["armor"]
    if armor:
        page.box(108.2, 208.3, 215.8, 224.9, armor["name"], size=7)
        page.box(215.8, 208.3, 258.3, 224.9, armor["type"], size=6.5, font=FONT)
        page.box(258.3, 208.3, 322.0, 224.9, f"+{armor['bonus']}")
        page.box(322.0, 208.3, 361.6, 224.9, _number(armor["max_dex"]) or "—")
        page.box(108.2, 233.2, 157.6, 249.8, armor["check_penalty"])
        page.box(157.6, 233.2, 207.7, 249.8, f"{armor['spell_failure']}%")
        page.box(207.7, 233.2, 240.7, 249.8, f"{armor['speed']} ft." if armor["speed"] else "—", size=7)
        page.box(240.7, 233.2, 274.0, 249.8, f"{armor['weight']:g} lb.", size=7)
        page.box(274.0, 233.2, 361.6, 249.8, armor["properties"], size=6.5, font=FONT)
    shield = sheet["shield"]
    if shield:
        page.box(108.2, 268.7, 207.5, 285.3, shield["name"], size=7)
        page.box(207.5, 268.7, 260.0, 285.3, f"+{shield['bonus']}")
        page.box(260.0, 268.7, 293.9, 285.3, f"{shield['weight']:g} lb.", size=7)
        page.box(293.9, 268.7, 361.6, 285.3, shield["check_penalty"])
        page.box(108.2, 293.7, 159.3, 310.3, f"{shield['spell_failure']}%")
        page.box(159.3, 293.7, 361.6, 310.3, shield["properties"], size=6.5, font=FONT)
    for top, item in zip((329.2, 364.7), sheet["protective"]):
        page.box(108.2, top, 207.5, top + 16.6, item["name"], size=6.5)
        page.box(207.5, top, 244.2, top + 16.6, _signed(item["ac"]) if item["ac"] else "")
        page.box(244.2, top, 272.6, top + 16.6, f"{item['weight']:g}" if item["weight"] else "", size=7)
        page.box(272.6, top, 361.6, top + 16.6, item["properties"], size=5.5, font=FONT)

    # Other possessions: 17 rows on the left, 16 on the right; then the
    # personal items, if there is room.
    rows = [(f"{p['name']}" + (f" x{p['count']}" if p["count"] > 1 else ""),
             f"{p['weight']:g}" if p["weight"] else "") for p in sheet["possessions"]]
    rows += [(item["item"].name if item["item"] else item["slug"], "") for item in equipment["personal"]]
    lines = [405.4 + 13.9 * n for n in range(18)]
    slots = [(108.2, 200.7, 217.6, 234.4, top) for top in lines[:17]]
    slots += [(234.4, 328.6, 345.6, 361.6, top) for top in lines[:16]]
    for (x0, x1, w0, w1, top), (name, weight) in zip(slots, rows):
        page.text(x0 + 2, top + 9.8, name, 6, width=x1 - x0 - 4)
        page.box(w0, top, w1, top + 13.9, weight, size=5.5, font=FONT)
    page.box(329.2, 628.7, 361.6, 642.0, f"{sheet['weight']:g}", size=7)
    loads = sheet["loads"]
    for (x0, x1), value in zip(((127.2, 157.8), (164.3, 194.9), (201.4, 232.0), (238.5, 269.1),
                                (275.5, 306.1), (312.6, 343.2)),
                               (loads["light"], loads["medium"], loads["heavy"], loads["over_head"],
                                loads["off_ground"], loads["drag"])):
        page.box(x0, 652.8, x1, 668.3, value, size=7)
    money = sheet["money"]
    for top, key in ((718.1, "cp"), (731.2, "sp"), (744.4, "gp"), (757.6, "pp")):
        page.text(138, top + 5.6, f"{money[key]:,}", 7)

    # Feats, special abilities, languages.
    feat_names = [(row["feat"].name if row["feat"] else row["slug"])
                  + (f" ({row['choice']})" if row["choice"] else "") for row in feats]
    page.lines(372, 145.6, 13.9, 12, 96, feat_names, size=6)
    specials = [f"{a['name']}" for a in sheet["special_abilities"]]
    page.lines(372, 340.2, 13.9, 23, 96, specials, size=6)
    page.lines(372, 701.8, 13.9, 6, 96, [", ".join(sheet["languages"])], size=6)

    # Spells.
    spells = sheet["spells"]
    if spells and magic:
        domains = ", ".join(domain.name for domain in magic.get("domains") or ())
        page.text(486, 152.0, domains, 5.5, width=135)
        _spell_lines(page, magic)
        page.box(585.6, 517.0, 605.4, 529.4, _signed(spells["modifier"]), size=7)
        rows = {row["level"]: row for row in spells["rows"]}
        for level, top in enumerate((614.6, 631.0, 647.4, 663.8, 680.3, 696.7, 713.1, 729.5, 745.9, 762.3)):
            row = rows[level]
            if row["per_day"] is None:
                continue
            bottom = top + 12.7
            page.box(484.0, top, 503.3, bottom, _number(row["known"]), size=7)
            page.box(511.6, top, 530.9, bottom, row["dc"], size=7)
            per_day = row["per_day"] + (row["domain"] or 0)
            page.box(575.0, top, 594.3, bottom, f"{per_day}" + ("*" if row["domain"] else ""), size=7)
            if level:
                page.box(602.6, top, 621.9, bottom, row["bonus"], size=7)
    if magic and magic.get("kind") == "arcane":
        page.box(587.4, 544.5, 606.6, 557.7, sheet["spell_failure"] or "0", size=7)


# The ruled spell lines of page 2 by spell level: the first line carries the
# level label ("0:", "1st:"), the others are plain lines.
SPELL_LINES = {
    0: [158.1, 164.7, 171.3, 177.8, 184.4, 191.0],
    1: [197.6, 204.2, 210.7, 217.3, 223.9, 230.5, 237.1, 243.7],
    2: [250.2, 256.8, 263.4, 270.0, 276.6, 283.1, 289.7],
    3: [296.3, 302.9, 309.5, 316.1, 322.6, 329.2, 335.8],
    4: [342.4, 349.0, 355.5, 362.1, 368.7, 375.3],
    5: [381.9, 388.4, 395.0, 401.6, 408.2],
    6: [414.8, 421.4, 427.9, 434.5, 441.1],
    7: [447.7, 454.3, 460.8, 467.4],
    8: [474.0, 480.6, 487.2],
    9: [493.8, 500.3],
}


def _spell_lines(page, magic):
    book = magic.get("known") or magic.get("spellbook") or []
    for level, spells in book:
        tops = SPELL_LINES.get(level)
        if not tops:
            continue
        names = ", ".join(spell.name for spell in spells)
        rows = simpleSplit(names, FONT, 4.5, 120) if names else []
        for index, (top, row) in enumerate(zip(tops, rows)):
            page.text(497 if index == 0 else 486, top + 4.3, row, 4.5, width=124 if index else 122)
