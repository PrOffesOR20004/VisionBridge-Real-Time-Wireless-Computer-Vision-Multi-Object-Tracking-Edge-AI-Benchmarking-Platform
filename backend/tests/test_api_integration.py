"""End-to-end FastAPI HTTP + WebSocket integration tests (pairing, signaling, inference, export)."""

from __future__ import annotations

from pathlib import Path

import cv2
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.core.synthetic import generate_synthetic_moving_frame
from app.main import create_app

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"


@pytest.fixture(scope="module")
def client():
    cfg = Settings(
        model_name="yolo11n.pt",
        model_dir=str(MODEL_DIR),
        inference_backend="pytorch",
        device="auto",
    )
    app = create_app(settings=cfg, load_model_on_startup=True)
    with TestClient(app) as tc:
        yield tc


def test_health_system_and_categories_and_security_headers(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["model_loaded"] is True
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("Referrer-Policy") == "no-referrer"

    sys_res = client.get("/api/system")
    assert sys_res.status_code == 200
    assert "hardware" in sys_res.json()

    cat_res = client.get("/api/categories")
    assert cat_res.status_code == 200
    assert cat_res.json()["categories"] == ["HUMAN", "ANIMAL", "BIRD", "VEHICLE", "OTHER"]


def test_full_pairing_webrtc_signaling_inference_and_export_e2e(client: TestClient):
    # 1. Create session (QR + PIN + host token)
    create_res = client.post("/api/sessions")
    assert create_res.status_code == 200
    sess = create_res.json()
    sid = sess["session_id"]
    host_token = sess["host_token"]
    assert sess["qr_data_url"].startswith("data:image/png;base64,")
    assert len(sess["pin"]) == 6

    # 2. Pair phone using single-use pairing token
    pair_res = client.post(
        f"/api/sessions/{sid}/pair",
        json={"pairing_token": sess["pairing_token"]},
    )
    assert pair_res.status_code == 200
    phone_token = pair_res.json()["phone_token"]
    assert phone_token and phone_token != host_token

    # 3. Verify single-use enforcement
    dup_res = client.post(
        f"/api/sessions/{sid}/pair",
        json={"pairing_token": sess["pairing_token"]},
    )
    assert dup_res.status_code == 409

    # 4. WebRTC Signaling WebSocket relay (phone <-> host)
    with (
        client.websocket_connect(f"/ws/signal/{sid}?role=host&token={host_token}") as ws_host,
        client.websocket_connect(f"/ws/signal/{sid}?role=phone&token={phone_token}") as ws_phone,
    ):
        # Peer joined notifications
        msg_h = ws_host.receive_json()
        msg_p = ws_phone.receive_json()
        assert msg_h["type"] == "peer-joined" and msg_h["role"] == "phone"
        assert msg_p["type"] == "peer-joined" and msg_p["role"] == "host"

        # Phone sends offer -> Host receives it
        ws_phone.send_json({"type": "offer", "sdp": {"type": "offer", "sdp": "v=0..."}})
        relayed_offer = ws_host.receive_json()
        assert relayed_offer["type"] == "offer"
        assert relayed_offer["from"] == "phone"

        # Host sends answer -> Phone receives it
        ws_host.send_json({"type": "answer", "sdp": {"type": "answer", "sdp": "v=0..."}})
        relayed_answer = ws_phone.receive_json()
        assert relayed_answer["type"] == "answer"
        assert relayed_answer["from"] == "host"

        # Disallowed message type from phone ("answer") is rejected
        ws_phone.send_json({"type": "answer", "sdp": {}})
        err = ws_phone.receive_json()
        assert err["type"] == "error"

    # 5. Live frame inference over REST and WebSocket
    frame = generate_synthetic_moving_frame(5, 640, 480)
    ok, encoded = cv2.imencode(".jpg", frame)
    assert ok
    jpeg_bytes = encoded.tobytes()

    inf_res = client.post(
        f"/api/sessions/{sid}/frame",
        headers={"X-Session-Token": host_token},
        files={"file": ("frame.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert inf_res.status_code == 200
    body = inf_res.json()
    assert body["frame_width"] == 640 and body["frame_height"] == 480
    assert body["metrics"]["processed_frames"] >= 1

    with client.websocket_connect(f"/ws/inference/{sid}?token={host_token}") as ws_inf:
        ws_inf.send_bytes(jpeg_bytes)
        ws_result = ws_inf.receive_json()
        assert "metrics" in ws_result
        assert "active_counts" in ws_result
        assert "cumulative_counts" in ws_result

    # 6. Session controls & runtime config update
    headers = {"X-Session-Token": host_token}
    assert client.post(f"/api/sessions/{sid}/control/pause", headers=headers).json()["state"] == "paused"
    assert client.post(f"/api/sessions/{sid}/control/resume", headers=headers).json()["state"] == "running"
    cfg_res = client.patch(
        f"/api/sessions/{sid}/config",
        headers=headers,
        json={"detection_confidence": 0.45, "max_lost_seconds": 4.0},
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["detection_confidence"] == 0.45

    # 7. Export JSON & CSV reports
    exp_json = client.get(f"/api/sessions/{sid}/export?fmt=json", headers=headers)
    assert exp_json.status_code == 200
    assert exp_json.json()["session_id"] == sid

    exp_csv = client.get(f"/api/sessions/{sid}/export?fmt=csv", headers=headers)
    assert exp_csv.status_code == 200
    assert "track_id,label,category" in exp_csv.text

    # 8. Session termination & cleanup
    del_res = client.delete(f"/api/sessions/{sid}", headers=headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/sessions/{sid}/stats", headers=headers).status_code == 404
