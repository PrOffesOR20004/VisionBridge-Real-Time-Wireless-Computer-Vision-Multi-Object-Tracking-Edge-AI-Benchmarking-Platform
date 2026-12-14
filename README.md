# VisionBridge — Real-Time Wireless Computer Vision, Multi-Object Tracking & Edge AI Benchmarking Platform

VisionBridge is a full-stack edge computer vision platform that streams live video from an **iPhone browser** (via QR pairing + WebRTC) or a **laptop webcam** to a **FastAPI + PyTorch/ONNX Runtime** inference engine running **YOLO11n** and **ByteTrack** multi-object tracking, with a real-time **React + TypeScript + Tailwind + Recharts** monitoring dashboard.

---

## Key Features

- **QR-Based Device Pairing & WebRTC Streaming**: Single-use cryptographic pairing tokens + 6-digit PINs, expiry enforcement, per-IP rate limiting, WebSocket WebRTC signaling (`offer`/`answer`/`ice`/`camera-info`/`command`), STUN + configurable TURN support, and iOS Safari local-preview unmute handling.
- **Real-Time Object Detection (YOLO11n)**: Pretrained MS COCO detector running on **NVIDIA CUDA GPU** (verified at **100.22 FPS / 9.73 ms median** on RTX 3050 Laptop GPU), **ONNX Runtime CPU** (**14.19 FPS / 70.26 ms median**), or **PyTorch CPU** (**5.17 FPS / 201.40 ms median**).
- **5-Category Application Taxonomy**: Cleanly maps all 80 COCO classes into `HUMAN`, `ANIMAL`, `BIRD`, `VEHICLE`, and `OTHER` while preserving the original model class internally (e.g., `Person #001 — HUMAN`, `Car #002 — VEHICLE`).
- **ByteTrack Multi-Object Tracking**: Constant-velocity Kalman filter + two-stage Hungarian IoU association for persistent tracking IDs, occlusion resilience, configurable lost-track TTL, and separate live vs. cumulative session counts.
- **Non-Blocking Latest-Frame-Wins Pipeline**: Incoming video frames never block the signaling or receiver loop; stale frames are dropped under load and counted in telemetry.
- **Live AI Monitoring Dashboard**: Live video with synced bounding-box canvas overlay, 5-category active & cumulative counters, FPS/latency/CPU/RAM/GPU/VRAM monitors, tracking table, Recharts analytics, runtime config sliders, JSON/CSV session export, and benchmark viewer.
- **Reproducible Benchmarking Suite**: Automated PyTorch vs. ONNX latency comparison, COCO128 labelled accuracy evaluation (`mAP@50`, `mAP@50-95`, Precision, Recall, F1), and ByteTrack MOT evaluation (`MOTA`, `IDF1`, ID switches, fragmentation).

---

## System Architecture

```mermaid
flowchart LR
    Phone["iPhone Safari (/phone)"] -->|"HTTPS QR / PIN Pair"| API["FastAPI Backend"]
    Phone <-->|"WebSocket Signaling (SDP / ICE)"| API
    Phone ==>|"WebRTC Video (P2P / STUN / TURN)"| Dash["React Dashboard (/)"]
    Webcam["Laptop Webcam"] --> Dash
    Dash -->|"Binary JPEG Frames (WS)"| Pipe["Async Latest-Frame-Wins Queue"]
    Pipe --> YOLO["YOLO11n (PyTorch CUDA/CPU or ONNX)"]
    YOLO --> BT["ByteTrack + 5-Category Mapper"]
    BT -->|"JSON Tracks + Telemetry (WS)"| Dash
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the complete architecture specification.

---

## Quick Start (Ubuntu 24.04)

### 1. Backend Setup
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

### 3. Local HTTPS for iPhone Safari (Same LAN)
iOS Safari requires `https://` for `getUserMedia` camera access. Generate a local LAN TLS certificate and launch both servers with HTTPS:
```bash
./scripts/generate_certs.sh
./scripts/dev.sh
```
Open `https://<YOUR-LAN-IP>:5173` on your laptop, click **Pair iPhone (QR)**, and scan the QR code with your iPhone.

### 4. Docker Compose
```bash
cp .env.example .env
docker compose up --build
```
Dashboard available at `http://localhost:8080`, API at `http://localhost:8000`.

---

## Verified Benchmark Snapshot (RTX 3050 Laptop GPU + Intel i7-12650H)

| Backend | Device | Avg FPS | Median Latency | P95 Latency | Model Size |
|---|---|---:|---:|---:|---:|
| PyTorch (YOLO11n) | CUDA (RTX 3050) | **100.22** | **9.73 ms** | **11.85 ms** | 5.35 MB |
| ONNX Runtime | CPU (i7-12650H) | **14.19** | **70.26 ms** | **73.28 ms** | 10.21 MB |
| PyTorch (YOLO11n) | CPU (i7-12650H) | 5.17 | 201.40 ms | 225.53 ms | 5.35 MB |

- **COCO128 Detection Accuracy**: Precision `0.6637` · Recall `0.5887` · F1 `0.6240` · mAP@50 `0.6738` · mAP@50-95 `0.5057`
- **ByteTrack MOT Evaluation**: MOTA `0.9851` · IDF1 `0.9925` · ID Switches `4` · Fragmentations `2`

See [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md) and [MODEL_EVALUATION.md](MODEL_EVALUATION.md) for full details.

---

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md) — System design, data flows, and component responsibilities
- [INSTALLATION.md](INSTALLATION.md) — Ubuntu 24.04, CUDA, local HTTPS, TURN, and Docker setup
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — REST & WebSocket API reference
- [MODEL_EVALUATION.md](MODEL_EVALUATION.md) — Category mapping, COCO128 accuracy, and ByteTrack MOT evaluation
- [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md) — PyTorch CUDA vs. PyTorch CPU vs. ONNX Runtime benchmarks
- [TEST_REPORT.md](TEST_REPORT.md) — Automated unit, integration, E2E, and legacy test results
- [SECURITY.md](SECURITY.md) — Threat model, pairing security, rate limiting, and deployment hardening
- [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) — Engineering decisions, debugging log, and repository evolution

> **Legacy Codebase**: The original zero-dependency Living Garden v3 gesture & WebRTC codebase is preserved intact in `legacy/living-garden/`.
