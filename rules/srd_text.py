"""Turns the SRD text in the data files into safe HTML with links.

The SRD text is Markdown with a few HTML tables in it. Only what the data
uses is supported: paragraphs, "#" headings, "- " lists, _italic_,
**bold**, [text](https://...) links, backslash escapes and the table tags
in ALLOWED_TAGS (their attributes are dropped). Everything else is escaped,
so the text can never add its own markup or scripts.

Links to other entries are added on the way:
- an italic spell name ("_fireball_", "_cure light wounds_") links to the spell;
- a feat name written as in the rules ("Weapon Focus", "Power Attack") links
  to the feat.
"""
import copy
import re
from functools import lru_cache

from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import mark_safe

ALLOWED_TAGS = {"table", "caption", "thead", "tbody", "tr", "th", "td", "sup", "br", "i"}

# Feat names that are also ordinary words at the start of a sentence.
UNLINKED_FEATS = {"Run"}

_TAG = re.compile(r"<(/?)([a-zA-Z0-9]+)[^>]*>")
_INLINE = re.compile(
    r"(\*\*.+?\*\*"                          # **bold**
    r"|(?<![\w\\])_[^_\n]+?_(?!\w)"          # _italic_
    r"|\[[^\]\n]+\]\(https?://[^)\s]+\))"    # [text](https://...)
)
_ESCAPED = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|])")


class Linker:
    """Finds the page of a spell or feat named in the text."""

    def __init__(self, spells=(), feats=()):
        # spells and feats: (name, slug) pairs.
        self.spells = {}
        for name, slug in spells:
            for alias in _spell_aliases(name):
                self.spells.setdefault(alias, slug)
        self.feats = {name: slug for name, slug in feats if name not in UNLINKED_FEATS}
        names = sorted(self.feats, key=len, reverse=True)
        self.feat_pattern = (
            re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, names)) + r")(?![\w-])")
            if names else None
        )
        self.skip = None  # the url of the page being shown: never linked to itself

    def for_page(self, url):
        """A copy that does not link to the page at url (the page being shown)."""
        linker = copy.copy(self)
        linker.skip = url
        return linker

    def spell_url(self, text):
        key = text.lower().strip(" .,;:!?")
        slug = self.spells.get(key) or (key.endswith("s") and self.spells.get(key[:-1]))
        return reverse("rules:spell_detail", args=[slug]) if slug else ""

    def feat_url(self, name):
        return reverse("rules:feat_detail", args=[self.feats[name]])


def _spell_aliases(name):
    """"Dispel Magic, Greater" is also written "greater dispel magic"."""
    lower = name.lower()
    aliases = [lower]
    if ", " in lower:
        base, _, prefix = lower.partition(", ")
        aliases.append(f"{prefix} {base}")
    if "/" in lower:
        aliases.extend(part.strip() for part in lower.split("/"))
    return aliases


@lru_cache(maxsize=1)
def _cached_linker(spell_count, feat_count, spell_max, feat_max):
    from .models import Feat, Spell

    return Linker(
        Spell.objects.filter(is_active=True).values_list("name", "slug"),
        Feat.objects.filter(is_active=True).values_list("name", "slug"),
    )


def default_linker():
    """The linker for everything in the database, rebuilt when that changes."""
    from django.db.models import Count, Max

    from .models import Feat, Spell

    spells = Spell.objects.filter(is_active=True).aggregate(n=Count("id"), m=Max("updated_at"))
    feats = Feat.objects.filter(is_active=True).aggregate(n=Count("id"), m=Max("updated_at"))
    return _cached_linker(spells["n"], feats["n"], spells["m"], feats["m"])


def _link(url, html, skip):
    return html if not url or url == skip else f'<a href="{url}">{html}</a>'


def _plain(text, linker):
    """Escaped text with feat names linked."""
    text = _ESCAPED.sub(r"\1", text)
    if not linker or not linker.feat_pattern:
        return escape(text)
    out = []
    for index, piece in enumerate(linker.feat_pattern.split(text)):
        if index % 2:
            out.append(_link(linker.feat_url(piece), escape(piece), linker.skip))
        else:
            out.append(escape(piece))
    return "".join(out)


def inline(text, linker=None):
    """One line or cell of text as HTML (not marked safe)."""
    out = []
    for index, piece in enumerate(_INLINE.split(text)):
        if not index % 2:
            out.append(_plain(piece, linker))
        elif piece.startswith("**"):
            out.append(f"<strong>{inline(piece[2:-2], linker)}</strong>")
        elif piece.startswith("["):
            label, _, url = piece[1:-1].partition("](")
            out.append(f'<a href="{escape(url)}" rel="noopener">{_plain(label, None)}</a>')
        else:
            inner = piece[1:-1]
            url = linker.spell_url(inner) if linker else ""
            html = _link(url, _plain(inner, None), linker.skip if linker else None)
            out.append(f"<em>{html}</em>")
    return "".join(out)


def _table(block, linker):
    """An HTML table from the data with only the allowed tags, attributes dropped."""
    out = []
    position = 0
    for match in _TAG.finditer(block):
        out.append(inline(block[position:match.start()].strip("\n"), linker))
        closing, tag = match.group(1), match.group(2).lower()
        if tag in ALLOWED_TAGS:
            out.append(f"<{closing}{tag}>")
        else:
            out.append(escape(match.group(0)))
        position = match.end()
    out.append(inline(block[position:], linker))
    return '<div class="table-scroll">' + "".join(out) + "</div>"


def render(text, linker=None, heading_level=3):
    """The whole text as safe HTML. Headings start at heading_level."""
    if not text:
        return mark_safe("")
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    html = []
    for block in blocks:
        block = block.strip("\n")
        if block.lstrip().startswith("<table"):
            html.append(_table(block, linker))
            continue
        heading = re.match(r"(#+)\s+(.*)", block)
        if heading and "\n" not in block:
            level = min(6, heading_level + len(heading.group(1)) - 1)
            html.append(f"<h{level}>{inline(heading.group(2), linker)}</h{level}>")
            continue
        lines = block.split("\n")
        if all(re.match(r"\s*- ", line) for line in lines):
            items = "".join(f"<li>{inline(line.split('- ', 1)[1], linker)}</li>" for line in lines)
            html.append(f"<ul>{items}</ul>")
            continue
        html.append("<p>" + "<br>".join(inline(line, linker) for line in lines) + "</p>")
    return mark_safe("\n".join(html))
