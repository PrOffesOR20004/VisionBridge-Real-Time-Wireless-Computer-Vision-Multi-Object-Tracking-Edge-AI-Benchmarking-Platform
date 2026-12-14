"""Unified YOLO object detection engine supporting PyTorch (Ultralytics) and ONNX Runtime.

Features:
- Real pretrained COCO YOLO inference (default: yolo11n.pt)
- Automatic CUDA detection with graceful CPU fallback
- Explicit model warm-up on load
- Native ONNX Runtime backend with letterbox preprocessing & NMS postprocessing
- ONNX export utility from the PyTorch model
- Strict COCO -> 5-category mapping preserving original model class internally
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch

from app.core.categories import map_class_id_to_category
from app.models.schemas import BoundingBox, DetectionItem

logger = logging.getLogger(__name__)


def _letterbox(
    image: np.ndarray,
    new_shape: int = 640,
    color: tuple[int, int, int] = (114, 114, 114),
) -> tuple[np.ndarray, float, tuple[float, float]]:
    """Resize and pad image while preserving aspect ratio (standard YOLO letterbox)."""
    shape = image.shape[:2]  # (h, w)
    r = min(new_shape / shape[0], new_shape / shape[1])
    new_unpad = (int(round(shape[1] * r)), int(round(shape[0] * r)))
    dw = (new_shape - new_unpad[0]) / 2.0
    dh = (new_shape - new_unpad[1]) / 2.0

    if shape[::-1] != new_unpad:
        image = cv2.resize(image, new_unpad, interpolation=cv2.INTER_LINEAR)

    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    image = cv2.copyMakeBorder(image, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)
    return image, r, (dw, dh)


def _nms_xyxy(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float = 0.45) -> list[int]:
    """Pure NumPy Non-Maximum Suppression over [x1, y1, x2, y2] boxes."""
    if len(boxes) == 0:
        return []
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]
    keep: list[int] = []

    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h
        iou = inter / np.maximum(areas[i] + areas[order[1:]] - inter, 1e-6)
        inds = np.where(iou <= iou_threshold)[0]
        order = order[inds + 1]
    return keep


class ObjectDetector:
    """Thread-safe pretrained YOLO detector with PyTorch and ONNX Runtime backends."""

    def __init__(
        self,
        model_name: str = "yolo11n.pt",
        model_dir: str = "models",
        backend: str = "pytorch",
        device: str = "auto",
        input_resolution: int = 640,
    ) -> None:
        self.model_name = model_name
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.backend = backend
        self.requested_device = device
        self.input_resolution = input_resolution

        self.resolved_device: str = self._resolve_device(device)
        self._lock = threading.RLock()
        self._yolo_model: Any = None
        self._ort_session: Any = None
        self._ort_input_name: str = "images"
        self.model_file_path: Path | None = None
        self.model_size_mb: float = 0.0
        self.loaded: bool = False

    @staticmethod
    def _resolve_device(requested: str) -> str:
        if requested == "cpu":
            return "cpu"
        if requested == "cuda":
            if torch.cuda.is_available():
                return "cuda"
            logger.warning("CUDA requested but not available; falling back to CPU.")
            return "cpu"
        return "cuda" if torch.cuda.is_available() else "cpu"

    def load(self) -> None:
        """Load the configured model backend and perform warm-up inference."""
        with self._lock:
            self.resolved_device = self._resolve_device(self.requested_device)
            if self.backend == "onnx":
                self._load_onnx()
            else:
                self._load_pytorch()
            self.loaded = True
            self.warmup()

    def _pt_path(self) -> Path:
        candidate = Path(self.model_name)
        if candidate.is_absolute() and candidate.exists():
            return candidate
        return self.model_dir / candidate.name

    def _onnx_path(self) -> Path:
        stem = Path(self.model_name).stem
        return self.model_dir / f"{stem}_{self.input_resolution}.onnx"

    def _load_pytorch(self) -> None:
        from ultralytics import YOLO

        pt_path = self._pt_path()
        # Ultralytics downloads the pretrained weights automatically if not yet cached
        prev_cwd = os.getcwd()
        try:
            os.chdir(self.model_dir)
            self._yolo_model = YOLO(pt_path.name if not pt_path.exists() else str(pt_path))
        finally:
            os.chdir(prev_cwd)

        self._ort_session = None
        self.model_file_path = pt_path if pt_path.exists() else Path(self.model_name)
        if self.model_file_path.exists():
            self.model_size_mb = round(self.model_file_path.stat().st_size / (1024 * 1024), 2)
        logger.info(
            "Loaded PyTorch YOLO model=%s device=%s size=%.2fMB",
            self.model_name,
            self.resolved_device,
            self.model_size_mb,
        )

    def export_onnx(self, imgsz: int | None = None) -> Path:
        """Export the PyTorch YOLO model to ONNX format and return the .onnx path."""
        with self._lock:
            res = imgsz or self.input_resolution
            target_onnx = self.model_dir / f"{Path(self.model_name).stem}_{res}.onnx"
            if target_onnx.exists():
                return target_onnx

            if self._yolo_model is None:
                self._load_pytorch()

            exported = self._yolo_model.export(
                format="onnx",
                imgsz=res,
                simplify=False,
                opset=17,
                dynamic=False,
            )
            exported_path = Path(str(exported))
            if exported_path != target_onnx and exported_path.exists():
                exported_path.replace(target_onnx)
            logger.info("Exported ONNX model to %s", target_onnx)
            return target_onnx

    def _load_onnx(self) -> None:
        import onnxruntime as ort

        onnx_path = self._onnx_path()
        if not onnx_path.exists():
            onnx_path = self.export_onnx(self.input_resolution)

        available_providers = ort.get_available_providers()
        if self.resolved_device == "cuda" and "CUDAExecutionProvider" in available_providers:
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        else:
            providers = ["CPUExecutionProvider"]
            self.resolved_device = "cpu"

        sess_opts = ort.SessionOptions()
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._ort_session = ort.InferenceSession(
            str(onnx_path), sess_options=sess_opts, providers=providers
        )
        self._ort_input_name = self._ort_session.get_inputs()[0].name
        self.model_file_path = onnx_path
        self.model_size_mb = round(onnx_path.stat().st_size / (1024 * 1024), 2)
        logger.info(
            "Loaded ONNX Runtime model=%s providers=%s size=%.2fMB",
            onnx_path.name,
            self._ort_session.get_providers(),
            self.model_size_mb,
        )

    def warmup(self, runs: int = 2) -> None:
        """Run dummy frames through the active backend to warm up kernels/caches."""
        dummy = np.zeros((self.input_resolution, self.input_resolution, 3), dtype=np.uint8)
        for _ in range(runs):
            self.detect(dummy, conf_threshold=0.5)

    def switch_configuration(
        self,
        *,
        backend: str | None = None,
        device: str | None = None,
        input_resolution: int | None = None,
    ) -> None:
        """Switch inference backend, device, or input resolution cleanly."""
        with self._lock:
            changed = False
            if backend is not None and backend != self.backend:
                self.backend = backend
                changed = True
            if device is not None and device != self.requested_device:
                self.requested_device = device
                changed = True
            if input_resolution is not None and input_resolution != self.input_resolution:
                self.input_resolution = input_resolution
                changed = True
            if changed or not self.loaded:
                self.load()

    def detect(
        self,
        frame_bgr: np.ndarray,
        conf_threshold: float = 0.25,
        iou_threshold: float = 0.45,
    ) -> tuple[list[DetectionItem], float]:
        """Run object detection on a BGR OpenCV frame.

        Returns (detections, inference_latency_ms).
        """
        if frame_bgr is None or frame_bgr.size == 0:
            return [], 0.0

        with self._lock:
            if not self.loaded:
                self.load()

            t0 = time.perf_counter()
            if self.backend == "onnx" and self._ort_session is not None:
                detections = self._detect_onnx(frame_bgr, conf_threshold, iou_threshold)
            else:
                detections = self._detect_pytorch(frame_bgr, conf_threshold, iou_threshold)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return detections, latency_ms

    def _detect_pytorch(
        self,
        frame_bgr: np.ndarray,
        conf_threshold: float,
        iou_threshold: float,
    ) -> list[DetectionItem]:
        results = self._yolo_model.predict(
            source=frame_bgr,
            conf=conf_threshold,
            iou=iou_threshold,
            imgsz=self.input_resolution,
            device=self.resolved_device,
            verbose=False,
        )
        if not results:
            return []

        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            return []

        xyxy = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        clss = boxes.cls.cpu().numpy().astype(int)

        return self._parse_boxes(xyxy, confs, clss, frame_bgr.shape[1], frame_bgr.shape[0])

    def _detect_onnx(
        self,
        frame_bgr: np.ndarray,
        conf_threshold: float,
        iou_threshold: float,
    ) -> list[DetectionItem]:
        orig_h, orig_w = frame_bgr.shape[:2]
        padded, ratio, (dw, dh) = _letterbox(frame_bgr, self.input_resolution)
        rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
        blob = rgb.astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))[None, ...]  # (1, 3, H, W)

        outputs = self._ort_session.run(None, {self._ort_input_name: blob})
        preds = outputs[0]
        # Ultralytics YOLOv8/YOLO11 ONNX output shape is (1, 84, N) -> transpose to (N, 84)
        if preds.ndim == 3:
            preds = preds[0]
        if preds.shape[0] < preds.shape[1]:
            preds = preds.T

        boxes_cxcywh = preds[:, :4]
        class_scores = preds[:, 4:]
        class_ids = np.argmax(class_scores, axis=1)
        confidences = class_scores[np.arange(len(preds)), class_ids]

        mask = confidences >= conf_threshold
        if not np.any(mask):
            return []

        boxes_cxcywh = boxes_cxcywh[mask]
        confidences = confidences[mask]
        class_ids = class_ids[mask]

        # Convert cx,cy,w,h -> x1,y1,x2,y2 in letterboxed coordinates
        x1 = boxes_cxcywh[:, 0] - boxes_cxcywh[:, 2] * 0.5
        y1 = boxes_cxcywh[:, 1] - boxes_cxcywh[:, 3] * 0.5
        x2 = boxes_cxcywh[:, 0] + boxes_cxcywh[:, 2] * 0.5
        y2 = boxes_cxcywh[:, 1] + boxes_cxcywh[:, 3] * 0.5

        # Undo letterbox padding & scaling
        x1 = np.clip((x1 - dw) / ratio, 0, orig_w)
        y1 = np.clip((y1 - dh) / ratio, 0, orig_h)
        x2 = np.clip((x2 - dw) / ratio, 0, orig_w)
        y2 = np.clip((y2 - dh) / ratio, 0, orig_h)
        xyxy = np.stack([x1, y1, x2, y2], axis=1)

        keep = _nms_xyxy(xyxy, confidences, iou_threshold=iou_threshold)
        return self._parse_boxes(
            xyxy[keep], confidences[keep], class_ids[keep], orig_w, orig_h
        )

    @staticmethod
    def _parse_boxes(
        xyxy: np.ndarray,
        confs: np.ndarray,
        clss: np.ndarray,
        frame_w: int,
        frame_h: int,
    ) -> list[DetectionItem]:
        items: list[DetectionItem] = []
        for box, conf, cls_id in zip(xyxy, confs, clss, strict=False):
            try:
                original_class, category = map_class_id_to_category(int(cls_id))
            except ValueError:
                logger.warning("Ignoring unsupported model class_id=%s", cls_id)
                continue

            x1 = float(np.clip(box[0], 0.0, frame_w))
            y1 = float(np.clip(box[1], 0.0, frame_h))
            x2 = float(np.clip(box[2], 0.0, frame_w))
            y2 = float(np.clip(box[3], 0.0, frame_h))
            w = max(0.0, x2 - x1)
            h = max(0.0, y2 - y1)
            if w <= 1.0 or h <= 1.0:
                continue

            items.append(
                DetectionItem(
                    class_id=int(cls_id),
                    original_class=original_class,
                    category=category,
                    confidence=round(float(conf), 4),
                    bbox=BoundingBox(
                        x1=round(x1, 2),
                        y1=round(y1, 2),
                        x2=round(x2, 2),
                        y2=round(y2, 2),
                        width=round(w, 2),
                        height=round(h, 2),
                        cx=round(x1 + w * 0.5, 2),
                        cy=round(y1 + h * 0.5, 2),
                    ),
                )
            )
        return items
