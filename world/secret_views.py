"""The secrets on a person's page: edit, delete, draw one more or all again
(world/secrets.py)."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from .models import Person, Secret, Settlement
from .secrets import add_secret, can_have_secrets, edit_values, redraw_secrets, save_edit

TEXT_LENGTH = 1000


class SecretForm(forms.Form):
    severity = forms.ChoiceField(label=gettext_lazy("How serious"), choices=Secret.Severity.choices)
    text = forms.CharField(label=gettext_lazy("Secret"), max_length=TEXT_LENGTH,
                           widget=forms.Textarea(attrs={"rows": 3}))
    knows = forms.CharField(label=gettext_lazy("Who knows"), max_length=TEXT_LENGTH, required=False,
                            widget=forms.Textarea(attrs={"rows": 2}))
    consequence = forms.CharField(label=gettext_lazy("If it came out"), max_length=TEXT_LENGTH, required=False,
                                  widget=forms.Textarea(attrs={"rows": 2}))


def _person(request, pk, number):
    settlement = get_object_or_404(Settlement, pk=pk, owner=request.user)
    person = get_object_or_404(Person.objects.select_related(
        "race", "character_class", "profession", "partner", "deity", "organization"), settlement=settlement,
        index=number - 1)
    person.settlement = settlement
    return settlement, person


def _back(settlement, person):
    return redirect(f"{person_url(settlement, person)}?shown=secrets#secrets")


def person_url(settlement, person):
    return reverse("world:person_detail", args=[settlement.pk, person.number])


@login_required
def secret_edit(request, pk, number, secret):
    settlement, person = _person(request, pk, number)
    found = get_object_or_404(Secret, person=person, number=secret)
    found.person = person
    form = SecretForm(request.POST or None, initial=edit_values(found))
    if request.method == "POST" and form.is_valid():
        save_edit(found, form.cleaned_data)
        messages.success(request, _("The secret was saved."))
        return _back(settlement, person)
    return render(request, "world/secret_edit.html", {
        "settlement": settlement, "person": person, "secret": found, "form": form})


@login_required
@require_POST
def secret_delete(request, pk, number, secret):
    settlement, person = _person(request, pk, number)
    get_object_or_404(Secret, person=person, number=secret).delete()
    messages.success(request, _("The secret was removed."))
    return _back(settlement, person)


@login_required
@require_POST
def secret_add(request, pk, number):
    settlement, person = _person(request, pk, number)
    if can_have_secrets(person) and add_secret(person) is None:
        messages.info(request, _("There are no more secrets that fit this person."))
    return _back(settlement, person)


@login_required
@require_POST
def secrets_redraw(request, pk, number):
    settlement, person = _person(request, pk, number)
    if can_have_secrets(person):
        redraw_secrets(person)
        messages.success(request, _("The secrets were drawn again."))
    return _back(settlement, person)
