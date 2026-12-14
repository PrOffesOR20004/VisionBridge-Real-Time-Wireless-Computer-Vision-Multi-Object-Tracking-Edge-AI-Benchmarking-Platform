"""Session analytics, controls, runtime configuration, and report export endpoints."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from app.models.schemas import (
    PipelineConfigUpdate,
    SessionState,
    SessionSummaryReport,
)
from app.state import AppState

router = APIRouter(prefix="/api/sessions/{session_id}", tags=["analytics"])


def _require_host(request: Request, session_id: str, token: str):
    state: AppState = request.app.state.vb
    sess = state.pairing.get_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found or expired")
    if not sess.verify_host(token):
        raise HTTPException(status_code=401, detail="Invalid host session token")
    return state, sess


@router.get("/stats", response_model=SessionSummaryReport)
async def get_session_stats(
    session_id: str,
    request: Request,
    x_session_token: str = Header(default="", alias="X-Session-Token"),
) -> SessionSummaryReport:
    state, _ = _require_host(request, session_id, x_session_token)
    pipeline = state.get_or_create_pipeline(session_id)
    return pipeline.get_summary_report()


@router.post("/control/{action}")
async def control_session(
    session_id: str,
    action: str,
    request: Request,
    x_session_token: str = Header(default="", alias="X-Session-Token"),
) -> dict[str, Any]:
    state, _ = _require_host(request, session_id, x_session_token)
    pipeline = state.get_or_create_pipeline(session_id)

    if action in ("start", "resume"):
        pipeline.set_state(SessionState.RUNNING)
        pipeline.start_worker()
    elif action == "pause":
        pipeline.set_state(SessionState.PAUSED)
    elif action == "stop":
        pipeline.set_state(SessionState.STOPPED)
    elif action == "clear":
        pipeline.clear_history()
    else:
        raise HTTPException(
            status_code=400,
            detail="Action must be one of: start, pause, resume, stop, clear",
        )

    return {"session_id": session_id, "action": action, "state": pipeline.state.value}


@router.patch("/config")
async def update_pipeline_config(
    session_id: str,
    body: PipelineConfigUpdate,
    request: Request,
    x_session_token: str = Header(default="", alias="X-Session-Token"),
) -> dict[str, Any]:
    state, _ = _require_host(request, session_id, x_session_token)
    pipeline = state.get_or_create_pipeline(session_id)
    pipeline.apply_config(body)
    return {
        "session_id": session_id,
        "detection_confidence": pipeline.detection_confidence,
        "tracking_threshold": pipeline.tracker.match_iou_thresh,
        "max_lost_seconds": pipeline.tracker.max_lost_seconds,
        "min_detection_area": pipeline.tracker.min_detection_area,
        "target_inference_fps": pipeline.target_inference_fps,
        "frame_skip": pipeline.frame_skip,
        "input_resolution": pipeline.detector.input_resolution,
        "inference_backend": pipeline.detector.backend,
        "device": pipeline.detector.resolved_device,
    }


@router.get("/export")
async def export_session_report(
    session_id: str,
    request: Request,
    fmt: str = Query(default="json", pattern="^(json|csv)$"),
    x_session_token: str = Header(default="", alias="X-Session-Token"),
):
    state, _ = _require_host(request, session_id, x_session_token)
    pipeline = state.get_or_create_pipeline(session_id)
    report = pipeline.get_summary_report()

    if fmt == "json":
        return JSONResponse(
            content=report.model_dump(),
            headers={
                "Content-Disposition": f'attachment; filename="visionbridge-session-{session_id}.json"'
            },
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "track_id",
            "label",
            "category",
            "original_class",
            "confidence",
            "x1",
            "y1",
            "x2",
            "y2",
            "first_detected_at",
            "last_detected_at",
            "frames_seen",
            "status",
        ]
    )
    for t in report.tracks:
        writer.writerow(
            [
                t.track_id,
                t.label,
                t.category.value,
                t.original_class,
                t.confidence,
                t.bbox.x1,
                t.bbox.y1,
                t.bbox.x2,
                t.bbox.y2,
                t.first_detected_at,
                t.last_detected_at,
                t.frames_seen,
                t.status.value,
            ]
        )
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="visionbridge-tracks-{session_id}.csv"'
        },
    )
