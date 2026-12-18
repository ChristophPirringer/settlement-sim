from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import tutorial


def home(request):
    return render(request, "core/home.html")


@login_required
def tutorial_index(request):
    """The tutorial's contents, by group."""
    chapters = tutorial.chapters_for(request.user)
    groups = [(group, [row for row in chapters if row[2] == group]) for group in tutorial.GROUPS]
    return render(request, "core/tutorial/index.html", {"groups": [g for g in groups if g[1]]})


@login_required
def tutorial_chapter(request, slug):
    """One chapter; superadmin chapters are not found for anyone else."""
    found = tutorial.chapter(slug, request.user)
    if not found:
        raise Http404
    chapters = tutorial.chapters_for(request.user)
    at = chapters.index(found)
    return render(request, f"core/tutorial/{slug}.html", {
        "chapter": found, "chapters": chapters, "shots": tutorial.shots(slug),
        "previous": chapters[at - 1] if at else None, "next": chapters[at + 1] if at + 1 < len(chapters) else None,
    })


@login_required
@require_POST
def tutorial_example(request):
    """Open a page of the user's copy of the example town (to: a name in
    EXAMPLE_PAGES), making the town with its people first if they have none."""
    to = request.POST.get("to", "settlement")
    if to not in tutorial.EXAMPLE_PAGES:
        raise Http404
    return redirect(tutorial.example_url(to, tutorial.example_town(request.user)))
