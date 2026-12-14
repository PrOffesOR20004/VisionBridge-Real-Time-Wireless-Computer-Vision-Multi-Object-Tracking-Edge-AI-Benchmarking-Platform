# VisionBridge Installation & Startup Guide

## 1. Prerequisites

- **OS**: Ubuntu 24.04 LTS (verified) or any modern Linux/macOS environment
- **Python**: 3.12+ with `venv`
- **Node.js**: 18+ (tested with Node 18.19 / Node 20 in Docker)
- **GPU (Optional)**: NVIDIA GPU with driver supporting CUDA 12/13 (verified on NVIDIA RTX 3050 Laptop GPU, driver `595.112.07`). Falls back cleanly to CPU without a GPU.
- **Docker (Optional)**: Docker Engine 24+ and Docker Compose v2

---

## 2. Local Development Setup

### Clone & Configure Environment
```bash
git clone https://github.com/PrOffesOR20004/VisionBridge-QR-Based-Device-Pairing-WebRTC-Streaming-Hand-Gesture-Interaction.git VisionBridge
cd VisionBridge
cp .env.example .env
```

### Install Backend (Isolated Virtual Environment)
```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install --upgrade pip
backend/.venv/bin/pip install -r backend/requirements.txt
```
> **Tip**: If you have `uv` installed, `uv pip install --python backend/.venv/bin/python -r backend/requirements.txt` installs dependencies significantly faster.

### Install Frontend
```bash
cd frontend
npm install
cd ..
```

---

## 3. Running VisionBridge

### Option A — Local HTTP (Laptop Webcam & Test Stream)
Terminal 1 (Backend):
```bash
cd backend
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Terminal 2 (Frontend):
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173` on your laptop.

### Option B — Local HTTPS for iPhone Safari on Same Wi-Fi Network
iPhone Safari blocks `getUserMedia` on insecure `http://` LAN origins. Generate a local SAN TLS certificate and launch both services with TLS:
```bash
./scripts/generate_certs.sh
./scripts/dev.sh
```
1. Open `https://<YOUR-LAN-IP>:5173` on your laptop (accept the self-signed certificate warning once).
2. Click **Pair iPhone (QR)**.
3. Scan the QR code with your iPhone Camera app (accept the local certificate prompt once in Safari).
4. Choose **Rear** or **Front** camera and tap **Allow Camera & Start Streaming**.

### Option C — Remote / Tunnelled HTTPS (Cloudflare Tunnel + Optional TURN)
```bash
cloudflared tunnel --url http://localhost:5173
```
Set `PUBLIC_URL=https://<your-tunnel>.trycloudflare.com` in `.env` and restart the backend. For corporate/cellular NAT traversal, configure `TURN_URLS`, `TURN_USERNAME`, `TURN_CREDENTIAL` (or `TURN_SECRET` for `coturn`) in `.env`.

### Option D — Docker Compose
```bash
docker compose up --build
```
- Frontend Dashboard: `http://localhost:8080`
- Backend API & Swagger Docs: `http://localhost:8000/docs`

---

## 4. Running Benchmarks & Tests

```bash
# Backend linter & full unit/integration/E2E test suite
cd backend
.venv/bin/ruff check app tests benchmarks
.venv/bin/pytest -v

# Full PyTorch vs ONNX + COCO128 + ByteTrack MOT benchmark suite
.venv/bin/python benchmarks/run_benchmark.py --frames 60

# Frontend TypeScript check & production build
cd ../frontend
npm run lint
npm run build
```
