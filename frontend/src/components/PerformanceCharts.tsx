import React from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3 } from 'lucide-react';
import type { CategoryCounts, TelemetryPoint } from '../types/vision';

interface PerformanceChartsProps {
  history: TelemetryPoint[];
  cumulativeCounts: CategoryCounts;
}

const CAT_COLORS = ['#22d3ee', '#f59e0b', '#a855f7', '#10b981', '#94a3b8'];

export const PerformanceCharts: React.FC<PerformanceChartsProps> = ({
  history,
  cumulativeCounts,
}) => {
  const chartData = history.map((pt, i) => ({
    idx: i + 1,
    time: new Date(pt.timestamp * 1000).toLocaleTimeString([], {
      minute: '2-digit',
      second: '2-digit',
    }),
    fps: pt.fps,
    inferenceMs: pt.inference_latency_ms,
    e2eMs: pt.e2e_latency_ms,
    objects: pt.active_objects,
    cpu: pt.cpu_percent,
    gpu: pt.gpu_utilization_percent ?? 0,
  }));

  const distData = [
    { name: 'HUMAN', count: cumulativeCounts.HUMAN },
    { name: 'ANIMAL', count: cumulativeCounts.ANIMAL },
    { name: 'BIRD', count: cumulativeCounts.BIRD },
    { name: 'VEHICLE', count: cumulativeCounts.VEHICLE },
    { name: 'OTHER', count: cumulativeCounts.OTHER },
  ];

  return (
    <div className="rounded-xl border border-slate-800 bg-surface-900 p-4 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
          <BarChart3 className="w-4 h-4 text-cyan-400" />
          Live Telemetry & Analytics Charts
        </h2>
        <span className="text-xs text-slate-400">{history.length} samples</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-lg bg-surface-800/60 p-3 border border-slate-800/80">
          <div className="text-xs font-medium text-slate-300 mb-2">FPS & Active Objects Over Time</div>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
                <YAxis stroke="#64748b" tick={{ fontSize: 10 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0d1321', borderColor: '#334155', fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="fps" name="FPS" stroke="#22d3ee" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="objects" name="Objects" stroke="#f59e0b" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg bg-surface-800/60 p-3 border border-slate-800/80">
          <div className="text-xs font-medium text-slate-300 mb-2">Inference & E2E Latency (ms)</div>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
                <YAxis stroke="#64748b" tick={{ fontSize: 10 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0d1321', borderColor: '#334155', fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Area
                  type="monotone"
                  dataKey="e2eMs"
                  name="E2E ms"
                  stroke="#818cf8"
                  fill="#818cf8"
                  fillOpacity={0.18}
                />
                <Area
                  type="monotone"
                  dataKey="inferenceMs"
                  name="Inference ms"
                  stroke="#10b981"
                  fill="#10b981"
                  fillOpacity={0.28}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg bg-surface-800/60 p-3 border border-slate-800/80">
          <div className="text-xs font-medium text-slate-300 mb-2">
            Cumulative Category Distribution
          </div>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={distData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#64748b" tick={{ fontSize: 10 }} />
                <YAxis stroke="#64748b" tick={{ fontSize: 10 }} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0d1321', borderColor: '#334155', fontSize: 12 }}
                />
                <Bar dataKey="count" name="Unique Tracks" radius={[4, 4, 0, 0]}>
                  {distData.map((entry, idx) => (
                    <Cell key={entry.name} fill={CAT_COLORS[idx % CAT_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg bg-surface-800/60 p-3 border border-slate-800/80">
          <div className="text-xs font-medium text-slate-300 mb-2">CPU & GPU Utilisation (%)</div>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} stroke="#64748b" tick={{ fontSize: 10 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0d1321', borderColor: '#334155', fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="cpu" name="CPU %" stroke="#38bdf8" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="gpu" name="GPU %" stroke="#34d399" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
