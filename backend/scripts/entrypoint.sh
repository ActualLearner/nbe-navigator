#!/bin/bash
set -e

# Clean up any leftover temp PDFs from crashed previous runs
rm -f /tmp/nbe_pdf_worker_*.pdf

if [ "${SKIP_MIGRATE:-false}" != "true" ]; then
    python src/manage.py migrate
    python src/manage.py init_vector_store
fi

exec "$@"