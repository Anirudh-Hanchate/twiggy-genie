#!/usr/bin/env bash
set -euo pipefail

cd backend
python -m app.db.seed
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
