import React, { useState } from 'react';
import {
  Download,
  Pause,
  Play,
  SlidersHorizontal,
  Square,
  Trash2,
} from 'lucide-react';
import type { PipelineConfigUpdate, SessionState } from '../types/vision';

interface SessionControlsProps {
  sessionState: SessionState;
  backend: string;
  device: string;
  onControl: (action: 'start' | 'pause' | 'resume' | 'stop' | 'clear') => void;
  onExport: (fmt: 'json' | 'csv') => void;
  onUpdateConfig: (cfg: PipelineConfigUpdate) => Promise<void>;
}

export const SessionControls: React.FC<SessionControlsProps> = ({
  sessionState,
  backend,
  device,
  onControl,
  onExport,
  onUpdateConfig,
}) => {
  const [confidence, setConfidence] = useState(0.35);
  const [trackingThresh, setTrackingThresh] = useState(0.25);
  const [maxLostSec, setMaxLostSec] = useState(3.0);
  const [targetFps, setTargetFps] = useState(20);
  const [resolution, setResolution] = useState(640);
  const [selectedBackend, setSelectedBackend] = useState<'pytorch' | 'onnx'>(
    backend === 'onnx' ? 'onnx' : 'pytorch',
  );
  const [saving, setSaving] = useState(false);

  const applySettings = async () => {
    setSaving(true);
    try {
      await onUpdateConfig({
        detection_confidence: confidence,
        tracking_threshold: trackingThresh,
        max_lost_seconds: maxLostSec,
        target_inference_fps: targetFps,
        input_resolution: resolution,
        inference_backend: selectedBackend,
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-800 bg-surface-900 p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-cyan-400" />
          Session Controls & AI Pipeline Config
        </h2>

        <div className="flex flex-wrap items-center gap-2">
          {sessionState === 'running' ? (
            <button
              onClick={() => onControl('pause')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/40 text-xs font-medium"
            >
              <Pause className="w-3.5 h-3.5" /> Pause
            </button>
          ) : (
            <button
              onClick={() => onControl(sessionState === 'paused' ? 'resume' : 'start')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/40 text-xs font-medium"
            >
              <Play className="w-3.5 h-3.5" /> {sessionState === 'paused' ? 'Resume' : 'Start'}
            </button>
          )}

          <button
            onClick={() => onControl('stop')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 border border-rose-500/40 text-xs font-medium"
          >
            <Square className="w-3.5 h-3.5" /> Stop
          </button>

          <button
            onClick={() => onControl('clear')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-medium"
          >
            <Trash2 className="w-3.5 h-3.5" /> Clear History
          </button>

          <button
            onClick={() => onExport('json')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40 text-xs font-medium"
          >
            <Download className="w-3.5 h-3.5" /> Export JSON
          </button>

          <button
            onClick={() => onExport('csv')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-medium"
          >
            <Download className="w-3.5 h-3.5" /> CSV
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 text-xs pt-1">
        <label className="space-y-1">
          <div className="flex justify-between text-slate-400">
            <span>Confidence</span>
            <span className="font-mono text-slate-200">{Math.round(confidence * 100)}%</span>
          </div>
          <input
            type="range"
            min={0.1}
            max={0.9}
            step={0.05}
            value={confidence}
            onChange={(e) => setConfidence(parseFloat(e.target.value))}
            className="w-full accent-cyan-400"
          />
        </label>

        <label className="space-y-1">
          <div className="flex justify-between text-slate-400">
            <span>Track IoU</span>
            <span className="font-mono text-slate-200">{trackingThresh.toFixed(2)}</span>
          </div>
          <input
            type="range"
            min={0.1}
            max={0.7}
            step={0.05}
            value={trackingThresh}
            onChange={(e) => setTrackingThresh(parseFloat(e.target.value))}
            className="w-full accent-cyan-400"
          />
        </label>

        <label className="space-y-1">
          <div className="flex justify-between text-slate-400">
            <span>Lost TTL</span>
            <span className="font-mono text-slate-200">{maxLostSec.toFixed(1)}s</span>
          </div>
          <input
            type="range"
            min={1}
            max={10}
            step={0.5}
            value={maxLostSec}
            onChange={(e) => setMaxLostSec(parseFloat(e.target.value))}
            className="w-full accent-cyan-400"
          />
        </label>

        <label className="space-y-1">
          <div className="flex justify-between text-slate-400">
            <span>Target FPS</span>
            <span className="font-mono text-slate-200">{targetFps}</span>
          </div>
          <input
            type="range"
            min={5}
            max={30}
            step={1}
            value={targetFps}
            onChange={(e) => setTargetFps(parseInt(e.target.value, 10))}
            className="w-full accent-cyan-400"
          />
        </label>

        <label className="space-y-1">
          <span className="text-slate-400 block">Backend ({device})</span>
          <select
            value={selectedBackend}
            onChange={(e) => setSelectedBackend(e.target.value as 'pytorch' | 'onnx')}
            className="w-full rounded-lg bg-surface-800 border border-slate-700 px-2 py-1 text-slate-200"
          >
            <option value="pytorch">PyTorch (CUDA/CPU)</option>
            <option value="onnx">ONNX Runtime</option>
          </select>
        </label>

        <div className="flex flex-col justify-between">
          <label className="space-y-1">
            <span className="text-slate-400 block">Input Size</span>
            <select
              value={resolution}
              onChange={(e) => setResolution(parseInt(e.target.value, 10))}
              className="w-full rounded-lg bg-surface-800 border border-slate-700 px-2 py-1 text-slate-200"
            >
              <option value={320}>320×320</option>
              <option value={480}>480×480</option>
              <option value={640}>640×640</option>
            </select>
          </label>
          <button
            onClick={applySettings}
            disabled={saving}
            className="mt-2 w-full py-1 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white font-medium transition-colors"
          >
            {saving ? 'Applying...' : 'Apply'}
          </button>
        </div>
      </div>
    </div>
  );
};
