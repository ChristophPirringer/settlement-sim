"""Shares in the summary tables: {{ count|percent:total }} gives " (12.3%)"."""
from django import template
from django.utils.formats import number_format
from django.utils.html import format_html

register = template.Library()


@register.filter
def percent(value, total):
    """The value's share of total as " (12.3%)" in a muted span; nothing
    without a total."""
    try:
        value, total = float(value), float(total)
    except (TypeError, ValueError):
        return ""
    if total <= 0:
        return ""
    return format_html(' <span class="muted share">({}%)</span>', number_format(value * 100 / total, 1))
