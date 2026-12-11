from celery import Celery

from .config import get_settings

settings = get_settings()

celery_app = Celery("oan_pula", broker=settings.celery_broker_url, include=["oan_pula.tasks"])
schedule = {"dispatch-due": {"task": "oan_pula.dispatch_due", "schedule": settings.dispatch_interval_seconds}}
if settings.approver_enabled:
    schedule["review-approvals"] = {"task": "oan_pula.review_approvals",
                                    "schedule": settings.dispatch_interval_seconds}

celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="pula_import",
    task_ignore_result=True,
    # The API must not stall when Redis is down: the row is safe and beat will send it.
    task_publish_retry=False,
    broker_connection_timeout=2,
    broker_transport_options={"socket_connect_timeout": 2},
    beat_schedule=schedule,
)
