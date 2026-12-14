# VisionBridge Benchmark Results

All results below were measured directly on the development machine via:
```bash
backend/.venv/bin/python backend/benchmarks/run_benchmark.py --frames 60
```
Raw JSON output is persisted at `backend/benchmarks/results/latest_benchmark.json` and rendered inside the live dashboard's **Edge AI Benchmark Suite** panel.

---

## 1. Hardware & Software Environment

| Component | Version / Specification |
|---|---|
| OS | Ubuntu 24.04 LTS (`Linux-6.8.0-155-generic-x86_64`) |
| CPU | 12th Gen Intel Core i7-12650H |
| GPU | NVIDIA GeForce RTX 3050 Laptop GPU (4096 MiB VRAM, Driver `595.112.07`) |
| System RAM | 15 GiB |
| Python | 3.12.3 (isolated venv `backend/.venv`) |
| PyTorch | `2.15.0+cu132` (CUDA available: `True`) |
| Ultralytics | `8.4.237` |
| ONNX / ONNX Runtime | `onnx 1.23.2` / `onnxruntime 1.32.0` |
| Input Resolution | `640 × 640` (10 warmup runs, 60 timed frames per backend) |

---

## 2. PyTorch vs. ONNX Runtime Performance Comparison

| Backend | Device | Avg FPS | Mean Latency (ms) | Median Latency (ms) | P95 Latency (ms) | P99 Latency (ms) | Model Size (MB) | CPU % | GPU Util % | VRAM Used (MB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **PyTorch (YOLO11n)** | **CUDA (RTX 3050)** | **100.22** | **9.93** | **9.73** | **11.85** | **12.35** | **5.35** | 19.8% | 37.0% | 1344.0 |
| **ONNX Runtime** | **CPU (i7-12650H)** | **14.19** | **70.48** | **70.26** | **73.28** | **74.25** | 10.21 | 55.0% | 0.0% | — |
| **PyTorch (YOLO11n)** | **CPU (i7-12650H)** | 5.17 | 193.36 | 201.40 | 225.53 | 239.32 | 5.35 | 59.9% | 0.0% | — |

### Key Takeaways
1. **GPU Acceleration**: PyTorch on the RTX 3050 Laptop GPU delivers **100.22 FPS** (9.73 ms median latency), providing >19× speedup over PyTorch CPU and leaving ample headroom for concurrent WebRTC video decoding and live dashboard rendering.
2. **CPU Optimisation with ONNX Runtime**: On CPU-only deployments (no NVIDIA GPU), ONNX Runtime achieves **14.19 FPS** (70.26 ms median latency) — a **2.74× speedup** over PyTorch CPU (5.17 FPS) with tighter P95/P99 latency variance.
3. **TensorRT Status**: **Not enabled in this environment.** Neither the `tensorrt` Python SDK nor system `nvcc` CUDA toolkit is installed on the host. Rather than fabricating numbers or modifying system CUDA installations, VisionBridge documents this explicitly and ships verified PyTorch CUDA and ONNX Runtime backends.

---

## 3. Detection & Tracking Summary

- **COCO128 Detection Accuracy**: Precision `0.6637`, Recall `0.5887`, F1 `0.6240`, mAP@50 `0.6738`, mAP@50-95 `0.5057`.
- **ByteTrack MOT Accuracy**: MOTA `0.9851`, IDF1 `0.9925`, ID Switches `4`, Fragmentations `2` across 120 frames (605 GT instances).
