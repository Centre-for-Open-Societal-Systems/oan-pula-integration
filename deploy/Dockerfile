FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=0

RUN pip install --no-cache-dir uv
WORKDIR /app

# Dependencies first, so a code change doesn't reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev
COPY alembic ./alembic
COPY alembic.ini ./
COPY data ./data
COPY examples ./examples

RUN useradd --system --no-create-home app
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# The API. The worker, beat and the startup jobs set their own command: see deploy/compose.yaml.
CMD ["uvicorn", "oan_pula.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
