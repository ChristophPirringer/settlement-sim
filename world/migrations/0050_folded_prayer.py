"""The personal item "Folded prayer to {deity}" (folded-prayer-to-deity) was
renamed "Folded prayer" (folded-prayer), with the deity moved into its
details. load_srd never deletes rows, so databases loaded before the rename
kept the old item, whose name showed "{deity}" on the person page. People
holding it get the new item, worded as generation words it now; the old row
goes."""

from django.db import migrations

OLD, NEW = "folded-prayer-to-deity", "folded-prayer"


def forwards(apps, schema_editor):
    Person = apps.get_model("world", "Person")
    PersonalItem = apps.get_model("rules", "PersonalItem")
    for person in Person.objects.exclude(personal_items=[]).select_related("deity").iterator():
        items = person.personal_items or []
        if not any(entry.get("slug") == OLD for entry in items):
            continue
        deity = person.deity.name if person.deity_id else ""
        changed = []
        for entry in items:
            if entry.get("slug") == OLD:
                detail = entry.get("detail") or ""
                if deity:
                    detail = f"{detail}, to {deity}" if detail.startswith("for ") else \
                        f"to {deity}, {detail}" if detail else f"to {deity}"
                entry = {**entry, "slug": NEW, "detail": detail}
            changed.append(entry)
        person.personal_items = changed
        person.save(update_fields=["personal_items"])
    PersonalItem.objects.filter(slug=OLD).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("world", "0049_secrets"),
        ("rules", "0043_spell_effects_and_rolls"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
