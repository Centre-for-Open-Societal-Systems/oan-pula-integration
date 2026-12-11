import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from oan_pula.config import Settings
from tests.pg import TempPostgres, available
from tests.registry_db import RegistryDouble, seed_metadata

# The tests set what they need; a developer's .env (delivery, keys, approver) must not leak in.
Settings.model_config["env_file"] = None

ROOT = Path(__file__).parent.parent
API_KEY = "test-key"
ADMIN_KEY = "admin-key"
GEO_ROW = ("70203888013,Menena,ET080219,Mirab Abaya,ET0802,Gamo,ET08,South"
           " Ethiopian,ET08021918,ET080219,ET0802,ET08,ET080219\n")


@pytest.fixture(scope="session")
def database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    if not available():
        pytest.skip("PostgreSQL binaries are not installed")
    server = TempPostgres()
    server.start()
    os.environ.update({
        "OAN_PULA_DATABASE_URL": server.url, "OAN_PULA_API_KEY": API_KEY,
        "OAN_PULA_ADMIN_API_KEY": ADMIN_KEY, "OAN_PULA_MAX_ATTEMPTS": "3",
    })
    # Importing the Celery app at collection time reads the settings before this point.
    from oan_pula import db
    from oan_pula.config import get_settings
    for cached in (get_settings, db.get_engine, db._session_maker):
        cached.cache_clear()
    try:
        subprocess.run(["alembic", "upgrade", "head"], cwd=ROOT, check=True, capture_output=True)
        admin = create_engine(server.url, isolation_level="AUTOCOMMIT")
        with admin.connect() as connection:
            connection.execute(text("CREATE DATABASE registry"))
        registry_engine = create_engine(server.url.rsplit("/", 1)[0] + "/registry")
        with registry_engine.begin() as connection:
            connection.exec_driver_sql((ROOT / "tests/fixtures/registry_schema.sql").read_text())
        from oan_pula.crosswalk.loader import import_codes, import_geo
        from oan_pula.db import session_scope
        geo = tmp_path_factory.mktemp("geo") / "geo.csv"
        header = (ROOT / "data/crosswalk_geo.draft.csv").read_text(encoding="utf-8").splitlines()[0]
        geo.write_text(f"{header}\n{GEO_ROW}", encoding="utf-8")
        with session_scope() as session:
            import_codes(session, ROOT / "data/crosswalk_codes.draft.csv")
            import_geo(session, geo)
        yield server.url.rsplit("/", 1)[0] + "/registry"
    finally:
        server.stop()


@pytest.fixture(autouse=True)
def clean_ledger(request: pytest.FixtureRequest) -> None:
    if "database" not in request.fixturenames:
        return
    from oan_pula.db import session_scope
    with session_scope() as session:
        session.execute(text("TRUNCATE event, media, submission, intake, farmer_map "
                             "RESTART IDENTITY CASCADE"))


@pytest.fixture
def api(database: str) -> Iterator[TestClient]:
    from oan_pula.api.app import app
    with TestClient(app, headers={"X-Mavuno-Api-Key": API_KEY}) as client:
        yield client


@pytest.fixture
def registry(database: str) -> Iterator[RegistryDouble]:
    engine = create_engine(database)
    with engine.begin() as connection:
        tables = connection.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars().all()
        connection.execute(text("TRUNCATE " + ", ".join(tables)))
        seed_metadata(connection)
    yield RegistryDouble(engine)
    engine.dispose()


@pytest.fixture
def context(registry: RegistryDouble) -> Iterator[object]:
    from oan_pula.config import get_settings
    from oan_pula.registry.writer import RegistryWriter
    from oan_pula.worker import Context
    settings = get_settings().model_copy(update={"backoff_base_seconds": 0,
                                                 "dispatch_interval_seconds": 0})
    http = httpx.Client(transport=httpx.MockTransport(registry.handler))
    yield Context(settings, http, RegistryWriter(registry.engine, registry.store, registry.ids, settings))
    http.close()


@pytest.fixture(autouse=True)
def no_broker(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Tests drive the worker directly; nothing is sent to Redis."""
    if "api" in request.fixturenames:
        from oan_pula.api import routes_imports
        monkeypatch.setattr(routes_imports, "enqueue", lambda ids: None)
