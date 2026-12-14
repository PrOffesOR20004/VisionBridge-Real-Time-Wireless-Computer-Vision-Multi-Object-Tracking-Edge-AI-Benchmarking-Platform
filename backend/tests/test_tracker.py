"""Unit tests for ByteTrack multi-object tracking stability, occlusion recovery, and expiration."""

from __future__ import annotations

from app.core.tracker import ByteTracker
from app.models.schemas import BoundingBox, DetectionItem, ObjectCategory, TrackStatus


def _det(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    conf: float = 0.85,
    cls_id: int = 0,
    cls_name: str = "person",
    cat: ObjectCategory = ObjectCategory.HUMAN,
) -> DetectionItem:
    w = x2 - x1
    h = y2 - y1
    return DetectionItem(
        class_id=cls_id,
        original_class=cls_name,
        category=cat,
        confidence=conf,
        bbox=BoundingBox(
            x1=x1, y1=y1, x2=x2, y2=y2, width=w, height=h, cx=x1 + w / 2, cy=y1 + h / 2
        ),
    )


def test_persistent_id_across_movement_and_separate_objects():
    tracker = ByteTracker(max_lost_seconds=2.0, min_detection_area=100)

    t0 = 1000.0
    tracks_1 = tracker.update(
        [
            _det(50, 50, 110, 180, cls_name="person", cat=ObjectCategory.HUMAN),
            _det(300, 200, 420, 280, cls_id=2, cls_name="car", cat=ObjectCategory.VEHICLE),
        ],
        timestamp=t0,
    )
    assert len(tracks_1) == 2
    id_by_cat = {t.category: t.track_id for t in tracks_1}
    assert id_by_cat[ObjectCategory.HUMAN] != id_by_cat[ObjectCategory.VEHICLE]

    # Move both objects across 5 consecutive frames
    for step in range(1, 6):
        dx = step * 8
        tracks = tracker.update(
            [
                _det(50 + dx, 50, 110 + dx, 180, cls_name="person", cat=ObjectCategory.HUMAN),
                _det(300 + dx, 200, 420 + dx, 280, cls_id=2, cls_name="car", cat=ObjectCategory.VEHICLE),
            ],
            timestamp=t0 + step * 0.05,
        )
        assert len(tracks) == 2
        for trk in tracks:
            assert trk.track_id == id_by_cat[trk.category]

    active = tracker.get_active_counts()
    cum = tracker.get_cumulative_counts()
    assert active.HUMAN == 1 and active.VEHICLE == 1 and active.total == 2
    assert cum.HUMAN == 1 and cum.VEHICLE == 1 and cum.total == 2


def test_low_confidence_stage2_recovery_and_track_expiration():
    tracker = ByteTracker(
        track_high_thresh=0.40,
        track_low_thresh=0.15,
        new_track_thresh=0.40,
        max_lost_seconds=1.5,
        min_detection_area=100,
    )

    t0 = 2000.0
    first = tracker.update([_det(100, 100, 180, 240, conf=0.85)], timestamp=t0)
    orig_id = first[0].track_id

    # Low-confidence frame (0.25 < 0.40) should still keep the same ID via Stage-2 ByteTrack
    second = tracker.update([_det(104, 100, 184, 240, conf=0.25)], timestamp=t0 + 0.1)
    assert len(second) == 1
    assert second[0].track_id == orig_id

    # Object disappears for > max_lost_seconds -> track expires
    tracker.update([], timestamp=t0 + 0.5)
    assert tracker.get_active_counts().total == 0
    tracker.update([], timestamp=t0 + 2.5)

    all_tracks = tracker.get_all_tracks()
    expired = [t for t in all_tracks if t.track_id == orig_id]
    assert len(expired) == 1
    assert expired[0].status == TrackStatus.EXPIRED

    # Returning after expiration creates a new track ID
    reappeared = tracker.update([_det(104, 100, 184, 240, conf=0.85)], timestamp=t0 + 3.0)
    assert len(reappeared) == 1
    assert reappeared[0].track_id != orig_id
    assert tracker.get_cumulative_counts().HUMAN == 2
