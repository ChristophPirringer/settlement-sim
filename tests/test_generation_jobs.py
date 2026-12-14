"""Generating a large settlement's people in the background (world/jobs.py),
and storing people in batches (world/generation.py, SAVE_BATCH)."""
import pytest
from django.urls import reverse

from rules.models import Race
from world import jobs
from world.generation import generate_people
from world.models import GenerationJob, Person, Settlement

pytestmark = pytest.mark.django_db


@pytest.fixture
def big(django_user_model, srd_loaded, monkeypatch, client):
    """A settlement that counts as large (the limit lowered for the test),
    its job run in the request's own thread."""
    monkeypatch.setattr(jobs, "GENERATION_LIMIT", 50)
    monkeypatch.setattr(jobs, "RUN_INLINE", True)
    owner = django_user_model.objects.create_user(username="lord", password="a-long-test-password-1")
    settlement = Settlement.objects.create(owner=owner, name="Greatport", population=120, seed=8)
    settlement.dominant_races.add(Race.objects.get(slug="human"))
    client.force_login(owner)
    return settlement


def test_a_large_settlement_is_generated_as_a_job(big, client):
    answer = client.post(reverse("world:people_generate", args=[big.pk]), HTTP_X_GENERATE_PROGRESS="1").json()
    assert answer == {"job": True}
    job = GenerationJob.objects.get(settlement=big)
    assert job.status == "done" and job.count == 120 and job.share == 1 and job.finished_at
    assert big.people.count() == 120
    state = client.get(reverse("world:people_generate_progress", args=[big.pk])).json()
    assert state["status"] == "done" and state["redirect"] == reverse("world:person_list", args=[big.pk])
    # Without JavaScript: back to the settlement page, which tells about it.
    response = client.post(reverse("world:people_generate", args=[big.pk]), {"confirm": "yes"})
    assert response.status_code == 302 and response.url == reverse("world:settlement_detail", args=[big.pk])
    html = client.get(response.url).content.decode()
    assert "generated in the background" in html


def test_a_job_whose_server_is_gone_is_interrupted_and_can_start_again(big, client):
    from django.utils import timezone

    GenerationJob.objects.create(settlement=big, status="running", process="another-process",
                                 started_at=timezone.now(), updated_at=timezone.now())
    state = client.get(reverse("world:people_generate_progress", args=[big.pk])).json()
    assert state["status"] == "interrupted" and "restarted" in state["error"]
    html = client.get(reverse("world:settlement_detail", args=[big.pk])).content.decode()
    assert "restarted" in html and "data-running" not in html
    jobs.start(big)
    assert GenerationJob.objects.get(settlement=big).status == "done"
    assert big.people.count() == 120


def test_a_failed_job_keeps_the_old_people_and_says_so(big, client, monkeypatch):
    jobs.start(big)
    before = sorted(big.people.values_list("index", "given_name"))

    def broken(settlement, progress=None):
        progress(0.5, "Halfway")
        raise RuntimeError("boom")

    monkeypatch.setattr(jobs, "generate_people", broken)
    jobs.start(big)
    job = GenerationJob.objects.get(settlement=big)
    assert job.status == "failed" and "unchanged" in job.error
    assert sorted(big.people.values_list("index", "given_name")) == before


def test_a_running_job_is_not_started_twice_and_the_page_follows_it(big, client):
    from django.utils import timezone

    class Alive:
        def is_alive(self):
            return True

    jobs.RUN_INLINE = False   # restored by monkeypatch in the fixture
    job = GenerationJob.objects.create(settlement=big, status="running", process=jobs.PROCESS, share=0.3,
                                       started_at=timezone.now(), updated_at=timezone.now())
    jobs._threads[big.pk] = Alive()
    try:
        assert jobs.start(big).pk == job.pk and big.people.count() == 0
        html = client.get(reverse("world:settlement_detail", args=[big.pk])).content.decode()
        assert "data-running" in html
        assert client.get(reverse("world:people_generate_progress", args=[big.pk])).json()["status"] == "running"
    finally:
        jobs._threads.pop(big.pk, None)


def links(settlement):
    """Who is whose mother, father, partner and workplace owner, by index."""
    index = dict(Person.records.filter(settlement=settlement).values_list("pk", "index"))
    return sorted(
        (p.index, index.get(p.mother_id), index.get(p.father_id), index.get(p.partner_id), p.given_name)
        for p in Person.records.filter(settlement=settlement)
    ), sorted((b.number, index.get(b.owner_id)) for b in settlement.businesses.all())


def test_small_batches_store_the_same_people(big, monkeypatch):
    generate_people(big)
    whole = links(big)
    monkeypatch.setattr("world.generation.SAVE_BATCH", 7)
    generate_people(big)
    assert links(big) == whole
    assert any(mother is not None for _i, mother, *_rest in whole[0])
