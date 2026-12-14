"""Multi-Object Tracking (MOT) evaluation metrics: MOTA, IDF1, ID switches, fragmentation.

Evaluates VisionBridge's ByteTracker against ground-truth object trajectories with
realistic motion, crossing paths, temporary occlusions, and detection jitter.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.core.tracker import ByteTracker, compute_iou_matrix
from app.models.schemas import BoundingBox, DetectionItem, ObjectCategory


@dataclass
class GTFrameObject:
    gt_id: int
    category: ObjectCategory
    original_class: str
    bbox: tuple[float, float, float, float]


def generate_mot_benchmark_sequence(
    num_frames: int = 120,
    seed: int = 42,
) -> tuple[list[list[GTFrameObject]], list[list[DetectionItem]]]:
    """Generate a reproducible 120-frame multi-object ground-truth sequence with:
    - 6 objects across HUMAN, VEHICLE, ANIMAL, BIRD, OTHER
    - Crossing trajectories
    - Temporary 3-frame occlusions (missed detections)
    - Low-confidence frames testing ByteTrack Stage-2 recovery
    - Realistic bounding-box jitter
    """
    rng = np.random.default_rng(seed)

    # (gt_id, class_id, original_class, category, start_x, start_y, vx, vy, w, h, start_f, end_f)
    specs = [
        (1, 0, "person", ObjectCategory.HUMAN, 40, 120, 4.2, 0.4, 56, 130, 0, 110),
        (2, 0, "person", ObjectCategory.HUMAN, 540, 130, -3.8, 0.3, 54, 126, 5, 115),
        (3, 2, "car", ObjectCategory.VEHICLE, 20, 310, 5.5, 0.0, 120, 68, 0, 95),
        (4, 16, "dog", ObjectCategory.ANIMAL, 100, 360, 2.8, -0.5, 64, 48, 15, 115),
        (5, 14, "bird", ObjectCategory.BIRD, 520, 60, -4.5, 0.6, 36, 28, 20, 100),
        (6, 39, "bottle", ObjectCategory.OTHER, 300, 240, 0.0, 0.0, 34, 62, 10, 120),
    ]

    gt_frames: list[list[GTFrameObject]] = []
    det_frames: list[list[DetectionItem]] = []

    for f in range(num_frames):
        gt_objs: list[GTFrameObject] = []
        det_objs: list[DetectionItem] = []

        for gt_id, cls_id, cls_name, cat, sx, sy, vx, vy, w, h, sf, ef in specs:
            if not (sf <= f < ef):
                continue
            dt = f - sf
            x1 = sx + vx * dt
            y1 = sy + vy * dt
            x2 = x1 + w
            y2 = y1 + h
            gt_objs.append(
                GTFrameObject(gt_id=gt_id, category=cat, original_class=cls_name, bbox=(x1, y1, x2, y2))
            )

            # Simulate 3-frame occlusion for GT #1 around frame 50 and GT #3 around frame 40
            if (gt_id == 1 and 50 <= f <= 52) or (gt_id == 3 and 40 <= f <= 41):
                continue

            # Simulate temporary low-confidence drop (tests ByteTrack Stage 2)
            if gt_id == 2 and 60 <= f <= 64:
                conf = float(rng.uniform(0.22, 0.31))
            else:
                conf = float(rng.uniform(0.65, 0.94))

            jx1 = x1 + float(rng.normal(0, 2.0))
            jy1 = y1 + float(rng.normal(0, 2.0))
            jx2 = x2 + float(rng.normal(0, 2.0))
            jy2 = y2 + float(rng.normal(0, 2.0))
            bw = max(4.0, jx2 - jx1)
            bh = max(4.0, jy2 - jy1)
            det_objs.append(
                DetectionItem(
                    class_id=cls_id,
                    original_class=cls_name,
                    category=cat,
                    confidence=round(conf, 4),
                    bbox=BoundingBox(
                        x1=jx1,
                        y1=jy1,
                        x2=jx1 + bw,
                        y2=jy1 + bh,
                        width=bw,
                        height=bh,
                        cx=jx1 + bw * 0.5,
                        cy=jy1 + bh * 0.5,
                    ),
                )
            )

        gt_frames.append(gt_objs)
        det_frames.append(det_objs)

    return gt_frames, det_frames


def evaluate_mot_metrics(
    gt_frames: list[list[GTFrameObject]],
    pred_frames: list[list[tuple[int, tuple[float, float, float, float]]]],
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    """Compute standard CLEAR MOT (MOTA, ID switches, Fragmentation) and IDF1 metrics."""
    total_gt = 0
    total_fp = 0
    total_fn = 0
    total_matches = 0
    id_switches = 0
    fragmentations = 0

    last_gt_to_pred: dict[int, int] = {}
    gt_was_tracked: dict[int, bool] = {}

    # For IDF1: count co-occurrences of (gt_id, pred_id) across frames
    id_match_counts: dict[tuple[int, int], int] = defaultdict(int)
    gt_total_counts: dict[int, int] = defaultdict(int)
    pred_total_counts: dict[int, int] = defaultdict(int)

    for gt_objs, preds in zip(gt_frames, pred_frames, strict=False):
        total_gt += len(gt_objs)
        for g in gt_objs:
            gt_total_counts[g.gt_id] += 1
        for pid, _ in preds:
            pred_total_counts[pid] += 1

        if not gt_objs:
            total_fp += len(preds)
            continue
        if not preds:
            total_fn += len(gt_objs)
            for g in gt_objs:
                gt_was_tracked[g.gt_id] = False
            continue

        gt_boxes = np.array([g.bbox for g in gt_objs], dtype=np.float32)
        pred_boxes = np.array([p[1] for p in preds], dtype=np.float32)
        iou = compute_iou_matrix(gt_boxes, pred_boxes)
        row_ind, col_ind = linear_sum_assignment(1.0 - iou)

        matched_gt: set[int] = set()
        matched_pred: set[int] = set()

        for r, c in zip(row_ind, col_ind, strict=False):
            if iou[r, c] >= iou_threshold:
                matched_gt.add(int(r))
                matched_pred.add(int(c))
                total_matches += 1
                gt_id = gt_objs[r].gt_id
                pred_id = preds[c][0]
                id_match_counts[(gt_id, pred_id)] += 1

                if gt_id in last_gt_to_pred and last_gt_to_pred[gt_id] != pred_id:
                    id_switches += 1
                if gt_id in gt_was_tracked and not gt_was_tracked[gt_id]:
                    fragmentations += 1
                last_gt_to_pred[gt_id] = pred_id
                gt_was_tracked[gt_id] = True

        for idx, g in enumerate(gt_objs):
            if idx not in matched_gt:
                total_fn += 1
                gt_was_tracked[g.gt_id] = False

        total_fp += len(preds) - len(matched_pred)

    mota = 1.0 - (total_fn + total_fp + id_switches) / max(1, total_gt)

    # Global optimal bipartite matching between GT IDs and Pred IDs for IDF1
    gt_ids = sorted(gt_total_counts.keys())
    pred_ids = sorted(pred_total_counts.keys())
    idtp = 0
    if gt_ids and pred_ids:
        mat = np.zeros((len(gt_ids), len(pred_ids)), dtype=np.int64)
        for i, gid in enumerate(gt_ids):
            for j, pid in enumerate(pred_ids):
                mat[i, j] = id_match_counts.get((gid, pid), 0)
        r_ind, c_ind = linear_sum_assignment(-mat)
        idtp = int(sum(mat[r, c] for r, c in zip(r_ind, c_ind, strict=False)))

    total_pred_frames = sum(pred_total_counts.values())
    idf1 = (2.0 * idtp) / max(1, total_gt + total_pred_frames)

    return {
        "frames": len(gt_frames),
        "total_gt_instances": total_gt,
        "matched_instances": total_matches,
        "false_positives": total_fp,
        "false_negatives": total_fn,
        "id_switches": id_switches,
        "track_fragmentations": fragmentations,
        "mota": round(float(mota), 4),
        "idf1": round(float(idf1), 4),
    }


def run_tracking_benchmark() -> dict[str, Any]:
    gt_frames, det_frames = generate_mot_benchmark_sequence(num_frames=120, seed=42)
    tracker = ByteTracker(
        track_high_thresh=0.35,
        track_low_thresh=0.15,
        new_track_thresh=0.40,
        match_iou_thresh=0.25,
        max_lost_seconds=3.0,
        min_detection_area=200,
    )

    pred_frames: list[list[tuple[int, tuple[float, float, float, float]]]] = []
    base_ts = 1_700_000_000.0
    for idx, dets in enumerate(det_frames):
        tracks = tracker.update(dets, timestamp=base_ts + idx * (1.0 / 30.0))
        pred_frames.append(
            [(t.track_id, (t.bbox.x1, t.bbox.y1, t.bbox.x2, t.bbox.y2)) for t in tracks]
        )

    metrics = evaluate_mot_metrics(gt_frames, pred_frames, iou_threshold=0.5)
    metrics["methodology"] = (
        "Controlled 120-frame multi-object sequence with 6 trajectories across all 5 categories, "
        "crossing paths, 2-3 frame occlusions, low-confidence dips (0.22-0.31), and Gaussian bbox jitter."
    )
    return metrics
