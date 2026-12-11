import pytest
from django.contrib.auth.models import Group

from accounts.roles import MODERATOR
from rules.models import Alignment, Deity, DeityRank, Domain, Source

pytestmark = pytest.mark.django_db


@pytest.fixture
def source(empty_rules):
    return Source.objects.create(
        name="System Reference Document 3.5", abbreviation="SRD", is_srd=True
    )


def _make_deity(source, name, slug):
    """Small helper so each test only states what it cares about."""
    return Deity.objects.create(
        name=name,
        slug=slug,
        source=source,
        rank=DeityRank.INTERMEDIATE,
        alignment=Alignment.LAWFUL_GOOD,
    )


def test_deities_and_domains_link_in_both_directions(source):
    war = Domain.objects.create(name="War", slug="war", source=source)
    law = Domain.objects.create(name="Law", slug="law", source=source)
    heironeous = _make_deity(source, "Heironeous", "heironeous")
    hextor = _make_deity(source, "Hextor", "hextor")

    heironeous.domains.add(war, law)
    hextor.domains.add(war)

    assert heironeous.domains.count() == 2
    # related_name="deities" lets the domain list its deities.
    assert set(war.deities.all()) == {heironeous, hextor}
    assert set(law.deities.all()) == {heironeous}


def test_new_deities_have_open_worship_by_default(source):
    deity = _make_deity(source, "Pelor", "pelor")

    assert deity.worship_style == "open"
    assert str(deity) == "Pelor"


def test_moderators_can_edit_deities_but_not_delete_them():
    group = Group.objects.get(name=MODERATOR)
    codenames = set(group.permissions.values_list("codename", flat=True))

    assert {"add_deity", "change_deity", "view_deity"} <= codenames
    assert {"add_domain", "change_domain", "view_domain"} <= codenames
    assert "delete_deity" not in codenames