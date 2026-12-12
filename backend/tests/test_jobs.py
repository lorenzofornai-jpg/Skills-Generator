"""Ingestion jobs: one at a time, and the same file cannot be queued twice."""

import threading
import time

import pytest

from skillsgen.api.jobs import JobAlreadyActiveError, JobRegistry


def _wait(predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "timeout"
        time.sleep(0.01)


def test_jobs_run_one_at_a_time_and_report_queue_position():
    reg = JobRegistry(max_parallel=1)
    release = threading.Event()
    order: list[str] = []

    def work(job_id, name, wait=False):
        def run():
            reg.update(job_id, status="running")
            order.append(name)
            if wait:
                release.wait(5)
            reg.update(job_id, status="done")

        return run

    a = reg.create("a.md", content_hash="ha")
    b = reg.create("b.md", content_hash="hb")
    reg.submit(a.id, work(a.id, "a", wait=True))
    reg.submit(b.id, work(b.id, "b"))

    _wait(lambda: reg.get(a.id).status == "running")
    time.sleep(0.1)
    assert reg.get(b.id).status == "queued" and reg.get(b.id).queue_position == 1
    assert order == ["a"]

    release.set()
    _wait(lambda: reg.get(b.id).status == "done")
    assert order == ["a", "b"] and reg.get(b.id).queue_position == 0


def test_same_content_is_refused_while_active_then_accepted():
    reg = JobRegistry()
    first = reg.create("sop.pdf", content_hash="same")
    with pytest.raises(JobAlreadyActiveError) as exc:
        reg.create("sop (1).pdf", content_hash="same")
    assert exc.value.job.id == first.id

    reg.update(first.id, status="failed")
    assert reg.create("sop.pdf", content_hash="same").status == "queued"


def test_a_crashing_job_is_marked_failed_and_the_queue_goes_on():
    reg = JobRegistry()
    bad = reg.create("bad.md")
    good = reg.create("good.md")

    def crash():
        raise RuntimeError("boom")

    reg.submit(bad.id, crash)
    reg.submit(good.id, lambda: reg.update(good.id, status="done"))
    _wait(lambda: reg.get(good.id).status == "done")
    assert reg.get(bad.id).status == "failed" and "boom" in reg.get(bad.id).message
    assert "content_hash" not in reg.get(good.id).model_dump(mode="json")
