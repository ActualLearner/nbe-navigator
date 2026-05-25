#!/bin/bash
set -e
rm -f /tmp/nbe_pdf_temp.pdf
python src/manage.py migrate
python src/manage.py init_vector_store
exec "$@"
