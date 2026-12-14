"""Unit tests for FPS, latency percentiles, dropped frames, and hardware telemetry."""

from __future__ import annotations

from app.core.metrics import MetricsCollector, collect_hardware_metrics


def test_metrics_collector_percentiles_and_fps():
    m = MetricsCollector(window_size=50, history_size=50)
    base_ts = 5000.0
    for i in range(20):
        ts = base_ts + i * 0.05  # 20 FPS
        m.record_received(ts)
        m.record_processed(
            inference_latency_ms=10.0 + i,
            e2e_latency_ms=15.0 + i,
            confidences=[0.8, 0.9],
            active_objects=2,
            ts=ts,
        )
    m.record_dropped(3)

    snap = m.snapshot(backend="pytorch", device="cuda", model_name="yolo11n.pt")
    assert snap.processed_frames == 20
    assert snap.received_frames == 20
    assert snap.dropped_frames == 3
    assert 18.0 <= snap.current_fps <= 22.0
    assert snap.median_inference_latency_ms == 19.5
    assert snap.p95_inference_latency_ms >= snap.median_inference_latency_ms
    assert snap.average_confidence == 0.85


def test_hardware_metrics_collection():
    hw = collect_hardware_metrics()
    assert hw.ram_total_mb > 0
    assert 0.0 <= hw.ram_percent <= 100.0
    assert hw.cpu_percent >= 0.0
