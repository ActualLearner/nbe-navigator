FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.12-slim AS base

RUN apt-get update && apt-get install -y --no-install-recommends \
  gcc \
  libpq-dev \
  tesseract-ocr \
  tesseract-ocr-amh \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=uv /uv /usr/local/bin/uv

# The venv lives outside /app so the dev bind mount and `COPY . .` never hide it.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
  UV_LINK_MODE=copy \
  UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock ./

# --locked fails the build when uv.lock is out of date with pyproject.toml.
RUN uv sync --locked --no-dev --no-cache

ENV PATH=/opt/venv/bin:$PATH

COPY ./scripts/entrypoint.sh .

RUN chmod +x entrypoint.sh

ENV PYTHONUNBUFFERED=1 \
  PYTHONDONTWRITEBYTECODE=1 \
  DJANGO_SETTINGS_MODULE=config.settings \
  PYTHONPATH=/app/src

ENTRYPOINT ["./entrypoint.sh"]

FROM base AS dev

EXPOSE 8000
CMD ["uvicorn", "config.asgi:application", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS prod

COPY . .

ARG SECRET_KEY=build-time-placeholder
RUN SECRET_KEY=${SECRET_KEY} python src/manage.py collectstatic --noinput

EXPOSE 8000
CMD ["sh", "-c", "gunicorn config.asgi:application --chdir src --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 4 --worker-class config.uvicorn_worker.LifespanOffWorker --timeout 120"]
