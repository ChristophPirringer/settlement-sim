"""Generating the people of a large settlement in the background.

A large city (more than GENERATION_LIMIT inhabitants) takes minutes, longer
than a browser waits for a page. So its people are made in a thread of the
server process, not in the request: the request starts the job and
returns, the page asks for the progress (world/views.py,
people_generate_progress) and can be closed and opened again at any time.

The job's state is kept in the database (GenerationJob) and its latest
progress in the cache: the job writes its progress to the database only
outside the transaction that stores the people, since that transaction is
invisible to other requests until it ends. Saving is atomic: a job that
fails or is cut off leaves the old people as they were.

A job belongs to one server process. If that process is gone (the server
was restarted), the job is shown as interrupted and can be started again.
This assumes one server process, as the progress cache already does (the
default local-memory cache); see docs/generator-design.md.
"""
import logging
import threading
import time
import uuid

from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from django.utils.translation import gettext as _

from .generation import GENERATION_LIMIT, GenerationError, generate_people
from .models import GenerationJob, Settlement

logger = logging.getLogger(__name__)

PROCESS = uuid.uuid4().hex     # this server process
RUN_INLINE = False             # tests: run the job in the request's own thread
WRITE_EVERY = 2.0              # seconds between progress writes to the database
CACHE_SECONDS = 3600
_threads = {}                  # settlement pk -> the running thread
_lock = threading.Lock()


def in_background(settlement):
    """Whether this settlement's people are made in the background."""
    return settlement.population > GENERATION_LIMIT


def progress_key(settlement_pk):
    return f"generation-progress-{settlement_pk}"


def _alive(job):
    if RUN_INLINE:
        return False
    thread = _threads.get(job.settlement_id)
    return job.process == PROCESS and thread is not None and thread.is_alive()


def running():
    """Whether any city is being generated in this process."""
    return any(thread.is_alive() for thread in list(_threads.values()))


def current_job(settlement):
    """The settlement's latest job, with a running job whose process is gone
    marked as interrupted; None if it never had one."""
    job = GenerationJob.objects.filter(settlement=settlement).first()
    if job and job.status == GenerationJob.Status.RUNNING and not _alive(job):
        job.status = GenerationJob.Status.INTERRUPTED
        job.error = _("The generation was interrupted (the server was restarted). Start it again.")
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error", "finished_at"])
    return job


def state(settlement):
    """What the progress view needs: {"status", "share", "text", "error",
    "count"}; status "none" without a job."""
    job = current_job(settlement)
    if job is None:
        return {"status": "none", "share": 0, "text": ""}
    result = {"status": job.status, "share": job.share, "text": job.text, "error": job.error,
              "count": job.count}
    if job.status == GenerationJob.Status.RUNNING:
        fresh = cache.get(progress_key(settlement.pk))
        if fresh:
            result.update(share=fresh["share"], text=fresh["text"])
    return result


def start(settlement):
    """Start making the settlement's people in the background, unless a job
    is already running. Returns the job."""
    with _lock:
        job = current_job(settlement)
        if job and job.status == GenerationJob.Status.RUNNING:
            return job
        now = timezone.now()
        job, _created = GenerationJob.objects.update_or_create(settlement=settlement, defaults={
            "status": GenerationJob.Status.RUNNING, "share": 0, "text": _("Starting"), "error": "",
            "count": None, "process": PROCESS, "started_at": now, "updated_at": now, "finished_at": None})
        cache.delete(progress_key(settlement.pk))
        if RUN_INLINE:
            _run(settlement.pk, inline=True)
            job.refresh_from_db()
            return job
        thread = threading.Thread(target=_run, args=(settlement.pk,), daemon=True,
                                  name=f"generate-people-{settlement.pk}")
        _threads[settlement.pk] = thread
        thread.start()
    return job


def _finish(pk, **fields):
    GenerationJob.objects.filter(settlement_id=pk).update(
        updated_at=timezone.now(), finished_at=timezone.now(), **fields)


def _run(pk, inline=False):
    last = [0.0]

    def progress(share, text):
        cache.set(progress_key(pk), {"share": share, "text": text}, CACHE_SECONDS)
        if not connection.in_atomic_block and time.monotonic() - last[0] >= WRITE_EVERY:
            last[0] = time.monotonic()
            GenerationJob.objects.filter(settlement_id=pk).update(share=share, text=text,
                                                                 updated_at=timezone.now())

    try:
        settlement = Settlement.objects.get(pk=pk)
        count = generate_people(settlement, progress=progress)
    except GenerationError as error:
        _finish(pk, status=GenerationJob.Status.FAILED, error=str(error))
    except Exception:  # noqa: BLE001 - the job must end, whatever went wrong
        logger.exception("Generating the people of settlement %s failed", pk)
        _finish(pk, status=GenerationJob.Status.FAILED,
                error=_("Something went wrong while generating. The old people are unchanged; try again."))
    else:
        _finish(pk, status=GenerationJob.Status.DONE, share=1, text=_("Done"), count=count)
    finally:
        cache.delete(progress_key(pk))
        if not inline:
            _threads.pop(pk, None)
            connection.close()
