export type ObjectCategory = 'HUMAN' | 'ANIMAL' | 'BIRD' | 'VEHICLE' | 'OTHER';
export type TrackStatus = 'active' | 'lost' | 'expired';
export type SessionState = 'idle' | 'running' | 'paused' | 'stopped';
export type CameraSourceMode = 'none' | 'phone' | 'webcam' | 'synthetic';

export interface BoundingBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  width: number;
  height: number;
  cx: number;
  cy: number;
}

export interface TrackedObject {
  track_id: number;
  label: string;
  category: ObjectCategory;
  original_class: string;
  confidence: number;
  bbox: BoundingBox;
  first_detected_at: number;
  last_detected_at: number;
  frames_seen: number;
  status: TrackStatus;
}

export interface CategoryCounts {
  HUMAN: number;
  ANIMAL: number;
  BIRD: number;
  VEHICLE: number;
  OTHER: number;
  total: number;
}

export interface HardwareMetrics {
  cpu_percent: number;
  ram_used_mb: number;
  ram_total_mb: number;
  ram_percent: number;
  gpu_available: boolean;
  gpu_name: string | null;
  gpu_utilization_percent: number | null;
  gpu_memory_used_mb: number | null;
  gpu_memory_total_mb: number | null;
}

export interface PerformanceMetrics {
  current_fps: number;
  average_fps: number;
  video_fps: number;
  inference_latency_ms: number;
  average_inference_latency_ms: number;
  median_inference_latency_ms: number;
  p95_inference_latency_ms: number;
  p99_inference_latency_ms: number;
  e2e_latency_ms: number;
  dropped_frames: number;
  processed_frames: number;
  received_frames: number;
  average_confidence: number;
  backend: string;
  device: string;
  model_name: string;
  hardware: HardwareMetrics;
}

export interface TelemetryPoint {
  timestamp: number;
  fps: number;
  inference_latency_ms: number;
  e2e_latency_ms: number;
  active_objects: number;
  cpu_percent: number;
  gpu_utilization_percent: number | null;
}

export interface FrameInferenceResult {
  frame_id: number;
  timestamp: number;
  frame_width: number;
  frame_height: number;
  session_state: SessionState;
  tracks: TrackedObject[];
  active_counts: CategoryCounts;
  cumulative_counts: CategoryCounts;
  metrics: PerformanceMetrics;
}

export interface SessionCreateResponse {
  session_id: string;
  pin: string;
  pairing_token: string;
  host_token: string;
  expires_at: number;
  phone_url: string;
  qr_data_url: string;
  ice_servers: RTCIceServer[];
}

export interface PairResponse {
  session_id: string;
  phone_token: string;
  ice_servers: RTCIceServer[];
  expires_at: number;
}

export interface SessionSummaryReport {
  session_id: string;
  exported_at: number;
  session_state: SessionState;
  model_name: string;
  inference_backend: string;
  device: string;
  active_counts: CategoryCounts;
  cumulative_counts: CategoryCounts;
  metrics: PerformanceMetrics;
  tracks: TrackedObject[];
  telemetry_history: TelemetryPoint[];
}

export interface PipelineConfigUpdate {
  detection_confidence?: number;
  tracking_threshold?: number;
  max_lost_seconds?: number;
  min_detection_area?: number;
  target_inference_fps?: number;
  frame_skip?: number;
  input_resolution?: number;
  inference_backend?: 'pytorch' | 'onnx';
  device?: 'auto' | 'cuda' | 'cpu';
}

export interface SystemInfo {
  os: string;
  python_version: string;
  torch_version: string;
  cuda_available: boolean;
  cuda_device_name: string | null;
  model_name: string;
  model_size_mb: number;
  inference_backend: string;
  device: string;
  input_resolution: number;
  hardware: HardwareMetrics;
}
