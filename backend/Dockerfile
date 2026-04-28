FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
  gcc \
  libpq-dev \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
<<<<<<< Updated upstream
RUN pip install --no-cache-dir -r requirements.txt
=======
RUN --mount=type=cache,target=/root/.cache/pip \
  pip install -r requirements.txt

COPY ./scripts/entrypoint.sh .
RUN chmod +x entrypoint.sh

ENV PYTHONUNBUFFERED=1 \
  PYTHONDONTWRITEBYTECODE=1 \
  DJANGO_SETTINGS_MODULE=config.settings \
  PYTHONPATH=/app/src

ENTRYPOINT ["./entrypoint.sh"]

FROM base AS dev

EXPOSE 8000
CMD ["python", "src/manage.py", "runserver", "0.0.0.0:8000"]

FROM base AS prod
>>>>>>> Stashed changes

COPY . .

EXPOSE 8000

CMD ["python", "src/manage.py", "runserver", "0.0.0.0:8000"]
