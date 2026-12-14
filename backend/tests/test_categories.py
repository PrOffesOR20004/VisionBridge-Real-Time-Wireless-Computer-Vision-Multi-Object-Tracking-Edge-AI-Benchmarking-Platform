"""Unit tests for COCO -> VisionBridge 5-category mapping."""

from __future__ import annotations

import pytest

from app.core.categories import (
    COCO_CLASSES,
    format_track_label,
    get_category_mapping_table,
    map_class_id_to_category,
    map_class_name_to_category,
)
from app.models.schemas import ObjectCategory


def test_required_five_categories_exact_mappings():
    assert map_class_name_to_category("person") == ObjectCategory.HUMAN
    for animal in ("cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe"):
        assert map_class_name_to_category(animal) == ObjectCategory.ANIMAL
    assert map_class_name_to_category("bird") == ObjectCategory.BIRD
    for vehicle in ("bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat"):
        assert map_class_name_to_category(vehicle) == ObjectCategory.VEHICLE
    for other in ("bottle", "laptop", "chair", "cell phone", "backpack", "cup"):
        assert map_class_name_to_category(other) == ObjectCategory.OTHER


def test_all_80_coco_classes_covered():
    assert len(COCO_CLASSES) == 80
    table = get_category_mapping_table()
    assert set(table.keys()) == {"HUMAN", "ANIMAL", "BIRD", "VEHICLE", "OTHER"}
    total_mapped = sum(len(v) for v in table.values())
    assert total_mapped == 80


def test_unknown_class_rejected_explicitly():
    with pytest.raises(ValueError):
        map_class_name_to_category("alien_spaceship")
    with pytest.raises(ValueError):
        map_class_id_to_category(999)
    with pytest.raises(ValueError):
        map_class_id_to_category(-1)


def test_class_id_preserves_original_name_and_formats_label():
    orig, cat = map_class_id_to_category(0)
    assert orig == "person"
    assert cat == ObjectCategory.HUMAN
    assert format_track_label(orig, 1, cat) == "Person #001 — HUMAN"

    orig2, cat2 = map_class_id_to_category(2)
    assert orig2 == "car"
    assert cat2 == ObjectCategory.VEHICLE
    assert format_track_label(orig2, 12, cat2) == "Car #012 — VEHICLE"
