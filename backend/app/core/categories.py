"""COCO 80-class to VisionBridge 5-category mapping.

Preserves original model class names internally while grouping detections into:
1. HUMAN
2. ANIMAL
3. BIRD
4. VEHICLE
5. OTHER

Unknown or unsupported classes are rejected explicitly rather than silently
assigned a fabricated semantic identity.
"""

from __future__ import annotations

from app.models.schemas import ObjectCategory

# Standard MS COCO 80-class vocabulary (index 0..79) used by Ultralytics YOLO models.
COCO_CLASSES: dict[int, str] = {
    0: "person",
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    4: "airplane",
    5: "bus",
    6: "train",
    7: "truck",
    8: "boat",
    9: "traffic light",
    10: "fire hydrant",
    11: "stop sign",
    12: "parking meter",
    13: "bench",
    14: "bird",
    15: "cat",
    16: "dog",
    17: "horse",
    18: "sheep",
    19: "cow",
    20: "elephant",
    21: "bear",
    22: "zebra",
    23: "giraffe",
    24: "backpack",
    25: "umbrella",
    26: "handbag",
    27: "tie",
    28: "suitcase",
    29: "frisbee",
    30: "skis",
    31: "snowboard",
    32: "sports ball",
    33: "kite",
    34: "baseball bat",
    35: "baseball glove",
    36: "skateboard",
    37: "surfboard",
    38: "tennis racket",
    39: "bottle",
    40: "wine glass",
    41: "cup",
    42: "fork",
    43: "knife",
    44: "spoon",
    45: "bowl",
    46: "banana",
    47: "apple",
    48: "sandwich",
    49: "orange",
    50: "broccoli",
    51: "carrot",
    52: "hot dog",
    53: "pizza",
    54: "donut",
    55: "cake",
    56: "chair",
    57: "couch",
    58: "potted plant",
    59: "bed",
    60: "dining table",
    61: "toilet",
    62: "tv",
    63: "laptop",
    64: "mouse",
    65: "remote",
    66: "keyboard",
    67: "cell phone",
    68: "microwave",
    69: "oven",
    70: "toaster",
    71: "sink",
    72: "refrigerator",
    73: "book",
    74: "clock",
    75: "vase",
    76: "scissors",
    77: "teddy bear",
    78: "hair drier",
    79: "toothbrush",
}

HUMAN_CLASSES: frozenset[str] = frozenset({"person"})

ANIMAL_CLASSES: frozenset[str] = frozenset(
    {
        "cat",
        "dog",
        "horse",
        "sheep",
        "cow",
        "elephant",
        "bear",
        "zebra",
        "giraffe",
    }
)

BIRD_CLASSES: frozenset[str] = frozenset({"bird"})

VEHICLE_CLASSES: frozenset[str] = frozenset(
    {
        "bicycle",
        "car",
        "motorcycle",
        "airplane",
        "bus",
        "train",
        "truck",
        "boat",
    }
)

SUPPORTED_CLASS_NAMES: frozenset[str] = frozenset(COCO_CLASSES.values())


def map_class_name_to_category(class_name: str) -> ObjectCategory:
    """Map a supported COCO class name to one of the five VisionBridge categories.

    Raises ValueError if the class name is unknown/unsupported so callers never
    silently misclassify unsupported labels.
    """
    normalized = class_name.strip().lower()
    if normalized not in SUPPORTED_CLASS_NAMES:
        raise ValueError(f"Unsupported model class name: {class_name!r}")

    if normalized in HUMAN_CLASSES:
        return ObjectCategory.HUMAN
    if normalized in ANIMAL_CLASSES:
        return ObjectCategory.ANIMAL
    if normalized in BIRD_CLASSES:
        return ObjectCategory.BIRD
    if normalized in VEHICLE_CLASSES:
        return ObjectCategory.VEHICLE
    return ObjectCategory.OTHER


def map_class_id_to_category(class_id: int) -> tuple[str, ObjectCategory]:
    """Return (original_class_name, ObjectCategory) for a COCO class ID."""
    if class_id not in COCO_CLASSES:
        raise ValueError(f"Unsupported COCO class_id: {class_id}")
    name = COCO_CLASSES[class_id]
    return name, map_class_name_to_category(name)


def format_track_label(original_class: str, track_id: int, category: ObjectCategory) -> str:
    """Format human-readable display label, e.g. 'Person #001 — HUMAN'."""
    pretty_class = original_class.strip().title()
    return f"{pretty_class} #{track_id:03d} — {category.value}"


def get_category_mapping_table() -> dict[str, list[str]]:
    """Return the exact documented mapping from broad category to COCO classes."""
    other_classes = sorted(
        SUPPORTED_CLASS_NAMES
        - HUMAN_CLASSES
        - ANIMAL_CLASSES
        - BIRD_CLASSES
        - VEHICLE_CLASSES
    )
    return {
        ObjectCategory.HUMAN.value: sorted(HUMAN_CLASSES),
        ObjectCategory.ANIMAL.value: sorted(ANIMAL_CLASSES),
        ObjectCategory.BIRD.value: sorted(BIRD_CLASSES),
        ObjectCategory.VEHICLE.value: sorted(VEHICLE_CLASSES),
        ObjectCategory.OTHER.value: other_classes,
    }
