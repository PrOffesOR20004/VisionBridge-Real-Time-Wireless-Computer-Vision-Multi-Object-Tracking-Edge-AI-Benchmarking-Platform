"""Real-time performance telemetry and hardware utilization monitoring."""

from __future__ import annotations

import time
from collections import deque

import numpy as np
import psutil

from app.models.schemas import HardwareMetrics, PerformanceMetrics, TelemetryPoint

# Optional NVIDIA NVML monitoring
try:
    import pynvml

    pynvml.nvmlInit()
    _NVML_AVAILABLE = True
    _NVML_HANDLE = pynvml.nvmlDeviceGetHandleByIndex(0)
    _NVML_NAME = pynvml.nvmlDeviceGetName(_NVML_HANDLE)
    if isinstance(_NVML_NAME, bytes):
        _NVML_NAME = _NVML_NAME.decode("utf-8", errors="ignore")
except Exception:
    _NVML_AVAILABLE = False
    _NVML_HANDLE = None
    _NVML_NAME = None


def collect_hardware_metrics() -> HardwareMetrics:
    """Collect real CPU, RAM, and NVIDIA GPU utilization metrics."""
    cpu_pct = float(psutil.cpu_percent(interval=None))
    vm = psutil.virtual_memory()
    ram_used_mb = round(vm.used / (1024 * 1024), 1)
    ram_total_mb = round(vm.total / (1024 * 1024), 1)
    ram_pct = round(float(vm.percent), 1)

    gpu_util: float | None = None
    gpu_mem_used: float | None = None
    gpu_mem_total: float | None = None

    if _NVML_AVAILABLE and _NVML_HANDLE is not None:
        try:
            util = pynvml.nvmlDeviceGetUtilizationRates(_NVML_HANDLE)
            mem = pynvml.nvmlDeviceGetMemoryInfo(_NVML_HANDLE)
            gpu_util = float(util.gpu)
            gpu_mem_used = round(mem.used / (1024 * 1024), 1)
            gpu_mem_total = round(mem.total / (1024 * 1024), 1)
        except Exception:
            pass

    return HardwareMetrics(
        cpu_percent=round(cpu_pct, 1),
        ram_used_mb=ram_used_mb,
        ram_total_mb=ram_total_mb,
        ram_percent=ram_pct,
        gpu_available=_NVML_AVAILABLE,
        gpu_name=_NVML_NAME,
        gpu_utilization_percent=gpu_util,
        gpu_memory_used_mb=gpu_mem_used,
        gpu_memory_total_mb=gpu_mem_total,
    )


class MetricsCollector:
    """Sliding-window FPS, latency, confidence, and hardware telemetry tracker."""

    def __init__(self, window_size: int = 120, history_size: int = 120) -> None:
        self._window_size = window_size
        self._history_size = history_size
        self._inference_latencies: deque[float] = deque(maxlen=window_size)
        self._e2e_latencies: deque[float] = deque(maxlen=window_size)
        self._frame_timestamps: deque[float] = deque(maxlen=window_size)
        self._received_timestamps: deque[float] = deque(maxlen=window_size)
        self._confidences: deque[float] = deque(maxlen=window_size)
        self._telemetry_history: deque[TelemetryPoint] = deque(maxlen=history_size)

        self.received_frames: int = 0
        self.processed_frames: int = 0
        self.dropped_frames: int = 0
        self._session_start_ts: float = time.time()
        self._last_hw_ts: float = 0.0
        self._cached_hw: HardwareMetrics = collect_hardware_metrics()
        self._last_history_ts: float = 0.0

    def reset(self) -> None:
        self._inference_latencies.clear()
        self._e2e_latencies.clear()
        self._frame_timestamps.clear()
        self._received_timestamps.clear()
        self._confidences.clear()
        self._telemetry_history.clear()
        self.received_frames = 0
        self.processed_frames = 0
        self.dropped_frames = 0
        self._session_start_ts = time.time()

    def record_received(self, ts: float | None = None) -> None:
        self.received_frames += 1
        self._received_timestamps.append(ts if ts is not None else time.time())

    def record_dropped(self, count: int = 1) -> None:
        self.dropped_frames += count

    def record_processed(
        self,
        *,
        inference_latency_ms: float,
        e2e_latency_ms: float,
        confidences: list[float],
        active_objects: int,
        ts: float | None = None,
    ) -> None:
        now = ts if ts is not None else time.time()
        self.processed_frames += 1
        self._inference_latencies.append(inference_latency_ms)
        self._e2e_latencies.append(e2e_latency_ms)
        self._frame_timestamps.append(now)
        if confidences:
            self._confidences.append(float(np.mean(confidences)))

        # Refresh hardware telemetry at most twice per second to avoid overhead
        if (now - self._last_hw_ts) >= 0.5:
            self._cached_hw = collect_hardware_metrics()
            self._last_hw_ts = now

        # Append time-series chart sample at ~2 Hz
        if (now - self._last_history_ts) >= 0.5:
            self._last_history_ts = now
            self._telemetry_history.append(
                TelemetryPoint(
                    timestamp=round(now, 3),
                    fps=round(self._compute_current_fps(), 2),
                    inference_latency_ms=round(inference_latency_ms, 2),
                    e2e_latency_ms=round(e2e_latency_ms, 2),
                    active_objects=active_objects,
                    cpu_percent=self._cached_hw.cpu_percent,
                    gpu_utilization_percent=self._cached_hw.gpu_utilization_percent,
                )
            )

    def _compute_current_fps(self) -> float:
        if len(self._frame_timestamps) < 2:
            return 0.0
        dt = self._frame_timestamps[-1] - self._frame_timestamps[0]
        if dt <= 1e-6:
            return 0.0
        return (len(self._frame_timestamps) - 1) / dt

    def _compute_video_fps(self) -> float:
        if len(self._received_timestamps) < 2:
            return 0.0
        dt = self._received_timestamps[-1] - self._received_timestamps[0]
        if dt <= 1e-6:
            return 0.0
        return (len(self._received_timestamps) - 1) / dt

    def snapshot(self, *, backend: str, device: str, model_name: str) -> PerformanceMetrics:
        now = time.time()
        if (now - self._last_hw_ts) >= 1.0:
            self._cached_hw = collect_hardware_metrics()
            self._last_hw_ts = now

        inf = np.array(self._inference_latencies, dtype=np.float64)
        e2e = np.array(self._e2e_latencies, dtype=np.float64)

        elapsed = max(1e-3, now - self._session_start_ts)
        avg_fps = self.processed_frames / elapsed if self.processed_frames > 0 else 0.0

        return PerformanceMetrics(
            current_fps=round(self._compute_current_fps(), 2),
            average_fps=round(avg_fps, 2),
            video_fps=round(self._compute_video_fps(), 2),
            inference_latency_ms=round(float(inf[-1]), 2) if len(inf) else 0.0,
            average_inference_latency_ms=round(float(np.mean(inf)), 2) if len(inf) else 0.0,
            median_inference_latency_ms=round(float(np.median(inf)), 2) if len(inf) else 0.0,
            p95_inference_latency_ms=round(float(np.percentile(inf, 95)), 2) if len(inf) else 0.0,
            p99_inference_latency_ms=round(float(np.percentile(inf, 99)), 2) if len(inf) else 0.0,
            e2e_latency_ms=round(float(e2e[-1]), 2) if len(e2e) else 0.0,
            dropped_frames=self.dropped_frames,
            processed_frames=self.processed_frames,
            received_frames=self.received_frames,
            average_confidence=round(float(np.mean(self._confidences)), 4)
            if self._confidences
            else 0.0,
            backend=backend,
            device=device,
            model_name=model_name,
            hardware=self._cached_hw,
        )

    def get_history(self) -> list[TelemetryPoint]:
        return list(self._telemetry_history)
