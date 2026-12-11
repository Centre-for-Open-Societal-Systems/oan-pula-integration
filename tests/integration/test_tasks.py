"""The Celery side: what is sent to Redis, and what happens when it is stale or down."""
from sqlalchemy import select
from tests.fixtures.records import single

from oan_pula import tasks
from oan_pula.db import Submission, session_scope


def test_api_hands_new_rows_to_the_worker(api, monkeypatch):
    from oan_pula.api import routes_imports
    sent = []
    monkeypatch.setattr(routes_imports, "enqueue", sent.extend)
    api.post("/mavuno/imports/batch", json={"records": [{"payload": single()}]})
    with session_scope() as session:
        assert sent == [session.scalars(select(Submission)).one().id]


def test_broker_down_loses_nothing(api, context, monkeypatch):
    def down(*args):
        raise ConnectionError("redis")

    monkeypatch.setattr(tasks.process_submission, "delay", down)
    tasks.enqueue([1])  # does not raise
    api.post("/mavuno/imports/batch", json={"records": [{"payload": single()}]})
    sent = []
    monkeypatch.setattr(tasks.process_submission, "delay", sent.append)
    monkeypatch.setattr(tasks, "context", lambda: context)
    assert tasks.dispatch_due() == 1 and len(sent) == 1


def test_task_runs_the_row_and_its_released_dependents(api, context, registry, monkeypatch):
    from tests.fixtures.records import INLINE_CERTIFICATE, record
    payload = record()
    land = payload["farmer"]["production"]["land_information"][0]
    land["land_certificate_image"] = dict(INLINE_CERTIFICATE)
    api.post("/mavuno/imports/batch", json={"records": [{"payload": payload}]})
    monkeypatch.setattr(tasks, "context", lambda: context)
    queue = []
    monkeypatch.setattr(tasks.process_submission, "delay", queue.append)
    with session_scope() as session:
        head = session.scalars(select(Submission).where(Submission.role == "head")).one().id
    tasks.process_submission.run(head)
    assert len(queue) == 1
    tasks.process_submission.run(queue[0])
    assert len(registry.rows("g2p_register_farmers")) == 2


def test_celery_is_configured_like_the_old_service():
    from oan_pula.celery_app import celery_app
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.worker_prefetch_multiplier == 1
    assert celery_app.conf.task_default_queue == "pula_import"
    assert "oan_pula.process_submission" in celery_app.tasks
