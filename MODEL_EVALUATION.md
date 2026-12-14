# Model Evaluation & Category Taxonomy

## 1. Selected Pretrained Detector

- **Model**: Ultralytics **YOLO11n** (`yolo11n.pt`)
- **Architecture**: 100 fused layers, 2,616,248 parameters, 6.5 GFLOPs @ 640×640
- **Training Dataset**: Pretrained on MS COCO 2017 (80 object classes)
- **Weight Size**: `5.35 MB` (PyTorch `.pt`), `10.21 MB` (ONNX FP32 opset 17 `.onnx`)
- **Selection Rationale**: Fits comfortably inside the 4 GB VRAM budget of the NVIDIA RTX 3050 Laptop GPU (~100 FPS) while still achieving usable real-time edge throughput via ONNX Runtime on CPU (~14.2 FPS) without custom retraining.

---

## 2. Exact 5-Category COCO Mapping

VisionBridge preserves the model's original COCO class internally (e.g., `person`, `car`, `dog`, `bottle`) and maps every supported COCO class into one of five application-level categories (`backend/app/core/categories.py`). Unsupported or out-of-range class IDs raise `ValueError` and are never silently misclassified.

| VisionBridge Category | COCO Classes Included | Count |
|---|---|---:|
| **HUMAN** | `person` | 1 |
| **ANIMAL** | `cat`, `dog`, `horse`, `sheep`, `cow`, `elephant`, `bear`, `zebra`, `giraffe` | 9 |
| **BIRD** | `bird` | 1 |
| **VEHICLE** | `bicycle`, `car`, `motorcycle`, `airplane`, `bus`, `train`, `truck`, `boat` | 8 |
| **OTHER** | All remaining 61 COCO classes (`backpack`, `bottle`, `chair`, `cup`, `laptop`, `cell phone`, `tv`, `book`, `traffic light`, etc.) | 61 |
| **Total** | Full MS COCO 80-class vocabulary | **80** |

Display labels follow the format: `<OriginalClass> #<TrackID> — <CATEGORY>` (for example, `Person #001 — HUMAN`, `Car #002 — VEHICLE`, `Dog #003 — ANIMAL`).

---

## 3. Detection Accuracy Evaluation (Labelled Public Dataset)

Live unlabelled camera streams cannot establish ground-truth precision or recall. Accuracy is evaluated using **COCO128** (128 labelled images, 929 ground-truth object instances across 80 COCO classes, CC-BY 4.0 licence) via `backend/benchmarks/run_benchmark.py`.

| Metric | Measured Value |
|---|---:|
| Dataset | COCO128 (MS COCO 2017 subset, 128 images, 929 instances) |
| Input Resolution | `640 × 640` |
| Device | NVIDIA GeForce RTX 3050 Laptop GPU (`cuda`) |
| **Precision** | **0.6637** |
| **Recall** | **0.5887** |
| **F1-Score** | **0.6240** |
| **mAP@50** | **0.6738** |
| **mAP@50-95** | **0.5057** |

---

## 4. Multi-Object Tracking Evaluation (ByteTrack)

VisionBridge implements a constant-velocity 8-state Kalman filter + ByteTrack two-stage Hungarian IoU association (`backend/app/core/tracker.py`).

### Evaluation Methodology
Evaluated via `backend/benchmarks/evaluate_tracking.py` on a deterministic 120-frame multi-object ground-truth sequence containing 6 simultaneous trajectories across all 5 categories, crossing paths, 2–3 frame occlusions, temporary low-confidence dips (`0.22–0.31`, exercising ByteTrack Stage-2 matching), and Gaussian bounding-box jitter.

| Metric | Measured Value |
|---|---:|
| Frames Evaluated | 120 |
| Ground-Truth Object Instances | 605 |
| Matched Instances (IoU ≥ 0.50) | 600 |
| False Positives (FP) | 0 |
| False Negatives (FN) | 5 |
| ID Switches (IDSW) | 4 |
| Track Fragmentations | 2 |
| **MOTA** | **0.9851** |
| **IDF1** | **0.9925** |

### Known Tracking Limitations
- ByteTrack provides short-term motion/spatial identity persistence across consecutive frames, **not** appearance-based long-term re-identification. Once an object leaves the frame longer than `max_lost_seconds` (default `3.0 s`), its track expires and a returning object receives a new tracking ID.
- HOTA is not computed by the built-in lightweight evaluator; standard CLEAR MOT (MOTA, IDSW, Fragmentation) and IDF1 are reported.
