"""{% srd text %}: SRD text as HTML with links to spells and feats.

The view puts the linker in the context as "srd_linker" (rules/srd_text.py);
without one the text is still rendered, just without links.
"""
from django import template

from rules.srd_text import inline, render
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag(takes_context=True)
def srd(context, text, heading_level=3):
    return render(text, context.get("srd_linker"), heading_level)


@register.simple_tag(takes_context=True)
def srd_inline(context, text):
    """One line of SRD text, without a paragraph around it."""
    return mark_safe(inline(text or "", context.get("srd_linker")))
