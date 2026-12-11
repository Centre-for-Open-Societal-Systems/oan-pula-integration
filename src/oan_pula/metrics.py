"""Prometheus metrics, read from the ledger at scrape time, so they need no shared worker state."""
from collections.abc import Iterator

from prometheus_client import CollectorRegistry
from prometheus_client.core import GaugeMetricFamily, Metric
from prometheus_client.registry import Collector
from sqlalchemy import func, select

from .db import Submission, session_scope, utcnow
from .states import RUNNABLE_STATES


class LedgerCollector(Collector):
    def collect(self) -> Iterator[Metric]:
        depth = GaugeMetricFamily("oan_pula_submissions", "Submissions by state", labels=["state"])
        errors = GaugeMetricFamily("oan_pula_submission_errors", "Submissions by error code",
                                   labels=["error_code"])
        oldest = GaugeMetricFamily("oan_pula_oldest_runnable_seconds",
                                   "Age of the oldest record waiting for the worker")
        with session_scope() as session:
            for state, count in session.execute(
                    select(Submission.state, func.count()).group_by(Submission.state)):
                depth.add_metric([state], count)
            for code, count in session.execute(
                    select(Submission.error_code, func.count()).where(Submission.error_code.is_not(None))
                    .group_by(Submission.error_code)):
                errors.add_metric([code or ""], count)
            since = session.scalar(select(func.min(Submission.updated_at)).where(
                Submission.state.in_(RUNNABLE_STATES)))
        oldest.add_metric([], (utcnow() - since).total_seconds() if since else 0)
        yield from (depth, errors, oldest)


REGISTRY = CollectorRegistry()
REGISTRY.register(LedgerCollector())
