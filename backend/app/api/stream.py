"""WebSocket endpoints for WebRTC signaling and non-blocking AI frame inference."""

from __future__ import annotations

import asyncio
import json
import logging

import cv2
import numpy as np
from fastapi import (
    APIRouter,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)

from app.models.schemas import FrameInferenceResult
from app.state import AppState

logger = logging.getLogger(__name__)

router = APIRouter(tags=["streaming"])


@router.websocket("/ws/signal/{session_id}")
async def websocket_signaling(
    websocket: WebSocket,
    session_id: str,
    role: str = Query(..., pattern="^(host|phone)$"),
    token: str = Query(..., min_length=8),
) -> None:
    """Authenticated WebRTC signaling WebSocket between host (laptop) and phone."""
    state: AppState = websocket.app.state.vb
    sess = state.pairing.get_session(session_id)
    if sess is None:
        await websocket.close(code=4404, reason="Session not found or expired")
        return

    authorized = sess.verify_host(token) if role == "host" else sess.verify_phone(token)
    if not authorized:
        await websocket.close(code=4401, reason="Unauthorized signaling token")
        return

    await state.signaling.connect(session_id, role, websocket)
    if role == "host":
        sess.host_connected = True
    else:
        sess.phone_connected = True

    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw) > 131_072:
                await websocket.send_json({"type": "error", "detail": "Message too large"})
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON"})
                continue
            if not isinstance(payload, dict):
                continue

            if role == "phone" and payload.get("type") == "camera-info":
                sess.camera_info = {
                    k: payload.get(k) for k in ("facing", "width", "height") if k in payload
                }

            ok = await state.signaling.relay(session_id, role, payload)
            if not ok:
                await websocket.send_json({"type": "error", "detail": "Disallowed message type"})
    except WebSocketDisconnect:
        pass
    finally:
        if role == "host":
            sess.host_connected = False
        else:
            sess.phone_connected = False
        await state.signaling.disconnect(session_id, role, websocket)


@router.websocket("/ws/inference/{session_id}")
async def websocket_inference(
    websocket: WebSocket,
    session_id: str,
    token: str = Query(..., min_length=8),
) -> None:
    """Non-blocking binary JPEG frame ingestion + live JSON inference/tracking stream."""
    state: AppState = websocket.app.state.vb
    sess = state.pairing.get_session(session_id)
    if sess is None:
        await websocket.close(code=4404, reason="Session not found or expired")
        return
    if not sess.verify_host(token):
        await websocket.close(code=4401, reason="Unauthorized host token")
        return

    await websocket.accept()
    pipeline = state.get_or_create_pipeline(session_id)

    async def send_result(result: FrameInferenceResult) -> None:
        try:
            await websocket.send_text(result.model_dump_json())
        except Exception:
            pass

    pipeline.add_listener(send_result)
    max_bytes = state.settings.max_frame_bytes

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break

            frame_bytes = message.get("bytes")
            if frame_bytes is not None:
                if len(frame_bytes) <= max_bytes:
                    pipeline.submit_frame_bytes(frame_bytes)
                else:
                    pipeline.metrics.record_dropped(1)
                continue

            text_data = message.get("text")
            if text_data:
                try:
                    cmd = json.loads(text_data)
                    if isinstance(cmd, dict) and cmd.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                except json.JSONDecodeError:
                    pass
    except WebSocketDisconnect:
        pass
    finally:
        pipeline.remove_listener(send_result)


@router.post("/api/sessions/{session_id}/frame", response_model=FrameInferenceResult)
async def infer_single_frame(
    session_id: str,
    request: Request,
    file: UploadFile = File(...),
    x_session_token: str = Header(default="", alias="X-Session-Token"),
) -> FrameInferenceResult:
    """Process a single uploaded image frame synchronously (useful for tests & verification)."""
    state: AppState = request.app.state.vb
    sess = state.pairing.get_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if not sess.verify_host(x_session_token):
        raise HTTPException(status_code=401, detail="Invalid host session token")

    data = await file.read()
    if len(data) == 0 or len(data) > state.settings.max_frame_bytes * 4:
        raise HTTPException(status_code=400, detail="Invalid or oversized image payload")

    arr = np.frombuffer(data, dtype=np.uint8)
    frame_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame_bgr is None:
        raise HTTPException(status_code=400, detail="Unable to decode image frame")

    pipeline = state.get_or_create_pipeline(session_id)
    pipeline.metrics.record_received()
    return await asyncio.to_thread(pipeline.process_frame_sync, frame_bgr)
