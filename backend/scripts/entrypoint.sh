#!/bin/bash
set -e

# Clean up leftover temp PDFs from crashed previous runs. Downloads use
# tempfile.mkstemp(prefix="nbe_pdf_") — never a fixed path, so concurrent
# harvests can't clobber each other's in-flight PDF.
rm -f /tmp/nbe_pdf_*.pdf

if [ "${SKIP_MIGRATE:-false}" != "true" ]; then
    python src/manage.py guard_rate_limit_migration
    python src/manage.py migrate
    python src/manage.py init_vector_store
fi

exec "$@"
