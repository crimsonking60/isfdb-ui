# Container image for isfdb-ui.
#   docker build -t isfdb-ui .
#   docker run -d --name isfdb-ui -p 8765:8765 --env-file .env -e ISFDB_DB_HOST=... isfdb-ui
# See README.md ("Docker") for connecting to the database.

FROM python:3.14-slim AS build
WORKDIR /src
COPY pyproject.toml README.md ./
COPY isfdb_ui ./isfdb_ui
RUN pip wheel --no-cache-dir --wheel-dir /wheels .

FROM python:3.14-slim
RUN useradd --system --no-create-home --uid 10001 app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels

# Database settings come from the environment (ISFDB_DB_HOST, ISFDB_DB_PORT,
# ISFDB_DB_USER, ISFDB_DB_PASSWORD, ISFDB_DB_NAME); see .env.example.
# TZ sets the time zone the import time is shown in.
ENV PYTHONUNBUFFERED=1 \
    ISFDB_HOST=0.0.0.0 \
    ISFDB_PORT=8765 \
    TZ=Etc/UTC

USER app
WORKDIR /tmp
EXPOSE 8765
HEALTHCHECK --interval=60s --timeout=10s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"ISFDB_PORT\"]}/health', timeout=8)"]
CMD ["python", "-m", "isfdb_ui"]
