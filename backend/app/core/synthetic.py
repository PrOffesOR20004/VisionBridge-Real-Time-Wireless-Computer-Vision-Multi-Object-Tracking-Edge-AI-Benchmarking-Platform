"""Synthetic and recorded test-video frame source for reproducible inference testing."""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np


def generate_synthetic_moving_frame(
    frame_index: int,
    width: int = 640,
    height: int = 480,
) -> np.ndarray:
    """Generate a deterministic test frame with smoothly moving objects and timestamp."""
    frame = np.full((height, width, 3), (24, 28, 36), dtype=np.uint8)

    # Subtle grid
    for x in range(0, width, 64):
        cv2.line(frame, (x, 0), (x, height), (36, 42, 54), 1)
    for y in range(0, height, 64):
        cv2.line(frame, (0, y), (width, y), (36, 42, 54), 1)

    # Moving synthetic shapes for pipeline latency / throughput testing
    cx1 = int(120 + (frame_index * 6) % (width - 240))
    cy1 = int(height * 0.45 + 40 * math.sin(frame_index * 0.1))
    cv2.rectangle(frame, (cx1 - 35, cy1 - 70), (cx1 + 35, cy1 + 70), (70, 180, 240), -1)

    cx2 = int(width - 120 - (frame_index * 5) % (width - 240))
    cy2 = int(height * 0.65)
    cv2.rectangle(frame, (cx2 - 60, cy2 - 35), (cx2 + 60, cy2 + 35), (100, 220, 140), -1)

    cv2.putText(
        frame,
        f"VisionBridge Test Frame #{frame_index:04d}",
        (16, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (220, 230, 245),
        2,
        cv2.LINE_AA,
    )
    return frame


def load_sample_images_from_dir(directory: Path, limit: int = 16) -> list[np.ndarray]:
    """Load real images from a directory (e.g., COCO validation subset) for video playback."""
    if not directory.exists():
        return []
    images: list[np.ndarray] = []
    for ext in ("*.jpg", "*.jpeg", "*.png"):
        for path in sorted(directory.glob(ext)):
            img = cv2.imread(str(path))
            if img is not None:
                images.append(img)
                if len(images) >= limit:
                    return images
    return images
