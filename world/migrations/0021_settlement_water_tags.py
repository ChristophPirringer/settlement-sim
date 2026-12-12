"""Settlements saved with the old plain "water" tag get "river" instead.

"water" is now derived from the water tags (river, lake, coastal, delta,
oasis) and no longer chosen.
"""
from django.db import migrations

WATER_TAGS = {"river", "lake", "coastal", "delta", "oasis"}


def forwards(apps, schema_editor):
    Settlement = apps.get_model("world", "Settlement")
    for settlement in Settlement.objects.all():
        tags = list(settlement.tags or [])
        if "water" not in tags:
            continue
        tags.remove("water")
        if not set(tags) & WATER_TAGS:
            tags.append("river")
        settlement.tags = tags
        settlement.save(update_fields=["tags"])


class Migration(migrations.Migration):
    dependencies = [("world", "0020_business_name")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
