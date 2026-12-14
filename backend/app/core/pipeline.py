"""Non-blocking asynchronous frame processing pipeline with latest-frame-wins queue."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Awaitable, Callable

import cv2
import numpy as np

from app.config import Settings
from app.core.detector import ObjectDetector
from app.core.metrics import MetricsCollector
from app.core.tracker import ByteTracker
from app.models.schemas import (
    FrameInferenceResult,
    PipelineConfigUpdate,
    SessionState,
    SessionSummaryReport,
)

logger = logging.getLogger(__name__)


@dataclass
class _QueuedFrame:
    frame_bytes: bytes | None
    frame_bgr: np.ndarray | None
    received_at: float
    frame_id: int


class VisionPipeline:
    """Per-session async AI pipeline: latest-frame-wins queue -> YOLO -> ByteTrack -> Telemetry."""

    def __init__(
        self,
        session_id: str,
        detector: ObjectDetector,
        settings: Settings,
    ) -> None:
        self.session_id = session_id
        self.detector = detector
        self.settings = settings

        self.tracker = ByteTracker(
            track_high_thresh=settings.detection_confidence,
            track_low_thresh=max(0.10, settings.tracking_threshold * 0.6),
            new_track_thresh=max(settings.detection_confidence, 0.25),
            match_iou_thresh=settings.tracking_threshold,
            max_lost_seconds=settings.max_lost_seconds,
            min_detection_area=settings.min_detection_area,
        )
        self.metrics = MetricsCollector()

        self.state: SessionState = SessionState.RUNNING
        self.detection_confidence: float = settings.detection_confidence
        self.target_inference_fps: float = settings.target_inference_fps
        self.frame_skip: int = settings.frame_skip

        self._latest_frame: _QueuedFrame | None = None
        self._frame_event = asyncio.Event()
        self._worker_task: asyncio.Task[None] | None = None
        self._frame_counter: int = 0
        self._skip_counter: int = 0
        self._last_result: FrameInferenceResult | None = None
        self._listeners: set[Callable[[FrameInferenceResult], Awaitable[None]]] = set()
        self._stop_requested: bool = False

    def start_worker(self) -> None:
        if self._worker_task is None or self._worker_task.done():
            self._stop_requested = False
            self._worker_task = asyncio.create_task(self._worker_loop())

    async def stop_worker(self) -> None:
        self._stop_requested = True
        self.state = SessionState.STOPPED
        self._frame_event.set()
        if self._worker_task is not None:
            try:
                await asyncio.wait_for(self._worker_task, timeout=3.0)
            except asyncio.TimeoutError:
                self._worker_task.cancel()
            self._worker_task = None

    def add_listener(self, cb: Callable[[FrameInferenceResult], Awaitable[None]]) -> None:
        self._listeners.add(cb)

    def remove_listener(self, cb: Callable[[FrameInferenceResult], Awaitable[None]]) -> None:
        self._listeners.discard(cb)

    def submit_frame_bytes(self, jpeg_bytes: bytes) -> None:
        """Non-blocking enqueue of encoded image bytes. Replaces stale pending frame."""
        now = time.time()
        self.metrics.record_received(now)

        if self.state != SessionState.RUNNING:
            return

        if self.frame_skip > 0:
            self._skip_counter += 1
            if (self._skip_counter % (self.frame_skip + 1)) != 1:
                self.metrics.record_dropped(1)
                return

        self._frame_counter += 1
        if self._latest_frame is not None:
            # Latest-frame-wins: drop the stale unprocessed frame to avoid latency buildup
            self.metrics.record_dropped(1)

        self._latest_frame = _QueuedFrame(
            frame_bytes=jpeg_bytes,
            frame_bgr=None,
            received_at=now,
            frame_id=self._frame_counter,
        )
        self._frame_event.set()

    def submit_frame_bgr(self, frame_bgr: np.ndarray) -> None:
        """Non-blocking enqueue of a decoded BGR frame (used by synthetic/test mode)."""
        now = time.time()
        self.metrics.record_received(now)

        if self.state != SessionState.RUNNING:
            return

        self._frame_counter += 1
        if self._latest_frame is not None:
            self.metrics.record_dropped(1)

        self._latest_frame = _QueuedFrame(
            frame_bytes=None,
            frame_bgr=frame_bgr,
            received_at=now,
            frame_id=self._frame_counter,
        )
        self._frame_event.set()

    def process_frame_sync(
        self, frame_bgr: np.ndarray, *, received_at: float | None = None, frame_id: int | None = None
    ) -> FrameInferenceResult:
        """Synchronous single-frame inference + tracking (used in worker thread and tests)."""
        ts_recv = received_at if received_at is not None else time.time()
        fid = frame_id if frame_id is not None else (self._frame_counter + 1)
        h, w = frame_bgr.shape[:2]

        # Run detector at low threshold so ByteTrack stage-2 receives low-confidence candidates
        low_conf = min(self.tracker.track_low_thresh, self.detection_confidence)
        detections, inf_ms = self.detector.detect(frame_bgr, conf_threshold=low_conf)

        now = time.time()
        tracks = self.tracker.update(detections, timestamp=now)
        e2e_ms = (now - ts_recv) * 1000.0

        self.metrics.record_processed(
            inference_latency_ms=inf_ms,
            e2e_latency_ms=e2e_ms,
            confidences=[t.confidence for t in tracks],
            active_objects=len(tracks),
            ts=now,
        )

        result = FrameInferenceResult(
            frame_id=fid,
            timestamp=round(now, 3),
            frame_width=w,
            frame_height=h,
            session_state=self.state,
            tracks=tracks,
            active_counts=self.tracker.get_active_counts(),
            cumulative_counts=self.tracker.get_cumulative_counts(),
            metrics=self.metrics.snapshot(
                backend=self.detector.backend,
                device=self.detector.resolved_device,
                model_name=self.detector.model_name,
            ),
        )
        self._last_result = result
        return result

    async def _worker_loop(self) -> None:
        last_processed_ts = 0.0
        while not self._stop_requested:
            await self._frame_event.wait()
            self._frame_event.clear()

            if self._stop_requested:
                break

            item = self._latest_frame
            self._latest_frame = None
            if item is None or self.state != SessionState.RUNNING:
                continue

            # Respect target_inference_fps pacing
            min_interval = 1.0 / max(1.0, self.target_inference_fps)
            since_last = time.time() - last_processed_ts
            if since_last < min_interval:
                await asyncio.sleep(min_interval - since_last)

            try:
                frame_bgr = item.frame_bgr
                if frame_bgr is None and item.frame_bytes is not None:
                    arr = np.frombuffer(item.frame_bytes, dtype=np.uint8)
                    frame_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if frame_bgr is None:
                    continue

                result = await asyncio.to_thread(
                    self.process_frame_sync,
                    frame_bgr,
                    received_at=item.received_at,
                    frame_id=item.frame_id,
                )
                last_processed_ts = time.time()

                for cb in list(self._listeners):
                    try:
                        await cb(result)
                    except Exception:
                        logger.debug("Inference listener failed", exc_info=True)
            except Exception:
                logger.exception("Error processing frame in VisionPipeline")

    def set_state(self, state: SessionState) -> None:
        self.state = state

    def clear_history(self) -> None:
        self.tracker.reset()
        self.metrics.reset()
        self._last_result = None

    def apply_config(self, update: PipelineConfigUpdate) -> None:
        if update.detection_confidence is not None:
            self.detection_confidence = update.detection_confidence
            self.tracker.configure(track_high_thresh=update.detection_confidence)
        if update.tracking_threshold is not None:
            self.tracker.configure(
                match_iou_thresh=update.tracking_threshold,
                track_low_thresh=max(0.10, update.tracking_threshold * 0.6),
            )
        if update.max_lost_seconds is not None:
            self.tracker.configure(max_lost_seconds=update.max_lost_seconds)
        if update.min_detection_area is not None:
            self.tracker.configure(min_detection_area=update.min_detection_area)
        if update.target_inference_fps is not None:
            self.target_inference_fps = update.target_inference_fps
        if update.frame_skip is not None:
            self.frame_skip = update.frame_skip
        if (
            update.inference_backend is not None
            or update.device is not None
            or update.input_resolution is not None
        ):
            self.detector.switch_configuration(
                backend=update.inference_backend,
                device=update.device,
                input_resolution=update.input_resolution,
            )

    def get_summary_report(self) -> SessionSummaryReport:
        return SessionSummaryReport(
            session_id=self.session_id,
            exported_at=round(time.time(), 3),
            session_state=self.state,
            model_name=self.detector.model_name,
            inference_backend=self.detector.backend,
            device=self.detector.resolved_device,
            active_counts=self.tracker.get_active_counts(),
            cumulative_counts=self.tracker.get_cumulative_counts(),
            metrics=self.metrics.snapshot(
                backend=self.detector.backend,
                device=self.detector.resolved_device,
                model_name=self.detector.model_name,
            ),
            tracks=self.tracker.get_all_tracks(),
            telemetry_history=self.metrics.get_history(),
        )
