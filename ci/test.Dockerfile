# The test suite, as CI runs it: the package installed as the service image installs it, and a
# PostgreSQL the tests start themselves (tests/gen2/gen2_postgres.py). initdb refuses root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir . "pytest>=8.3"
COPY tests ./tests

RUN useradd --create-home tester && chown -R tester /app
USER tester

CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
