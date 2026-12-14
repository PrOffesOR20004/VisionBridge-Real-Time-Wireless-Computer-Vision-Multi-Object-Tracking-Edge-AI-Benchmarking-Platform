"""Health, system info, and category mapping endpoints."""

from __future__ import annotations

import platform
import time

import torch
from fastapi import APIRouter, Request

from app.core.categories import get_category_mapping_table
from app.core.metrics import collect_hardware_metrics
from app.state import AppState

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health(request: Request) -> dict:
    state: AppState = request.app.state.vb
    return {
        "status": "ok",
        "app": state.settings.app_name,
        "version": state.settings.app_version,
        "timestamp": round(time.time(), 3),
        "model_loaded": state.detector.loaded,
        "model_name": state.detector.model_name,
        "backend": state.detector.backend,
        "device": state.detector.resolved_device,
        "active_sessions": state.pairing.active_session_count(),
    }


@router.get("/system")
async def system_info(request: Request) -> dict:
    state: AppState = request.app.state.vb
    hw = collect_hardware_metrics()
    return {
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "torch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "model_name": state.detector.model_name,
        "model_size_mb": state.detector.model_size_mb,
        "inference_backend": state.detector.backend,
        "device": state.detector.resolved_device,
        "input_resolution": state.detector.input_resolution,
        "hardware": hw.model_dump(),
    }


@router.get("/categories")
async def categories() -> dict:
    return {
        "categories": ["HUMAN", "ANIMAL", "BIRD", "VEHICLE", "OTHER"],
        "mapping": get_category_mapping_table(),
    }
