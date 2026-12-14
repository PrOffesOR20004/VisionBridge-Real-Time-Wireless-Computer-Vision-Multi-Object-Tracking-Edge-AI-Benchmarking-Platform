"""Integration tests for real YOLO detector (PyTorch + ONNX) and non-blocking VisionPipeline."""

from __future__ import annotations

import asyncio
from pathlib import Path

import cv2
import numpy as np
import pytest
import torch

from app.config import Settings
from app.core.detector import ObjectDetector
from app.core.pipeline import VisionPipeline
from app.core.synthetic import generate_synthetic_moving_frame
from app.models.schemas import ObjectCategory, SessionState

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"


def _sample_image() -> np.ndarray:
    """Use a real COCO128 image if cached locally, else a deterministic synthetic frame."""
    coco_dir = Path(__file__).resolve().parent.parent.parent / "datasets" / "coco128" / "images" / "train2017"
    if coco_dir.exists():
        imgs = sorted(coco_dir.glob("*.jpg"))
        if imgs:
            img = cv2.imread(str(imgs[0]))
            if img is not None:
                return img
    return generate_synthetic_moving_frame(1, 640, 480)


def test_pytorch_cpu_inference_works():
    det = ObjectDetector(model_name="yolo11n.pt", model_dir=str(MODEL_DIR), backend="pytorch", device="cpu")
    det.load()
    assert det.loaded
    assert det.resolved_device == "cpu"

    img = _sample_image()
    items, latency_ms = det.detect(img, conf_threshold=0.25)
    assert latency_ms > 0.0
    for item in items:
        assert item.category in ObjectCategory
        assert 0.0 <= item.confidence <= 1.0
        assert item.bbox.width > 0 and item.bbox.height > 0


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA GPU not available")
def test_pytorch_cuda_inference_works():
    det = ObjectDetector(model_name="yolo11n.pt", model_dir=str(MODEL_DIR), backend="pytorch", device="cuda")
    det.load()
    assert det.resolved_device == "cuda"

    img = _sample_image()
    items, latency_ms = det.detect(img, conf_threshold=0.25)
    assert latency_ms > 0.0
    assert isinstance(items, list)


def test_onnx_export_and_inference_works():
    det = ObjectDetector(model_name="yolo11n.pt", model_dir=str(MODEL_DIR), backend="onnx", device="cpu")
    det.load()
    assert det.loaded
    assert det.backend == "onnx"
    assert det.model_file_path is not None and det.model_file_path.suffix == ".onnx"

    img = _sample_image()
    items, latency_ms = det.detect(img, conf_threshold=0.25)
    assert latency_ms > 0.0
    for item in items:
        assert item.category in ObjectCategory


@pytest.mark.asyncio
async def test_pipeline_latest_frame_wins_and_report():
    det = ObjectDetector(model_name="yolo11n.pt", model_dir=str(MODEL_DIR), backend="pytorch", device="cpu")
    det.load()
    cfg = Settings(model_dir=str(MODEL_DIR), target_inference_fps=30.0)
    pipe = VisionPipeline(session_id="test-pipe", detector=det, settings=cfg)

    # Submit 5 frames rapidly BEFORE starting worker -> 4 stale frames must be dropped
    img = _sample_image()
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    jpeg_bytes = buf.tobytes()

    for _ in range(5):
        pipe.submit_frame_bytes(jpeg_bytes)

    assert pipe.metrics.received_frames == 5
    assert pipe.metrics.dropped_frames == 4

    results = []

    async def on_res(r):
        results.append(r)

    pipe.add_listener(on_res)
    pipe.start_worker()
    await asyncio.sleep(0.5)
    await pipe.stop_worker()

    assert len(results) >= 1
    assert pipe.state == SessionState.STOPPED

    report = pipe.get_summary_report()
    assert report.session_id == "test-pipe"
    assert report.metrics.processed_frames >= 1
