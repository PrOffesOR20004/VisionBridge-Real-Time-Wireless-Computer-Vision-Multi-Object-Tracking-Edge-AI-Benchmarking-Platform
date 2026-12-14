# VisionBridge Test Report

## 1. Execution Summary

| Test Suite | Command | Passed | Failed | Skipped | Status |
|---|---|---:|---:|---:|---|
| Backend Unit, Integration & E2E (`pytest`) | `cd backend && .venv/bin/pytest -v` | **18** | 0 | 0 | **PASSED** |
| Backend Static Analysis (`ruff`) | `cd backend && .venv/bin/ruff check app tests benchmarks` | All | 0 | 0 | **PASSED** |
| Frontend TypeScript Check (`tsc`) | `cd frontend && npm run lint` | All | 0 | 0 | **PASSED** |
| Frontend Production Build (`vite`) | `cd frontend && npm run build` | All | 0 | 0 | **PASSED** |
| Legacy Living Garden Server Tests | `node legacy/living-garden/test/server.test.js` | **16** | 0 | 0 | **PASSED** |
| Docker Compose Validation | `docker compose config --quiet` | Valid | 0 | 0 | **PASSED** |
| Physical iPhone → Laptop Live Stream | Manual physical device test | — | — | 1 | **BLOCKED (Manual Hardware Required)** |

---

## 2. Detailed Backend `pytest` Coverage (18 / 18 Passed)

1. `tests/test_categories.py` (4 passed)
   - Exact 5-category mapping (`HUMAN`, `ANIMAL`, `BIRD`, `VEHICLE`, `OTHER`)
   - Complete coverage of all 80 MS COCO classes
   - Explicit `ValueError` rejection of unknown/unsupported classes
   - Original class preservation & label formatting (`Person #001 — HUMAN`)
2. `tests/test_pairing.py` (4 passed)
   - Cryptographic session creation, host/phone token separation, single-use enforcement (`409` on duplicate claim)
   - Pairing TTL expiry enforcement (`404`)
   - Per-IP sliding-window rate limiting on failed PIN attempts (`429`)
   - High-contrast QR PNG data URL generation
3. `tests/test_tracker.py` (2 passed)
   - Persistent tracking IDs across multi-frame motion and multi-object separation
   - ByteTrack Stage-2 low-confidence recovery, lost-track expiration after `max_lost_seconds`, and cumulative unique track counting
4. `tests/test_metrics.py` (2 passed)
   - FPS, median/P95/P99 latency, average confidence, and dropped-frame accounting
   - Live CPU & RAM hardware telemetry collection
5. `tests/test_detector_and_pipeline.py` (4 passed)
   - Real YOLO11n PyTorch CPU inference
   - Real YOLO11n PyTorch CUDA (RTX 3050) inference
   - Real ONNX export & ONNX Runtime CPU inference
   - Async non-blocking latest-frame-wins queue (verifying 4 stale frames dropped when 5 frames queued rapidly before worker start) + summary report generation
6. `tests/test_api_integration.py` (2 passed)
   - `/api/health`, `/api/system`, `/api/categories`, and HTTP security headers (`X-Content-Type-Options`, `Referrer-Policy`)
   - Full E2E lifecycle: session creation → QR & PIN → single-use pairing → authenticated WebSocket WebRTC signaling relay (offer/answer/ICE + disallowed message rejection) → REST & WebSocket binary JPEG inference → session pause/resume/config PATCH → JSON & CSV export → session termination & cleanup

---

## 3. Manual Verification Pending (Physical Hardware)

- **Physical iPhone Safari → Laptop WebRTC Streaming**: Cannot be executed autonomously without a physical iPhone scanning the QR code on the same local Wi-Fi network. All prerequisite components (local HTTPS SAN cert generator `scripts/generate_certs.sh`, iOS Safari `waitForLiveVideoFrames` unmute guard, WebSocket SDP/ICE signaling, and host WebRTC receiver) are implemented and verified in automated tests.
