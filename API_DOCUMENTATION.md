# VisionBridge API Documentation

Base URL (local): `http://localhost:8000` (interactive OpenAPI docs at `/docs`).

## 1. System & Health Endpoints

### `GET /api/health`
Returns liveness, loaded model status, active inference backend/device, and active session count.

### `GET /api/system`
Returns OS, Python/PyTorch versions, CUDA device info, model metadata, and real-time CPU/RAM/GPU hardware telemetry.

### `GET /api/categories`
Returns the 5 application categories (`HUMAN`, `ANIMAL`, `BIRD`, `VEHICLE`, `OTHER`) and the exact 80-class COCO mapping table.

---

## 2. Device Pairing & Session Lifecycle

### `GET /api/ice-servers`
Returns configured STUN and TURN `RTCIceServer` entries (supports static credentials or time-limited `coturn` HMAC-SHA1 credentials).

### `POST /api/sessions`
Creates a new VisionBridge session and initializes its AI pipeline.
- **Rate limit**: 30 creations / 10 minutes per client IP.
- **Response (`200 OK`)**:
  ```json
  {
    "session_id": "string",
    "pin": "482913",
    "pairing_token": "cryptographic-single-use-token",
    "host_token": "host-auth-token",
    "expires_at": 1797244800.0,
    "phone_url": "https://192.168.1.50:5173/phone?sid=...&pt=...",
    "qr_data_url": "data:image/png;base64,...",
    "ice_servers": [{ "urls": ["stun:stun.l.google.com:19302"] }]
  }
  ```

### `POST /api/sessions/{session_id}/pair`
Claims a single-use pairing token (from QR scan) or PIN and issues a dedicated `phone_token`.
- **Body**: `{ "pairing_token": "..." }` or `{ "pin": "482913" }`
- **Errors**: `401` invalid credentials, `404` expired/unknown session, `409` already claimed, `429` rate-limited (10 failures / 10 min per IP).

### `POST /api/sessions/pair`
Pairs directly using only `{ "pin": "482913" }`.

### `DELETE /api/sessions/{session_id}`
Requires `X-Session-Token: <host_token>`. Closes signaling sockets, stops the AI pipeline worker, and removes the session.

---

## 3. WebSocket Endpoints

### `WS /ws/signal/{session_id}?role={host|phone}&token={token}`
Authenticated WebRTC signaling channel.
- **Phone → Host allowed types**: `offer`, `ice`, `camera-info`, `bye`, `ping`
- **Host → Phone allowed types**: `answer`, `ice`, `command`, `bye`, `ping`
- Any disallowed message type returns `{"type": "error", "detail": "Disallowed message type"}`.

### `WS /ws/inference/{session_id}?token={host_token}`
Non-blocking AI frame ingestion and telemetry stream.
- **Client → Server**: Binary JPEG frame bytes (max `512 KB` default). Latest-frame-wins queue drops stale pending frames and increments `dropped_frames`.
- **Server → Client**: JSON `FrameInferenceResult` containing `tracks`, `active_counts`, `cumulative_counts`, and `metrics`.

---

## 4. Session Analytics, Controls & Export

All endpoints below require header `X-Session-Token: <host_token>`.

- `POST /api/sessions/{session_id}/frame` — Multipart JPEG upload for synchronous single-frame inference.
- `GET /api/sessions/{session_id}/stats` — Returns full `SessionSummaryReport` (active/cumulative counts, performance metrics, track table, telemetry history).
- `POST /api/sessions/{session_id}/control/{action}` — `action` ∈ `start | pause | resume | stop | clear`.
- `PATCH /api/sessions/{session_id}/config` — Runtime update for `detection_confidence`, `tracking_threshold`, `max_lost_seconds`, `min_detection_area`, `target_inference_fps`, `frame_skip`, `input_resolution`, `inference_backend` (`pytorch` | `onnx`), `device` (`auto` | `cuda` | `cpu`).
- `GET /api/sessions/{session_id}/export?fmt={json|csv}` — Downloads a complete session report (JSON) or track log (CSV).

---

## 5. Benchmarking Endpoints

- `GET /api/benchmarks/results` — Returns the latest saved benchmark suite report (`backend/benchmarks/results/latest_benchmark.json`).
- `POST /api/benchmarks/quick-latency?frames=30` — Executes an on-demand latency check on the currently loaded detector.
