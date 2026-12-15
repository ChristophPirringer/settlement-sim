"""{% map_symbol key %}: a symbol of the town map (rules/map_symbols.py) as a
small inline SVG; nothing for an unknown or empty key."""
from django import template
from django.utils.html import format_html

from rules.map_symbols import symbol_path

register = template.Library()


@register.simple_tag
def map_symbol(key):
    path = symbol_path(key)
    if not path:
        return ""
    return format_html('<svg class="legend-icon" viewBox="0 0 10 10" aria-hidden="true">'
                       '<path fill-rule="evenodd" d="{}"/></svg>', path)
