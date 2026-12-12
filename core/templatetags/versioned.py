"""{% versioned_static "css/site.css" %}: the static URL with ?v=<file's
modification time>, so browsers fetch a stylesheet again when it changes
instead of keeping an old copy."""
from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def versioned_static(path):
    url = static(path)
    found = finders.find(path)
    if not found:
        return url
    import os
    return f"{url}?v={int(os.path.getmtime(found))}"
