from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

pytestmark = pytest.mark.django_db


def test_show_weights_prints_a_table(srd_loaded):
    out = StringIO()  # captures what the command prints

    call_command("show_weights", "--set", "militarization=100", stdout=out)

    text = out.getvalue()
    assert "commoner" in text
    assert "warrior" in text


def test_show_weights_rejects_bad_input(srd_loaded):
    with pytest.raises(CommandError):
        call_command("show_weights", "--set", "coolness=5")