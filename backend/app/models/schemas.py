"""Pydantic schemas for VisionBridge REST API, WebSocket messages, and telemetry."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ObjectCategory(str, Enum):
    HUMAN = "HUMAN"
    ANIMAL = "ANIMAL"
    BIRD = "BIRD"
    VEHICLE = "VEHICLE"
    OTHER = "OTHER"


class TrackStatus(str, Enum):
    ACTIVE = "active"
    LOST = "lost"
    EXPIRED = "expired"


class SessionState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"


class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    height: float
    cx: float
    cy: float


class DetectionItem(BaseModel):
    class_id: int
    original_class: str
    category: ObjectCategory
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BoundingBox


class TrackedObject(BaseModel):
    track_id: int
    label: str
    category: ObjectCategory
    original_class: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BoundingBox
    first_detected_at: float
    last_detected_at: float
    frames_seen: int
    status: TrackStatus


class CategoryCounts(BaseModel):
    HUMAN: int = 0
    ANIMAL: int = 0
    BIRD: int = 0
    VEHICLE: int = 0
    OTHER: int = 0
    total: int = 0


class HardwareMetrics(BaseModel):
    cpu_percent: float = 0.0
    ram_used_mb: float = 0.0
    ram_total_mb: float = 0.0
    ram_percent: float = 0.0
    gpu_available: bool = False
    gpu_name: str | None = None
    gpu_utilization_percent: float | None = None
    gpu_memory_used_mb: float | None = None
    gpu_memory_total_mb: float | None = None


class PerformanceMetrics(BaseModel):
    current_fps: float = 0.0
    average_fps: float = 0.0
    video_fps: float = 0.0
    inference_latency_ms: float = 0.0
    average_inference_latency_ms: float = 0.0
    median_inference_latency_ms: float = 0.0
    p95_inference_latency_ms: float = 0.0
    p99_inference_latency_ms: float = 0.0
    e2e_latency_ms: float = 0.0
    dropped_frames: int = 0
    processed_frames: int = 0
    received_frames: int = 0
    average_confidence: float = 0.0
    backend: str = "pytorch"
    device: str = "cpu"
    model_name: str = "yolo11n.pt"
    hardware: HardwareMetrics = Field(default_factory=HardwareMetrics)


class TelemetryPoint(BaseModel):
    timestamp: float
    fps: float
    inference_latency_ms: float
    e2e_latency_ms: float
    active_objects: int
    cpu_percent: float
    gpu_utilization_percent: float | None = None


class FrameInferenceResult(BaseModel):
    frame_id: int
    timestamp: float
    frame_width: int
    frame_height: int
    session_state: SessionState
    tracks: list[TrackedObject]
    active_counts: CategoryCounts
    cumulative_counts: CategoryCounts
    metrics: PerformanceMetrics


class PipelineConfigUpdate(BaseModel):
    detection_confidence: float | None = Field(default=None, ge=0.05, le=0.95)
    tracking_threshold: float | None = Field(default=None, ge=0.05, le=0.95)
    max_lost_seconds: float | None = Field(default=None, ge=0.5, le=30.0)
    min_detection_area: int | None = Field(default=None, ge=0, le=500000)
    target_inference_fps: float | None = Field(default=None, ge=1.0, le=60.0)
    frame_skip: int | None = Field(default=None, ge=0, le=10)
    input_resolution: int | None = Field(default=None, ge=160, le=1280)
    inference_backend: str | None = Field(default=None, pattern="^(pytorch|onnx)$")
    device: str | None = Field(default=None, pattern="^(auto|cuda|cpu)$")


class SessionCreateResponse(BaseModel):
    session_id: str
    pin: str
    pairing_token: str
    host_token: str
    expires_at: float
    phone_url: str
    qr_data_url: str
    ice_servers: list[dict[str, Any]]


class PairRequest(BaseModel):
    pin: str | None = Field(default=None, min_length=6, max_length=6)
    pairing_token: str | None = Field(default=None, min_length=16, max_length=128)


class PairResponse(BaseModel):
    session_id: str
    phone_token: str
    ice_servers: list[dict[str, Any]]
    expires_at: float


class SessionSummaryReport(BaseModel):
    session_id: str
    exported_at: float
    session_state: SessionState
    model_name: str
    inference_backend: str
    device: str
    active_counts: CategoryCounts
    cumulative_counts: CategoryCounts
    metrics: PerformanceMetrics
    tracks: list[TrackedObject]
    telemetry_history: list[TelemetryPoint]
