#!/usr/bin/env bash
# Jalankan AutoTrader: backend + dashboard (http://127.0.0.1:8800)
set -e
cd "$(dirname "$0")"
if [ ! -d backend/.venv ]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -r backend/requirements.txt
fi
if [ ! -d frontend/dist ]; then
  (cd frontend && npm install && npx vite build)
fi
PORT="${PORT:-8800}"
echo "Dashboard: http://127.0.0.1:${PORT}"
cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
