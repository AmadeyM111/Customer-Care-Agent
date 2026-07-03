FROM python:3.12.3-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONBUFFERED=1 \
    POETRY_VERSION=2.1.3 \
    POETRY_VIRTUALENVS_CREATE=false \
    PYTHONPATH="/app:${PYTHONPATH}"

WORKDIR /app

RUN pip install --no-cache-dir "poetry==$POETRY_VERSION"

COPY poetry.lock pyproject.toml ./
RUN poetry install --no-root --no-interaction --no-ansi

COPY src/ ./src/
COPY ci_cd/alembic/ ./alembic/
COPY ci_cd/run_scripts/start_customer_care_agent_api.sh ./start_customer_care_agent_api.sh
COPY ci_cd/run_scripts/start_customer_care_agent_kafka.sh ./start_customer_care_agent_kafka.sh
COPY ci_cd/run_scripts/servers_start.sh ./servers_start.sh
COPY ci_cd/run_scripts/migration.sh ./migration.sh
COPY ci_cd/alembic.ini ./alembic.ini

CMD ["/bin/sh", "./servers_start.sh"]
