#!/bin/sh
# Release phase: runs exactly once per deploy, before the new release goes live.
# Requires SKIP_MIGRATE=true as a config var so the image entrypoint does not
# also migrate (D38: migrations run exactly once per release).
set -e
python src/manage.py guard_rate_limit_migration
python src/manage.py migrate --noinput
python src/manage.py init_vector_store
