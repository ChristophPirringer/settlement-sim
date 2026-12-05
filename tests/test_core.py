from django.urls import reverse


def test_home_page_loads(client):
    response = client.get(reverse("core:home"))

    assert response.status_code == 200
    assert "Settlement Simulator" in response.content.decode()