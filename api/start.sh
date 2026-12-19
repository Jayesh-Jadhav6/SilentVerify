#!/bin/sh
set -e
python -m alembic -c api/alembic.ini upgrade head
exec python -m uvicorn app.main:create_app --factory --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers
