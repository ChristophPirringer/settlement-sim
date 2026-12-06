import re

from engine.parameters import PARAMETERS


def test_slider_names_are_clean_identifiers():
    """Slider names are used as dictionary keys and in the database,
    so they must be lowercase words joined by underscores."""
    for name in PARAMETERS:
        assert re.fullmatch(r"[a-z]+(_[a-z]+)*", name), name