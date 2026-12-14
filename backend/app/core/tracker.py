"""ByteTrack multi-object tracker with Kalman motion prediction and two-stage IoU association.

Implements the core ByteTrack association strategy (Zhang et al., ECCV 2022):
1. Predict next state of active & lost tracks with a constant-velocity Kalman filter.
2. Stage 1: Match high-confidence detections (conf >= track_high_thresh) against active + lost tracks via IoU.
3. Stage 2: Match low-confidence detections (track_low_thresh <= conf < track_high_thresh)
   against remaining unmatched active tracks to preserve tracks during temporary occlusion or blur.
4. Initialize new tracks from unmatched high-confidence detections (conf >= new_track_thresh).
5. Expire lost tracks after configurable `max_lost_seconds`.

Note: ByteTrack provides short-term spatial/motion tracking across consecutive frames,
not long-term appearance re-identification after a track expires.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.core.categories import format_track_label
from app.models.schemas import (
    BoundingBox,
    CategoryCounts,
    DetectionItem,
    ObjectCategory,
    TrackedObject,
    TrackStatus,
)


def compute_iou_matrix(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Compute pairwise IoU between two (N, 4) and (M, 4) arrays in [x1, y1, x2, y2] format."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)), dtype=np.float32)

    x1 = np.maximum(boxes_a[:, None, 0], boxes_b[None, :, 0])
    y1 = np.maximum(boxes_a[:, None, 1], boxes_b[None, :, 1])
    x2 = np.minimum(boxes_a[:, None, 2], boxes_b[None, :, 2])
    y2 = np.minimum(boxes_a[:, None, 3], boxes_b[None, :, 3])

    inter_w = np.maximum(0.0, x2 - x1)
    inter_h = np.maximum(0.0, y2 - y1)
    inter = inter_w * inter_h

    area_a = np.maximum(0.0, boxes_a[:, 2] - boxes_a[:, 0]) * np.maximum(
        0.0, boxes_a[:, 3] - boxes_a[:, 1]
    )
    area_b = np.maximum(0.0, boxes_b[:, 2] - boxes_b[:, 0]) * np.maximum(
        0.0, boxes_b[:, 3] - boxes_b[:, 1]
    )

    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 1e-6, inter / union, 0.0).astype(np.float32)


def _xyxy_to_xyah(bbox: np.ndarray) -> np.ndarray:
    w = max(1.0, float(bbox[2] - bbox[0]))
    h = max(1.0, float(bbox[3] - bbox[1]))
    cx = float(bbox[0]) + w * 0.5
    cy = float(bbox[1]) + h * 0.5
    a = w / h
    return np.array([cx, cy, a, h], dtype=np.float64)


def _xyah_to_xyxy(state: np.ndarray) -> np.ndarray:
    cx, cy, a, h = state[:4]
    h = max(1.0, float(h))
    w = max(1.0, float(a) * h)
    return np.array([cx - w * 0.5, cy - h * 0.5, cx + w * 0.5, cy + h * 0.5], dtype=np.float32)


class KalmanBoxFilter:
    """8-state constant-velocity Kalman filter over [cx, cy, aspect_ratio, height, vx, vy, va, vh]."""

    def __init__(self, initial_bbox: np.ndarray) -> None:
        self._F = np.eye(8, dtype=np.float64)
        for i in range(4):
            self._F[i, i + 4] = 1.0
        self._H = np.eye(4, 8, dtype=np.float64)

        meas = _xyxy_to_xyah(initial_bbox)
        self.mean = np.zeros(8, dtype=np.float64)
        self.mean[:4] = meas

        std = [
            2.0 * 0.05 * meas[3],
            2.0 * 0.05 * meas[3],
            1e-2,
            2.0 * 0.05 * meas[3],
            10.0 * 0.00625 * meas[3],
            10.0 * 0.00625 * meas[3],
            1e-5,
            10.0 * 0.00625 * meas[3],
        ]
        self.cov = np.diag(np.square(std))

    def predict(self) -> np.ndarray:
        h = max(1.0, self.mean[3])
        std_q = [
            0.05 * h,
            0.05 * h,
            1e-2,
            0.05 * h,
            0.00625 * h,
            0.00625 * h,
            1e-5,
            0.00625 * h,
        ]
        Q = np.diag(np.square(std_q))
        self.mean = self._F @ self.mean
        if self.mean[3] < 1.0:
            self.mean[3] = 1.0
        if self.mean[2] < 0.05:
            self.mean[2] = 0.05
        self.cov = self._F @ self.cov @ self._F.T + Q
        return _xyah_to_xyxy(self.mean)

    def update(self, bbox: np.ndarray) -> np.ndarray:
        meas = _xyxy_to_xyah(bbox)
        h = max(1.0, self.mean[3])
        std_r = [0.05 * h, 0.05 * h, 1e-1, 0.05 * h]
        R = np.diag(np.square(std_r))

        S = self._H @ self.cov @ self._H.T + R
        K = self.cov @ self._H.T @ np.linalg.inv(S)
        innovation = meas - (self._H @ self.mean)
        self.mean = self.mean + K @ innovation
        self.cov = (np.eye(8) - K @ self._H) @ self.cov
        return _xyah_to_xyxy(self.mean)


@dataclass
class _TrackState:
    track_id: int
    category: ObjectCategory
    original_class: str
    confidence: float
    bbox: np.ndarray  # [x1, y1, x2, y2]
    kf: KalmanBoxFilter
    first_detected_at: float
    last_detected_at: float
    frames_seen: int = 1
    status: TrackStatus = TrackStatus.ACTIVE

    def to_schema(self) -> TrackedObject:
        x1, y1, x2, y2 = [float(v) for v in self.bbox]
        w = max(0.0, x2 - x1)
        h = max(0.0, y2 - y1)
        return TrackedObject(
            track_id=self.track_id,
            label=format_track_label(self.original_class, self.track_id, self.category),
            category=self.category,
            original_class=self.original_class,
            confidence=round(float(self.confidence), 4),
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
            first_detected_at=self.first_detected_at,
            last_detected_at=self.last_detected_at,
            frames_seen=self.frames_seen,
            status=self.status,
        )


class ByteTracker:
    """Persistent multi-object tracker using ByteTrack two-stage association."""

    def __init__(
        self,
        track_high_thresh: float = 0.35,
        track_low_thresh: float = 0.15,
        new_track_thresh: float = 0.40,
        match_iou_thresh: float = 0.25,
        second_match_iou_thresh: float = 0.15,
        max_lost_seconds: float = 3.0,
        min_detection_area: int = 400,
    ) -> None:
        self.track_high_thresh = track_high_thresh
        self.track_low_thresh = track_low_thresh
        self.new_track_thresh = new_track_thresh
        self.match_iou_thresh = match_iou_thresh
        self.second_match_iou_thresh = second_match_iou_thresh
        self.max_lost_seconds = max_lost_seconds
        self.min_detection_area = min_detection_area

        self._next_id: int = 1
        self._active_tracks: list[_TrackState] = []
        self._lost_tracks: list[_TrackState] = []
        self._expired_tracks: list[_TrackState] = []
        self._cumulative_by_category: dict[ObjectCategory, int] = {c: 0 for c in ObjectCategory}
        self._max_expired_history: int = 200

    def configure(
        self,
        *,
        track_high_thresh: float | None = None,
        track_low_thresh: float | None = None,
        new_track_thresh: float | None = None,
        match_iou_thresh: float | None = None,
        max_lost_seconds: float | None = None,
        min_detection_area: int | None = None,
    ) -> None:
        if track_high_thresh is not None:
            self.track_high_thresh = track_high_thresh
            self.new_track_thresh = max(track_high_thresh, 0.25)
        if track_low_thresh is not None:
            self.track_low_thresh = min(track_low_thresh, self.track_high_thresh)
        if new_track_thresh is not None:
            self.new_track_thresh = new_track_thresh
        if match_iou_thresh is not None:
            self.match_iou_thresh = match_iou_thresh
        if max_lost_seconds is not None:
            self.max_lost_seconds = max_lost_seconds
        if min_detection_area is not None:
            self.min_detection_area = min_detection_area

    def reset(self) -> None:
        self._next_id = 1
        self._active_tracks.clear()
        self._lost_tracks.clear()
        self._expired_tracks.clear()
        self._cumulative_by_category = {c: 0 for c in ObjectCategory}

    def _match(
        self,
        tracks: list[_TrackState],
        dets: list[DetectionItem],
        iou_thresh: float,
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        if not tracks or not dets:
            return [], list(range(len(tracks))), list(range(len(dets)))

        track_boxes = np.array([t.bbox for t in tracks], dtype=np.float32)
        det_boxes = np.array(
            [[d.bbox.x1, d.bbox.y1, d.bbox.x2, d.bbox.y2] for d in dets],
            dtype=np.float32,
        )
        iou = compute_iou_matrix(track_boxes, det_boxes)

        # Penalize cross-category matches strongly so a Person track doesn't jump onto a Car
        cost = 1.0 - iou
        for ti, trk in enumerate(tracks):
            for di, det in enumerate(dets):
                if trk.category != det.category:
                    cost[ti, di] += 0.5

        row_ind, col_ind = linear_sum_assignment(cost)
        matched: list[tuple[int, int]] = []
        matched_t: set[int] = set()
        matched_d: set[int] = set()

        for r, c in zip(row_ind, col_ind, strict=False):
            if iou[r, c] >= iou_thresh and tracks[r].category == dets[c].category:
                matched.append((int(r), int(c)))
                matched_t.add(int(r))
                matched_d.add(int(c))

        unmatched_t = [i for i in range(len(tracks)) if i not in matched_t]
        unmatched_d = [i for i in range(len(dets)) if i not in matched_d]
        return matched, unmatched_t, unmatched_d

    def update(
        self,
        detections: list[DetectionItem],
        timestamp: float | None = None,
    ) -> list[TrackedObject]:
        """Update tracker with detections for the current frame and return active tracks."""
        now = timestamp if timestamp is not None else time.time()

        # Filter by minimum bounding box area
        filtered: list[DetectionItem] = []
        for det in detections:
            area = det.bbox.width * det.bbox.height
            if area >= self.min_detection_area:
                filtered.append(det)

        high_dets = [d for d in filtered if d.confidence >= self.track_high_thresh]
        low_dets = [
            d
            for d in filtered
            if self.track_low_thresh <= d.confidence < self.track_high_thresh
        ]

        # Predict new locations for all existing tracks
        pool_tracks = self._active_tracks + self._lost_tracks
        for trk in pool_tracks:
            trk.bbox = trk.kf.predict()

        # Stage 1: match high-confidence detections against active + lost tracks
        matched_1, unmatched_pool_idx, unmatched_high_idx = self._match(
            pool_tracks, high_dets, self.match_iou_thresh
        )

        new_active: list[_TrackState] = []
        for ti, di in matched_1:
            trk = pool_tracks[ti]
            det = high_dets[di]
            det_box = np.array([det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2], dtype=np.float32)
            trk.bbox = trk.kf.update(det_box)
            trk.confidence = det.confidence
            trk.original_class = det.original_class
            trk.last_detected_at = now
            trk.frames_seen += 1
            trk.status = TrackStatus.ACTIVE
            new_active.append(trk)

        # Separate remaining unmatched active vs already-lost tracks
        rem_active = [
            pool_tracks[i] for i in unmatched_pool_idx if pool_tracks[i].status == TrackStatus.ACTIVE
        ]
        rem_lost = [
            pool_tracks[i] for i in unmatched_pool_idx if pool_tracks[i].status == TrackStatus.LOST
        ]

        # Stage 2: match low-confidence detections against remaining active tracks
        matched_2, unmatched_active_2_idx, _ = self._match(
            rem_active, low_dets, self.second_match_iou_thresh
        )

        for ti, di in matched_2:
            trk = rem_active[ti]
            det = low_dets[di]
            det_box = np.array([det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2], dtype=np.float32)
            trk.bbox = trk.kf.update(det_box)
            trk.confidence = det.confidence
            trk.last_detected_at = now
            trk.frames_seen += 1
            trk.status = TrackStatus.ACTIVE
            new_active.append(trk)

        # Unmatched active tracks transition to LOST
        newly_lost: list[_TrackState] = []
        for i in unmatched_active_2_idx:
            trk = rem_active[i]
            trk.status = TrackStatus.LOST
            newly_lost.append(trk)

        # Create new tracks for unmatched high-confidence detections
        for di in unmatched_high_idx:
            det = high_dets[di]
            if det.confidence < self.new_track_thresh:
                continue
            det_box = np.array([det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2], dtype=np.float32)
            trk = _TrackState(
                track_id=self._next_id,
                category=det.category,
                original_class=det.original_class,
                confidence=det.confidence,
                bbox=det_box,
                kf=KalmanBoxFilter(det_box),
                first_detected_at=now,
                last_detected_at=now,
                frames_seen=1,
                status=TrackStatus.ACTIVE,
            )
            self._next_id += 1
            self._cumulative_by_category[det.category] += 1
            new_active.append(trk)

        # Expire lost tracks that exceeded max_lost_seconds
        still_lost: list[_TrackState] = []
        for trk in rem_lost + newly_lost:
            if (now - trk.last_detected_at) > self.max_lost_seconds:
                trk.status = TrackStatus.EXPIRED
                self._expired_tracks.append(trk)
            else:
                still_lost.append(trk)

        if len(self._expired_tracks) > self._max_expired_history:
            self._expired_tracks = self._expired_tracks[-self._max_expired_history :]

        self._active_tracks = new_active
        self._lost_tracks = still_lost

        return [t.to_schema() for t in self._active_tracks]

    def get_active_counts(self) -> CategoryCounts:
        counts = {c.value: 0 for c in ObjectCategory}
        for trk in self._active_tracks:
            counts[trk.category.value] += 1
        counts["total"] = len(self._active_tracks)
        return CategoryCounts(**counts)

    def get_cumulative_counts(self) -> CategoryCounts:
        counts = {c.value: self._cumulative_by_category[c] for c in ObjectCategory}
        counts["total"] = sum(self._cumulative_by_category.values())
        return CategoryCounts(**counts)

    def get_all_tracks(self) -> list[TrackedObject]:
        """Return active, lost, and recent expired tracks for dashboard table & export."""
        all_t = self._active_tracks + self._lost_tracks + self._expired_tracks[-50:]
        all_t.sort(key=lambda t: t.last_detected_at, reverse=True)
        return [t.to_schema() for t in all_t]
