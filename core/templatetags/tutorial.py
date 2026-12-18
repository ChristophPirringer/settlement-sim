"""{% shot shots.name "description" %}<li>…</li>{% endshot %}: a tutorial
screenshot with its numbered marks and, beside or below it, the legend
whose lines are between the tags (one per mark, in order). The numbers run
on through a chapter (core/tutorial.py, shots)."""
from django import template
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

register = template.Library()


class ShotNode(template.Node):
    def __init__(self, shot, alt, nodelist):
        self.shot, self.alt, self.nodelist = shot, alt, nodelist

    def render(self, context):
        return render_to_string("core/tutorial/_shot.html", {
            "shot": self.shot.resolve(context), "alt": self.alt.resolve(context),
            "legend": mark_safe(self.nodelist.render(context)),
        })


@register.tag
def shot(parser, token):
    bits = token.split_contents()
    if len(bits) != 3:
        raise template.TemplateSyntaxError('Use {% shot shots.name "description" %} … {% endshot %}.')
    nodelist = parser.parse(("endshot",))
    parser.delete_first_token()
    return ShotNode(parser.compile_filter(bits[1]), parser.compile_filter(bits[2]), nodelist)
