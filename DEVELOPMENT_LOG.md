# VisionBridge Development Log

## Phase 1 — Repository Audit & Preservation
- Cloned existing repository (`PrOffesOR20004/VisionBridge-QR-Based-Device-Pairing-WebRTC-Streaming-Hand-Gesture-Interaction`).
- Inspected existing Living Garden v3 zero-dependency Node.js implementation, tests, and `CAMERA_STREAM_REVIEW.md`.
- Preserved the complete existing Living Garden v3 codebase in `legacy/living-garden/` via `git mv` and verified all 16 legacy server tests continue to pass.
- Carried forward the key iOS Safari camera unmute lesson (`waitForLiveVideoFrames` playing the revealed local `<video>` before sending WebRTC offers).

## Phase 2 — Environment & ML Stack Verification
- Inspected Ubuntu 24.04 host: Python 3.12.3, Node 18.19.1, Docker 29.1.3, NVIDIA GeForce RTX 3050 Laptop GPU (4 GiB VRAM, driver `595.112.07`), Intel Core i7-12650H.
- Created isolated virtual environment `backend/.venv` and generated reproducible lockfile `backend/requirements-lock.txt`.
- Verified `torch 2.15.0+cu132` CUDA acceleration on the RTX 3050 GPU and `onnxruntime 1.32.0` CPU execution.
- Downloaded pretrained `yolo11n.pt` (5.35 MB) and exported `yolo11n_640.onnx` (10.21 MB, opset 17).

## Phase 3 — Backend & AI Pipeline Implementation
- Implemented FastAPI backend with Pydantic v2 schemas, `categories.py` (80 COCO classes → 5 categories), `detector.py` (PyTorch + ONNX Runtime), `tracker.py` (ByteTrack Kalman + 2-stage Hungarian IoU), `pipeline.py` (non-blocking latest-frame-wins async queue), `metrics.py` (psutil + pynvml), `pairing.py`, and `signaling.py`.
- Caught and fixed two real defects during verification:
  1. `backend/app/core/pairing.py`: `claim_pairing(..., now=ts)` originally called `get_session(session_id)` without propagating `now=ts`, causing deterministic timestamp tests to expire against wall-clock time. Fixed by propagating `now` through `get_session` and `get_session_by_pin`.
  2. `frontend/package.json`: Corrected `postcss` semver range from `^10.4.47` to `^8.4.47` to satisfy `autoprefixer` peer dependency.
  3. `backend/app/api/stream.py`: Resolved Ruff import-sorting formatting issue (`I001`).

## Phase 4 — Frontend Dashboard & Mobile Camera Page
- Built React 18 + TypeScript + Vite + Tailwind CSS + Recharts dashboard (`App.tsx` + 7 modular components) and mobile-optimized `/phone` camera streamer (`PhoneCameraPage.tsx`).
- Verified zero TypeScript errors (`tsc --noEmit`) and clean production Vite bundle (`dist/`).

## Phase 5 — Benchmarking, Testing & Containerization
- Executed full benchmark suite (`COCO128` accuracy + PyTorch CUDA vs. PyTorch CPU vs. ONNX Runtime CPU + ByteTrack MOT).
- Executed full `pytest` suite: **18/18 passed** (0 warnings, 0 ruff errors).
- Created local HTTPS cert helper (`scripts/generate_certs.sh`), dev launcher (`scripts/dev.sh`), multi-stage Dockerfiles, `docker-compose.yml`, and GitHub Actions CI workflow (`.github/workflows/ci.yml`).
