import uvicorn
from fastapi import FastAPI
from sqlalchemy import text

from .config import get_settings
from .gen2.api.app import install
from .gen2.db import session_scope

app = FastAPI(title="Mavuno Import API", version="0.1.0",
              description="Pula farmer batches into the OAN farmer registry.")
install(app)


@app.get("/mavuno/health")
def health() -> dict[str, str]:
    try:
        with session_scope() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        return {"status": "degraded"}
    return {"status": "ok"}


def run() -> None:
    settings = get_settings()
    uvicorn.run("mavuno_import_api.main:app", host=settings.host, port=settings.port,
                log_level=settings.log_level.lower())
