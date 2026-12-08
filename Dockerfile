FROM ghcr.io/astral-sh/uv:0.11.2 AS uv

FROM python:3.12-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY pyproject.toml uv.lock .python-version ./
COPY src/ ./src/
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim
WORKDIR /app
RUN useradd --uid 10001 --system tracker && mkdir -p /data/runs /data/configs && chown -R tracker /data
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    SPERM_TRACKER_RUNS_DIR=/data/runs \
    SPERM_TRACKER_CONFIG_DIR=/data/configs
USER tracker
EXPOSE 8000
CMD ["uvicorn", "sperm_tracker.web.hosted:app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8000"]
