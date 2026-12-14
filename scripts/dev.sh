#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

SSL_ARGS=""
if [[ -f "certs/key.pem" && -f "certs/cert.pem" ]]; then
  export SSL_KEY="${ROOT_DIR}/certs/key.pem"
  export SSL_CERT="${ROOT_DIR}/certs/cert.pem"
  SSL_ARGS="--ssl-keyfile ${SSL_KEY} --ssl-certfile ${SSL_CERT}"
  export VITE_BACKEND_URL="https://127.0.0.1:8000"
  echo "[VisionBridge] HTTPS enabled using certs/cert.pem"
else
  export VITE_BACKEND_URL="http://127.0.0.1:8000"
  echo "[VisionBridge] Running HTTP mode (run scripts/generate_certs.sh for local iPhone HTTPS)"
fi

echo "[VisionBridge] Starting FastAPI backend on port 8000..."
(cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 $SSL_ARGS) &
BACKEND_PID=$!

trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT INT TERM

echo "[VisionBridge] Starting React frontend on port 5173..."
(cd frontend && npm run dev)
