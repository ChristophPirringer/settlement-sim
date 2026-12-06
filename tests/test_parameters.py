import re

from engine.parameters import PARAMETERS


def test_slider_names_are_clean_identifiers():
    """Slider names are used as dictionary keys and in the database,
    so they must be lowercase words joined by underscores."""
    for name in PARAMETERS:
        assert re.fullmatch(r"[a-z]+(_[a-z]+)*", name), name

import re

import pytest

from engine.parameters import PARAMETERS, with_defaults


def test_slider_names_are_clean_identifiers():
    """Slider names are used as dictionary keys and in the database,
    so they must be lowercase words joined by underscores."""
    for name in PARAMETERS:
        assert re.fullmatch(r"[a-z]+(_[a-z]+)*", name), name


def test_with_defaults_fills_in_missing_sliders():
    values = with_defaults({"militarization": 90})

    assert values["militarization"] == 90
    assert values["wealth"] == 50  # untouched sliders are neutral
    assert set(values) == set(PARAMETERS)


def test_with_defaults_rejects_unknown_names():
    with pytest.raises(ValueError):
        with_defaults({"coolness": 80})


def test_with_defaults_rejects_values_out_of_range():
    with pytest.raises(ValueError):
        with_defaults({"wealth": 101})