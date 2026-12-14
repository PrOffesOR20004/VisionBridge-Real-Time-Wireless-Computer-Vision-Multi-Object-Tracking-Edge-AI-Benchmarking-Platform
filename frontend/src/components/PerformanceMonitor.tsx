import React from 'react';
import { Activity, Cpu, Gauge, HardDrive, MemoryStick, Zap } from 'lucide-react';
import type { PerformanceMetrics } from '../types/vision';

interface PerformanceMonitorProps {
  metrics: PerformanceMetrics;
}

const BarGauge: React.FC<{ value: number; colorClass: string }> = ({ value, colorClass }) => (
  <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden mt-1.5">
    <div
      className={`h-full rounded-full transition-all duration-300 ${colorClass}`}
      style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
    />
  </div>
);

export const PerformanceMonitor: React.FC<PerformanceMonitorProps> = ({ metrics }) => {
  const hw = metrics.hardware;
  const vramPct =
    hw.gpu_memory_used_mb != null && hw.gpu_memory_total_mb
      ? (hw.gpu_memory_used_mb / hw.gpu_memory_total_mb) * 100
      : 0;

  return (
    <div className="rounded-xl border border-slate-800 bg-surface-900 p-4 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
          <Activity className="w-4 h-4 text-cyan-400" />
          Performance & Hardware Monitor
        </h2>
        <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-800 text-cyan-300 font-mono">
          {metrics.backend.toUpperCase()} · {metrics.device.toUpperCase()}
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
        <div className="rounded-lg bg-surface-800/80 p-2.5 border border-slate-800/80">
          <div className="text-slate-400 flex items-center gap-1">
            <Gauge className="w-3.5 h-3.5 text-emerald-400" /> Current / Avg FPS
          </div>
          <div className="mt-1 text-lg font-bold text-white tabular-nums">
            {metrics.current_fps.toFixed(1)}{' '}
            <span className="text-xs font-normal text-slate-400">
              / {metrics.average_fps.toFixed(1)}
            </span>
          </div>
          <div className="text-[11px] text-slate-500">Video input: {metrics.video_fps.toFixed(1)} fps</div>
        </div>

        <div className="rounded-lg bg-surface-800/80 p-2.5 border border-slate-800/80">
          <div className="text-slate-400 flex items-center gap-1">
            <Zap className="w-3.5 h-3.5 text-amber-400" /> Inference Latency
          </div>
          <div className="mt-1 text-lg font-bold text-white tabular-nums">
            {metrics.inference_latency_ms.toFixed(1)} <span className="text-xs font-normal">ms</span>
          </div>
          <div className="text-[11px] text-slate-500">
            P95: {metrics.p95_inference_latency_ms.toFixed(1)} ms
          </div>
        </div>

        <div className="rounded-lg bg-surface-800/80 p-2.5 border border-slate-800/80">
          <div className="text-slate-400">End-to-End Latency</div>
          <div className="mt-1 text-lg font-bold text-white tabular-nums">
            {metrics.e2e_latency_ms.toFixed(1)} <span className="text-xs font-normal">ms</span>
          </div>
          <div className="text-[11px] text-slate-500">
            Avg conf: {(metrics.average_confidence * 100).toFixed(1)}%
          </div>
        </div>

        <div className="rounded-lg bg-surface-800/80 p-2.5 border border-slate-800/80">
          <div className="text-slate-400">Dropped Frames</div>
          <div className="mt-1 text-lg font-bold text-white tabular-nums">
            {metrics.dropped_frames}
          </div>
          <div className="text-[11px] text-slate-500">
            Processed: {metrics.processed_frames} / {metrics.received_frames}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs pt-1">
        <div className="rounded-lg bg-surface-800/60 p-2.5 border border-slate-800/60">
          <div className="flex justify-between text-slate-300">
            <span className="flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-cyan-400" /> CPU Utilisation
            </span>
            <span className="font-mono">{hw.cpu_percent.toFixed(1)}%</span>
          </div>
          <BarGauge value={hw.cpu_percent} colorClass="bg-cyan-400" />
        </div>

        <div className="rounded-lg bg-surface-800/60 p-2.5 border border-slate-800/60">
          <div className="flex justify-between text-slate-300">
            <span className="flex items-center gap-1.5">
              <MemoryStick className="w-3.5 h-3.5 text-indigo-400" /> System RAM
            </span>
            <span className="font-mono">
              {(hw.ram_used_mb / 1024).toFixed(1)} / {(hw.ram_total_mb / 1024).toFixed(1)} GB
            </span>
          </div>
          <BarGauge value={hw.ram_percent} colorClass="bg-indigo-400" />
        </div>

        <div className="rounded-lg bg-surface-800/60 p-2.5 border border-slate-800/60">
          <div className="flex justify-between text-slate-300">
            <span className="flex items-center gap-1.5 truncate">
              <HardDrive className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
              {hw.gpu_available ? hw.gpu_name || 'NVIDIA GPU' : 'GPU (CPU Mode)'}
            </span>
            <span className="font-mono shrink-0">
              {hw.gpu_available && hw.gpu_utilization_percent != null
                ? `${hw.gpu_utilization_percent.toFixed(0)}% · ${Math.round(
                    hw.gpu_memory_used_mb || 0,
                  )}MB`
                : 'N/A'}
            </span>
          </div>
          <BarGauge
            value={hw.gpu_available ? hw.gpu_utilization_percent || vramPct : 0}
            colorClass="bg-emerald-400"
          />
        </div>
      </div>
    </div>
  );
};
