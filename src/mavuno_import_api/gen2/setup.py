"""Getting the route ready to run, at start."""
import logging

from .config import SERVICE_SETTINGS, get_settings, missing_settings
from .crosswalk.loader import ensure_loaded
from .db import ensure_schema

_logger = logging.getLogger("mavuno_import_api.gen2.setup")


def ensure_ready() -> None:
    """The settings, the ledger's tables and the code tables. Safe to run every time.

    Without its own database or API key the service does not start. Without the registry
    connection it starts, and imports are refused until it is set (see missing_registry_settings).
    """
    missing = missing_settings(get_settings())
    if service := [name for name in missing if name in SERVICE_SETTINGS]:
        raise RuntimeError(f"Missing settings: {', '.join(service)}")
    ensure_schema()
    ensure_loaded()
    if missing:
        _logger.warning("Registry not configured, imports are refused until these are set: %s",
                        ", ".join(missing))
