import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Camera,
  Eye,
  Film,
  Maximize2,
  QrCode,
  RefreshCw,
  Smartphone,
  VideoOff,
} from 'lucide-react';
import { api, getWebSocketBase } from './lib/api';
import { drawDetectionsOverlay } from './lib/canvasOverlay';
import { HostWebRTCReceiver, type ConnectionStatus } from './lib/webrtc';
import type {
  CameraSourceMode,
  CategoryCounts,
  FrameInferenceResult,
  PerformanceMetrics,
  PipelineConfigUpdate,
  SessionCreateResponse,
  SessionState,
  SystemInfo,
  TelemetryPoint,
  TrackedObject,
} from './types/vision';
import { LiveStatsCards } from './components/LiveStatsCards';
import { PerformanceMonitor } from './components/PerformanceMonitor';
import { TrackingTable } from './components/TrackingTable';
import { PerformanceCharts } from './components/PerformanceCharts';
import { SessionControls } from './components/SessionControls';
import { PairingModal } from './components/PairingModal';
import { BenchmarkPanel } from './components/BenchmarkPanel';
import { PhoneCameraPage } from './components/PhoneCameraPage';

const EMPTY_COUNTS: CategoryCounts = {
  HUMAN: 0,
  ANIMAL: 0,
  BIRD: 0,
  VEHICLE: 0,
  OTHER: 0,
  total: 0,
};

const EMPTY_METRICS: PerformanceMetrics = {
  current_fps: 0,
  average_fps: 0,
  video_fps: 0,
  inference_latency_ms: 0,
  average_inference_latency_ms: 0,
  median_inference_latency_ms: 0,
  p95_inference_latency_ms: 0,
  p99_inference_latency_ms: 0,
  e2e_latency_ms: 0,
  dropped_frames: 0,
  processed_frames: 0,
  received_frames: 0,
  average_confidence: 0,
  backend: 'pytorch',
  device: 'cpu',
  model_name: 'yolo11n.pt',
  hardware: {
    cpu_percent: 0,
    ram_used_mb: 0,
    ram_total_mb: 0,
    ram_percent: 0,
    gpu_available: false,
    gpu_name: null,
    gpu_utilization_percent: null,
    gpu_memory_used_mb: null,
    gpu_memory_total_mb: null,
  },
};

const Dashboard: React.FC = () => {
  const [sysInfo, setSysInfo] = useState<SystemInfo | null>(null);
  const [session, setSession] = useState<SessionCreateResponse | null>(null);
  const [sourceMode, setSourceMode] = useState<CameraSourceMode>('none');
  const [sessionState, setSessionState] = useState<SessionState>('idle');
  const [pairingOpen, setPairingOpen] = useState(false);
  const [connStatus, setConnStatus] = useState<ConnectionStatus>('disconnected');
  const [statusDetail, setStatusDetail] = useState('Select a camera source to begin');
  const [error, setError] = useState<string | null>(null);

  const [activeCounts, setActiveCounts] = useState<CategoryCounts>(EMPTY_COUNTS);
  const [cumulativeCounts, setCumulativeCounts] = useState<CategoryCounts>(EMPTY_COUNTS);
  const [metrics, setMetrics] = useState<PerformanceMetrics>(EMPTY_METRICS);
  const [allTracks, setAllTracks] = useState<TrackedObject[]>([]);
  const [history, setHistory] = useState<TelemetryPoint[]>([]);

  const videoContainerRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null);

  const receiverRef = useRef<HostWebRTCReceiver | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);
  const inferenceWsRef = useRef<WebSocket | null>(null);
  const captureTimerRef = useRef<number | null>(null);
  const synthFrameRef = useRef<number>(0);

  useEffect(() => {
    api
      .getSystemInfo()
      .then((info) => {
        setSysInfo(info);
        setMetrics((prev) => ({
          ...prev,
          backend: info.inference_backend,
          device: info.device,
          model_name: info.model_name,
          hardware: info.hardware,
        }));
      })
      .catch(() => {
        setError('Unable to reach VisionBridge backend API.');
      });
  }, []);

  const stopAllMedia = useCallback(() => {
    if (captureTimerRef.current !== null) {
      window.clearInterval(captureTimerRef.current);
      captureTimerRef.current = null;
    }
    if (inferenceWsRef.current) {
      inferenceWsRef.current.close();
      inferenceWsRef.current = null;
    }
    if (receiverRef.current) {
      receiverRef.current.disconnect();
      receiverRef.current = null;
    }
    if (localStreamRef.current) {
      localStreamRef.current.getTracks().forEach((t) => t.stop());
      localStreamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    if (overlayCanvasRef.current) {
      const ctx = overlayCanvasRef.current.getContext('2d');
      ctx?.clearRect(0, 0, overlayCanvasRef.current.width, overlayCanvasRef.current.height);
    }
    setSourceMode('none');
    setConnStatus('disconnected');
  }, []);

  useEffect(() => {
    return () => stopAllMedia();
  }, [stopAllMedia]);

  const ensureSession = useCallback(async (): Promise<SessionCreateResponse> => {
    if (session) return session;
    const created = await api.createSession();
    setSession(created);
    setSessionState('running');
    return created;
  }, [session]);

  const connectInferenceSocket = useCallback((sess: SessionCreateResponse) => {
    if (inferenceWsRef.current) {
      inferenceWsRef.current.close();
    }
    const wsUrl = `${getWebSocketBase()}/ws/inference/${encodeURIComponent(
      sess.session_id,
    )}?token=${encodeURIComponent(sess.host_token)}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = 'arraybuffer';
    inferenceWsRef.current = ws;

    ws.onmessage = (event) => {
      try {
        const res = JSON.parse(event.data) as FrameInferenceResult;
        if (!res || !res.metrics) return;
        setSessionState(res.session_state);
        setActiveCounts(res.active_counts);
        setCumulativeCounts(res.cumulative_counts);
        setMetrics(res.metrics);
        if (overlayCanvasRef.current) {
          drawDetectionsOverlay(
            overlayCanvasRef.current,
            res.tracks,
            res.frame_width,
            res.frame_height,
          );
        }
      } catch {
        // ignore non-inference messages (pong)
      }
    };
  }, []);

  const startVideoFrameSender = useCallback((mode: CameraSourceMode) => {
    if (captureTimerRef.current !== null) {
      window.clearInterval(captureTimerRef.current);
    }
    if (!captureCanvasRef.current) {
      captureCanvasRef.current = document.createElement('canvas');
    }
    const canvas = captureCanvasRef.current;

    captureTimerRef.current = window.setInterval(() => {
      const ws = inferenceWsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      // Backpressure guard: never pile up buffered frames
      if (ws.bufferedAmount > 256_000) return;

      if (mode === 'synthetic') {
        const w = 640;
        const h = 480;
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        const f = ++synthFrameRef.current;
        ctx.fillStyle = '#0f172a';
        ctx.fillRect(0, 0, w, h);
        ctx.strokeStyle = '#1e293b';
        for (let x = 0; x < w; x += 64) {
          ctx.beginPath();
          ctx.moveTo(x, 0);
          ctx.lineTo(x, h);
          ctx.stroke();
        }
        ctx.fillStyle = '#38bdf8';
        const cx = 80 + ((f * 5) % (w - 160));
        ctx.fillRect(cx - 30, 180, 60, 120);
        ctx.fillStyle = '#e2e8f0';
        ctx.font = '16px monospace';
        ctx.fillText(`VisionBridge Synthetic Test Stream #${f}`, 16, 32);

        canvas.toBlob(
          (blob) => {
            if (blob && ws.readyState === WebSocket.OPEN) {
              blob.arrayBuffer().then((buf) => ws.send(buf));
            }
          },
          'image/jpeg',
          0.75,
        );
        return;
      }

      const video = videoRef.current;
      if (!video || video.readyState < 2 || video.videoWidth === 0) return;

      const scale = Math.min(1, 640 / video.videoWidth);
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

      canvas.toBlob(
        (blob) => {
          if (blob && ws.readyState === WebSocket.OPEN) {
            blob.arrayBuffer().then((buf) => ws.send(buf));
          }
        },
        'image/jpeg',
        0.75,
      );
    }, 66); // ~15 fps capture cadence; backend latest-frame-wins handles pacing
  }, []);

  // Poll full track history & telemetry points for charts/table
  useEffect(() => {
    if (!session) return;
    const id = window.setInterval(async () => {
      try {
        const stats = await api.getSessionStats(session.session_id, session.host_token);
        setAllTracks(stats.tracks);
        setHistory(stats.telemetry_history);
        setMetrics(stats.metrics);
        setActiveCounts(stats.active_counts);
        setCumulativeCounts(stats.cumulative_counts);
      } catch {
        // ignore transient errors
      }
    }, 1500);
    return () => window.clearInterval(id);
  }, [session]);

  const startPhonePairing = async (forceNew = false) => {
    setError(null);
    stopAllMedia();
    try {
      const sess = forceNew ? await api.createSession() : await ensureSession();
      if (forceNew) setSession(sess);

      setSourceMode('phone');
      setPairingOpen(true);
      connectInferenceSocket(sess);

      const receiver = new HostWebRTCReceiver(
        sess.session_id,
        sess.host_token,
        sess.ice_servers,
        {
          onStatusChange: (st, detail) => {
            setConnStatus(st);
            if (detail) setStatusDetail(detail);
            if (st === 'connected') {
              setPairingOpen(false);
            }
          },
          onRemoteStream: (stream) => {
            if (videoRef.current) {
              videoRef.current.srcObject = stream;
              videoRef.current.play().catch(() => {});
            }
            startVideoFrameSender('phone');
          },
        },
      );
      receiverRef.current = receiver;
      receiver.connect();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to initialize QR pairing');
    }
  };

  const startLocalWebcam = async () => {
    setError(null);
    stopAllMedia();
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error('Webcam API unavailable in this browser context.');
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 24 } },
      });
      localStreamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      const sess = await ensureSession();
      connectInferenceSocket(sess);
      setSourceMode('webcam');
      setConnStatus('connected');
      setStatusDetail('Local laptop webcam active');
      startVideoFrameSender('webcam');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to open webcam');
    }
  };

  const startSyntheticMode = async () => {
    setError(null);
    stopAllMedia();
    try {
      const sess = await ensureSession();
      connectInferenceSocket(sess);
      setSourceMode('synthetic');
      setConnStatus('connected');
      setStatusDetail('Synthetic test stream active (real YOLO + ByteTrack inference)');
      startVideoFrameSender('synthetic');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start test stream');
    }
  };

  const handleControl = async (action: 'start' | 'pause' | 'resume' | 'stop' | 'clear') => {
    if (!session) return;
    try {
      const res = await api.controlSession(session.session_id, session.host_token, action);
      setSessionState(res.state as SessionState);
      if (action === 'clear') {
        setAllTracks([]);
        setHistory([]);
        setActiveCounts(EMPTY_COUNTS);
        setCumulativeCounts(EMPTY_COUNTS);
      }
      if (action === 'stop') {
        stopAllMedia();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Control action failed');
    }
  };

  const handleUpdateConfig = async (cfg: PipelineConfigUpdate) => {
    if (!session) return;
    try {
      await api.updateConfig(session.session_id, session.host_token, cfg);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Config update failed');
    }
  };

  const handleExport = async (fmt: 'json' | 'csv') => {
    if (!session) return;
    try {
      await api.exportReport(session.session_id, session.host_token, fmt);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed');
    }
  };

  const toggleFullscreen = () => {
    if (!videoContainerRef.current) return;
    if (!document.fullscreenElement) {
      videoContainerRef.current.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  };

  return (
    <div className="min-h-screen bg-surface-950 text-slate-100">
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-surface-950/90 backdrop-blur-md">
        <div className="max-w-[1600px] mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">
              <Eye className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white">VisionBridge</h1>
              <p className="text-[11px] text-slate-400">
                Real-Time Wireless Computer Vision · YOLO + ByteTrack · Edge AI
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {sysInfo && (
              <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-900 border border-slate-800 text-[11px] font-mono text-slate-300">
                {sysInfo.cuda_available ? sysInfo.cuda_device_name : 'CPU Mode'} · {sysInfo.model_name}
              </span>
            )}

            <button
              onClick={() => startPhonePairing(false)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-xs font-semibold text-white transition-colors"
            >
              <QrCode className="w-4 h-4" /> Pair iPhone (QR)
            </button>

            <button
              onClick={startLocalWebcam}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200"
            >
              <Camera className="w-4 h-4 text-emerald-400" /> Laptop Webcam
            </button>

            <button
              onClick={startSyntheticMode}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200"
            >
              <Film className="w-4 h-4 text-indigo-400" /> Test Stream
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-[1600px] mx-auto px-4 py-5 space-y-5">
        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200 flex items-center justify-between">
            <span>{error}</span>
            <button onClick={() => setError(null)} className="text-rose-300 hover:text-white">
              Dismiss
            </button>
          </div>
        )}

        <LiveStatsCards active={activeCounts} cumulative={cumulativeCounts} />

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
          <div className="xl:col-span-7 space-y-4">
            <div
              ref={videoContainerRef}
              className="rounded-xl border border-slate-800 bg-black overflow-hidden relative aspect-video shadow-xl"
            >
              <video
                ref={videoRef}
                playsInline
                muted
                autoPlay
                className={`w-full h-full object-contain ${
                  sourceMode === 'phone' || sourceMode === 'webcam' ? 'block' : 'hidden'
                }`}
              />
              <canvas
                ref={overlayCanvasRef}
                className="absolute inset-0 w-full h-full pointer-events-none"
              />

              {sourceMode === 'none' && (
                <div className="absolute inset-0 flex flex-col items-center justify-center text-center p-6 bg-surface-900/70">
                  <Smartphone className="w-12 h-12 text-cyan-400/80 mb-3" />
                  <h2 className="text-base font-semibold text-white">No Video Source Connected</h2>
                  <p className="text-xs text-slate-400 max-w-md mt-1">
                    Scan the QR code with your iPhone to stream live WebRTC video, use your laptop
                    webcam, or launch the synthetic test stream.
                  </p>
                  <div className="flex flex-wrap gap-2 mt-4">
                    <button
                      onClick={() => startPhonePairing(false)}
                      className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-xs font-semibold text-white"
                    >
                      Generate Pairing QR
                    </button>
                    <button
                      onClick={startLocalWebcam}
                      className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 border border-slate-700"
                    >
                      Use Laptop Webcam
                    </button>
                  </div>
                </div>
              )}

              {/* Top-left live status badge */}
              <div className="absolute top-3 left-3 flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-black/75 border border-slate-700 text-[11px] font-medium text-slate-200">
                  <span
                    className={`w-2 h-2 rounded-full ${
                      connStatus === 'connected'
                        ? 'bg-emerald-400 animate-pulse'
                        : connStatus === 'connecting' || connStatus === 'waiting'
                          ? 'bg-amber-400 animate-pulse'
                          : 'bg-slate-500'
                    }`}
                  />
                  {statusDetail}
                </span>
              </div>

              {/* Top-right video toolbar */}
              <div className="absolute top-3 right-3 flex items-center gap-1.5">
                {sourceMode === 'phone' && (
                  <>
                    <button
                      onClick={() => receiverRef.current?.sendCommand('flip')}
                      className="p-2 rounded-lg bg-black/75 hover:bg-slate-800 border border-slate-700 text-slate-200"
                      title="Flip iPhone Camera"
                    >
                      <RefreshCw className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => setPairingOpen(true)}
                      className="p-2 rounded-lg bg-black/75 hover:bg-slate-800 border border-slate-700 text-cyan-300"
                      title="Show QR Code"
                    >
                      <QrCode className="w-4 h-4" />
                    </button>
                  </>
                )}
                {sourceMode !== 'none' && (
                  <button
                    onClick={stopAllMedia}
                    className="p-2 rounded-lg bg-black/75 hover:bg-rose-900/70 border border-slate-700 text-rose-300"
                    title="Disconnect Camera"
                  >
                    <VideoOff className="w-4 h-4" />
                  </button>
                )}
                <button
                  onClick={toggleFullscreen}
                  className="p-2 rounded-lg bg-black/75 hover:bg-slate-800 border border-slate-700 text-slate-200"
                  title="Fullscreen"
                >
                  <Maximize2 className="w-4 h-4" />
                </button>
              </div>
            </div>

            <SessionControls
              sessionState={sessionState}
              backend={metrics.backend}
              device={metrics.device}
              onControl={handleControl}
              onExport={handleExport}
              onUpdateConfig={handleUpdateConfig}
            />
          </div>

          <div className="xl:col-span-5 space-y-4">
            <PerformanceMonitor metrics={metrics} />
            <TrackingTable tracks={allTracks} />
          </div>
        </div>

        <PerformanceCharts history={history} cumulativeCounts={cumulativeCounts} />
        <BenchmarkPanel />
      </main>

      <PairingModal
        open={pairingOpen}
        session={session}
        connectionStatus={connStatus}
        statusDetail={statusDetail}
        onClose={() => setPairingOpen(false)}
        onRegenerate={() => startPhonePairing(true)}
      />
    </div>
  );
};

export function App() {
  const isPhoneRoute = window.location.pathname.startsWith('/phone');
  return isPhoneRoute ? <PhoneCameraPage /> : <Dashboard />;
}

export default App;
