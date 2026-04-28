#!/bin/bash
set -e
python src/manage.py migrate
python src/manage.py init_vector_store
exec "$@"
