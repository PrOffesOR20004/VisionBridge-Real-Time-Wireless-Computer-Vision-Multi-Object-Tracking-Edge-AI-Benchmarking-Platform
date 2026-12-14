"""Benchmark results retrieval and on-demand latency comparison endpoint."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from app.state import AppState

router = APIRouter(prefix="/api/benchmarks", tags=["benchmarks"])


@router.get("/results")
async def get_benchmark_results(request: Request) -> dict[str, Any]:
    state: AppState = request.app.state.vb
    out_dir = Path(state.settings.benchmark_output_dir)
    latest_file = out_dir / "latest_benchmark.json"
    if not latest_file.exists():
        return {"available": False, "results": None}
    try:
        data = json.loads(latest_file.read_text(encoding="utf-8"))
        return {"available": True, "results": data}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read benchmark results: {exc}") from exc


@router.post("/quick-latency")
async def run_quick_latency_benchmark(
    request: Request,
    frames: int = Query(default=30, ge=5, le=200),
) -> dict[str, Any]:
    """Run a quick live latency benchmark on the currently loaded detector."""
    import time

    import numpy as np

    from app.core.synthetic import generate_synthetic_moving_frame

    state: AppState = request.app.state.vb
    detector = state.detector

    def _run() -> dict[str, Any]:
        latencies: list[float] = []
        for idx in range(frames):
            frame = generate_synthetic_moving_frame(idx, width=640, height=480)
            _, ms = detector.detect(frame, conf_threshold=0.25)
            latencies.append(ms)
        arr = np.array(latencies, dtype=np.float64)
        mean_ms = float(np.mean(arr))
        return {
            "timestamp": round(time.time(), 3),
            "frames": frames,
            "model_name": detector.model_name,
            "backend": detector.backend,
            "device": detector.resolved_device,
            "input_resolution": detector.input_resolution,
            "model_size_mb": detector.model_size_mb,
            "average_fps": round(1000.0 / max(mean_ms, 1e-3), 2),
            "mean_latency_ms": round(mean_ms, 2),
            "median_latency_ms": round(float(np.median(arr)), 2),
            "p95_latency_ms": round(float(np.percentile(arr, 95)), 2),
            "p99_latency_ms": round(float(np.percentile(arr, 99)), 2),
        }

    return await asyncio.to_thread(_run)
