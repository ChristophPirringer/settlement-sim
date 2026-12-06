from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from engine import progression
from .models import CharacterClass, ClassType, Deity, DeityRank, Race


@login_required
def race_list(request):
    # Only active entries are shown. select_related("source") fetches each
    # race's source in the same database query instead of one query per race.
    races = Race.objects.filter(is_active=True).select_related("source")
    return render(request, "rules/race_list.html", {"races": races})


@login_required
def race_detail(request, slug):
    # get_object_or_404 returns the row, or shows a 404 page if there is none.
    race = get_object_or_404(Race, slug=slug, is_active=True)
    return render(request, "rules/race_detail.html", {"race": race})


@login_required
def class_list(request):
    # One group per class type (NPC, PC, prestige), skipping empty groups.
    groups = []
    for value, label in ClassType.choices:
        classes = CharacterClass.objects.filter(class_type=value, is_active=True)
        if classes:
            groups.append((label, classes))
    return render(request, "rules/class_list.html", {"groups": groups})


@login_required
def class_detail(request, slug):
    cls = get_object_or_404(CharacterClass, slug=slug, is_active=True)

    # This is where the engine is used: the model stores labels such as
    # "medium", and the engine turns them into numbers for levels 1 to 20.
    rows = [
        {
            "level": level,
            "bab": progression.base_attack_bonus(level, cls.bab_progression),
            "fort": progression.base_save(level, cls.fort_progression),
            "ref": progression.base_save(level, cls.ref_progression),
            "will": progression.base_save(level, cls.will_progression),
        }
        for level in range(1, 21)
    ]
    return render(request, "rules/class_detail.html", {"cls": cls, "rows": rows})


@login_required
def deity_list(request):
    # One group per rank (greater, intermediate, ...), skipping empty groups.
    # prefetch_related loads all domain links in one extra query, instead
    # of one query per deity when the template lists each deity's domains.
    groups = []
    for value, label in DeityRank.choices:
        deities = (
            Deity.objects.filter(rank=value, is_active=True)
            .select_related("source")
            .prefetch_related("domains")
        )
        if deities:
            groups.append((label, deities))
    return render(request, "rules/deity_list.html", {"groups": groups})


@login_required
def deity_detail(request, slug):
    deity = get_object_or_404(
        Deity.objects.select_related("source").prefetch_related("domains"),
        slug=slug,
        is_active=True,
    )
    return render(request, "rules/deity_detail.html", {"deity": deity})