from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from ..config import get_settings
from ..db import session_scope
from ..logs import configure_logging
from ..metrics import REGISTRY
from .routes_admin import dashboard_router
from .routes_admin import router as admin_router
from .routes_imports import router as imports_router
from .routes_status import router as status_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> Any:
    configure_logging()
    yield


app = FastAPI(title="OAN Pula integration", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def limit_body(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > get_settings().max_request_bytes:
        return JSONResponse(status_code=413, content={"detail": "Request is too large."})
    return await call_next(request)


app.include_router(imports_router)
app.include_router(status_router)
app.include_router(admin_router)
app.include_router(dashboard_router)


@app.get("/mavuno/health")
def health() -> JSONResponse:
    try:
        with session_scope() as session:
            session.execute(text("select 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded", "database_reachable": False})
    return JSONResponse({"status": "ok", "database_reachable": True})


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)
