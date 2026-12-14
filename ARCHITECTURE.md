# VisionBridge Architecture

## 1. High-Level Overview

VisionBridge separates real-time media transport, signaling, AI inference, and UI telemetry into cleanly decoupled layers so expensive neural-network inference never stalls WebRTC media delivery or HTTP/WebSocket responsiveness.

```mermaid
flowchart TB
    subgraph Mobile["Mobile Camera Client (iPhone Safari /phone)"]
        CAM["getUserMedia (Front/Rear)"]
        IOS["iOS Unmute & Frame Guard"]
        PC_P["RTCPeerConnection"]
        CAM --> IOS --> PC_P
    end

    subgraph Laptop["Laptop Dashboard (React + TypeScript /)"]
        PC_H["RTCPeerConnection Receiver"]
        LOCAL["Laptop Webcam / Synthetic Source"]
        VIDEO["<video> + Synced <canvas> Overlay"]
        CAP["Throttled JPEG Frame Extractor"]
        UI["Stats, Charts, Tracking Table, Controls"]
        PC_H --> VIDEO
        LOCAL --> VIDEO
        VIDEO --> CAP
    end

    subgraph Backend["FastAPI AI Backend (Python 3.12)"]
        PAIR["PairingManager (QR, PIN, Single-Use Token, Rate Limit)"]
        SIG["SignalingManager (WS Offer/Answer/ICE Relay)"]
        PIPE["VisionPipeline (Latest-Frame-Wins Async Queue)"]
        DET["ObjectDetector (PyTorch CUDA/CPU | ONNX Runtime)"]
        TRK["ByteTracker (Kalman + 2-Stage Hungarian IoU)"]
        CAT["5-Category COCO Mapper"]
        MET["MetricsCollector (FPS, P95/P99, psutil, NVML)"]
        PIPE --> DET --> CAT --> TRK --> MET
    end

    PC_P <-->|"WebRTC Media (STUN/TURN)"| PC_H
    Mobile <-->|"WSS /ws/signal/{sid}"| SIG
    Laptop <-->|"WSS /ws/signal/{sid}"| SIG
    CAP -->|"Binary WS /ws/inference/{sid}"| PIPE
    MET -->|"JSON FrameInferenceResult"| UI
```

## 2. Repository Directory Structure

```text
VisionBridge/
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI factory, lifespan, CORS, security headers
│   │   ├── config.py              # Pydantic Settings & STUN/TURN ICE builder
│   │   ├── state.py               # Shared AppState & per-session pipeline registry
│   │   ├── models/schemas.py      # Pydantic v2 API, WS, track, and telemetry schemas
│   │   ├── core/
│   │   │   ├── categories.py      # 80 COCO classes -> 5 broad categories
│   │   │   ├── detector.py        # Unified PyTorch YOLO11n + ONNX Runtime engine
│   │   │   ├── tracker.py         # ByteTrack Kalman + 2-stage IoU tracker
│   │   │   ├── pipeline.py        # Non-blocking latest-frame-wins async worker
│   │   │   ├── metrics.py         # FPS, latency percentiles, CPU/RAM/GPU/VRAM
│   │   │   ├── pairing.py         # Cryptographic pairing, expiry, sliding-window rate limits
│   │   │   ├── signaling.py       # Role-authenticated WebSocket signaling relay
│   │   │   └── synthetic.py       # Reproducible test frame generator
│   │   └── api/
│   │       ├── health.py          # /api/health, /api/system, /api/categories
│   │       ├── pairing.py         # /api/sessions, /pair, /ice-servers
│   │       ├── stream.py          # /ws/signal, /ws/inference, /frame
│   │       ├── analytics.py       # /stats, /control, /config, /export
│   │       └── benchmark.py       # /api/benchmarks/results, /quick-latency
│   ├── benchmarks/
│   │   ├── run_benchmark.py       # PyTorch vs ONNX + COCO128 + MOT benchmark runner
│   │   ├── evaluate_tracking.py   # CLEAR MOT (MOTA, IDF1, IDSW, Frag) evaluator
│   │   └── results/               # Saved JSON benchmark outputs
│   ├── tests/                     # 18 automated unit, integration, and E2E tests
│   ├── requirements.txt
│   ├── requirements-lock.txt
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.tsx                # Dashboard + /phone route switcher
│   │   ├── types/vision.ts        # TypeScript contracts
│   │   ├── lib/
│   │   │   ├── api.ts             # Typed REST API client
│   │   │   ├── webrtc.ts          # HostWebRTCReceiver + iOS Safari frame guard
│   │   │   └── canvasOverlay.ts   # Letterbox-accurate bounding-box & ID renderer
│   │   └── components/            # Video, Stats, Monitor, Table, Charts, Controls, QR, Phone
│   ├── nginx.conf
│   └── Dockerfile
├── scripts/
│   ├── generate_certs.sh          # Local SAN TLS cert generator for iPhone Safari
│   └── dev.sh                     # Unified local dev launcher
├── legacy/living-garden/          # Preserved original v3 Living Garden codebase
├── docker-compose.yml
└── .github/workflows/ci.yml
```

## 3. Non-Blocking Frame Processing Pipeline

To prevent latency accumulation when camera input exceeds inference speed (e.g., on CPU-only hosts):

1. Incoming JPEG frames arrive on `/ws/inference/{session_id}` and are stored in a single-slot `_latest_frame` buffer.
2. If the inference worker is busy when a newer frame arrives, the older unprocessed frame is replaced immediately and `dropped_frames` is incremented.
3. The background asyncio worker offloads OpenCV decoding, YOLO detection, and ByteTrack updates to a worker thread via `asyncio.to_thread()`, keeping the FastAPI event loop unblocked for WebRTC signaling and REST requests.
4. Target inference FPS and optional `frame_skip` allow predictable CPU/GPU load capping.

## 4. iOS Safari WebRTC Compatibility Design

Building directly on the root-cause findings preserved in `legacy/living-garden/CAMERA_STREAM_REVIEW.md`:
- `PhoneCameraPage.tsx` always reveals the `<video playsInline muted autoPlay>` preview element, attaches `srcObject`, calls `.play()`, and waits via `waitForLiveVideoFrames()` for an unmuted track with non-zero dimensions before sending `camera-info` and the WebRTC SDP offer.
- `scripts/generate_certs.sh` generates a SAN TLS certificate covering `localhost`, `127.0.0.1`, and the laptop's LAN IP so iOS Safari allows camera access over `https://<LAN-IP>:5173`.
