from django.urls import reverse


def test_home_page_loads(client):
    response = client.get(reverse("core:home"))

    assert response.status_code == 200
    assert "Settlement Simulator" in response.content.decode()

def test_the_icons_are_valid_xml():
    """A browser shows nothing of an SVG file that is not."""
    from pathlib import Path
    from xml.dom import minidom
    icons = list((Path(__file__).parents[1] / "static" / "img").glob("*.svg"))
    assert icons
    for icon in icons:
        minidom.parse(str(icon))
