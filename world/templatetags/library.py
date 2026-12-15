"""{% saved_entries user kind as saved %}: the people and businesses saved
under the user's account, for the import boxes (world/library.py)."""
from django import template

from world import library

register = template.Library()


@register.simple_tag
def saved_entries(user, kind=""):
    return library.saved_entries(user, kind)
