"""The worker keeps going when one job fails, and refuses to run twice on PostgreSQL."""

from app import worker
from app.services import followups


def test_one_failing_job_does_not_stop_the_email_queue(db, monkeypatch):
    sent = []
    monkeypatch.setattr(
        followups, "run_followups", lambda _db: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    monkeypatch.setattr(worker.notifications, "process_queue", lambda *a, **k: sent.append(1) or 0)
    monkeypatch.setattr(worker, "SessionLocal", lambda: _Ctx(db))
    worker.tick(provider=None, last_forecast=0.0)
    assert sent == [1]


def test_single_instance_is_a_no_op_on_sqlite():
    assert worker.single_instance() is None


class _Ctx:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *a):
        return False


def test_step_swallows_errors():
    worker._step("x", lambda: 1 / 0)


def test_reference_docs_are_up_to_date():
    """docs/reference is generated from the code: run `make docs` after changing models, routes, settings or templates."""
    from app import docgen

    assert docgen.main(check=True) == 0
