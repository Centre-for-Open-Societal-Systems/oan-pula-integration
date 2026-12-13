from celery import Celery

from .config import get_settings
from .gen2.config import get_settings as get_gen2_settings

settings = get_settings()
gen2_settings = get_gen2_settings()

celery_app = Celery(
    "mavuno_import_api",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["mavuno_import_api.gen2.tasks"],
)

beat_schedule = {
    "gen2-dispatch-due": {
        "task": "mavuno_import_api.gen2.dispatch_due",
        "schedule": gen2_settings.dispatch_interval_seconds,
    },
}
if gen2_settings.approver_enabled:
    beat_schedule["gen2-review-approvals"] = {
        "task": "mavuno_import_api.gen2.review_approvals",
        "schedule": gen2_settings.dispatch_interval_seconds,
    }

celery_app.conf.update(
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="mavuno_import",
    beat_schedule=beat_schedule,
    # The API must not stall when Redis is down: the row is safe and beat sends it.
    task_publish_retry=False,
    broker_connection_timeout=2,
    broker_transport_options={"socket_connect_timeout": 2},
)
