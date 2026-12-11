"""Celery tasks. Redis only says which row to look at; the row says what to do.

A task carries an id and nothing else, and the worker reads the row's state
before acting, so a stale backlog cannot run a row that has since failed. The
periodic dispatch re-sends what is due, so a lost message only delays a row.
"""
from functools import lru_cache

from .approver import AweClient, run_reviews
from .celery_app import celery_app
from .config import get_settings
from .db import _session_maker, session_scope
from .logs import configure_logging
from .queue.jobs import due
from .states import RUNNABLE_STATES
from .worker import Context, build_context, process, sweep_waiting


@lru_cache
def context() -> Context:
    configure_logging()
    return build_context(get_settings())


@celery_app.task(name="oan_pula.process_submission", acks_late=True)
def process_submission(submission_id: int) -> None:
    for released in process(submission_id, context()):
        process_submission.delay(released)


@celery_app.task(name="oan_pula.dispatch_due")
def dispatch_due() -> int:
    settings = get_settings()
    with session_scope() as session:
        sweep_waiting(session, context())
        ids = due(session, RUNNABLE_STATES, settings.dispatch_batch_size)
    for submission_id in ids:
        process_submission.delay(submission_id)
    return len(ids)


@lru_cache
def awe_client() -> AweClient:
    return AweClient(get_settings(), context().http)


@celery_app.task(name="oan_pula.review_approvals")
def review_approvals() -> dict[str, int]:
    with _session_maker()() as session:
        return run_reviews(session, awe_client(), context().registry.engine)


def enqueue(submission_ids: list[int]) -> None:
    """Called after commit. If Redis is down the rows wait for the next dispatch."""
    try:
        for submission_id in submission_ids:
            process_submission.delay(submission_id)
    except Exception:  # noqa: S110 - the row is safe in the database
        pass


