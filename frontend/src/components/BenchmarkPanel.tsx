import React, { useEffect, useState } from 'react';
import { FlaskConical, Play, RefreshCw } from 'lucide-react';
import { api } from '../lib/api';

export const BenchmarkPanel: React.FC = () => {
  const [results, setResults] = useState<Record<string, unknown> | null>(null);
  const [quickResult, setQuickResult] = useState<Record<string, unknown> | null>(null);
  const [running, setRunning] = useState(false);

  const loadResults = async () => {
    try {
      const res = await api.getBenchmarkResults();
      if (res.available && res.results) {
        setResults(res.results);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadResults();
  }, []);

  const runQuick = async () => {
    setRunning(true);
    try {
      const res = await api.runQuickBenchmark(30);
      setQuickResult(res);
    } finally {
      setRunning(false);
    }
  };

  const backends = (results?.backends as Array<Record<string, unknown>>) || [];

  return (
    <div className="rounded-xl border border-slate-800 bg-surface-900 p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
          <FlaskConical className="w-4 h-4 text-cyan-400" />
          Edge AI Benchmark Suite (PyTorch vs ONNX)
        </h2>
        <div className="flex items-center gap-2">
          <button
            onClick={loadResults}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-300 border border-slate-700"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button
            onClick={runQuick}
            disabled={running}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs text-white font-medium"
          >
            <Play className="w-3.5 h-3.5" />
            {running ? 'Benchmarking (30 frames)...' : 'Run Live Latency Check'}
          </button>
        </div>
      </div>

      {quickResult && (
        <div className="rounded-lg border border-indigo-500/30 bg-indigo-500/10 p-3 text-xs text-indigo-100 flex flex-wrap gap-4">
          <span>
            <strong>Live Check ({String(quickResult.backend)} / {String(quickResult.device)}):</strong>
          </span>
          <span>FPS: <strong>{String(quickResult.average_fps)}</strong></span>
          <span>Mean: <strong>{String(quickResult.mean_latency_ms)} ms</strong></span>
          <span>Median: <strong>{String(quickResult.median_latency_ms)} ms</strong></span>
          <span>P95: <strong>{String(quickResult.p95_latency_ms)} ms</strong></span>
        </div>
      )}

      {backends.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-surface-800/80 text-slate-400">
              <tr>
                <th className="px-3 py-2">Backend</th>
                <th className="px-3 py-2">Device</th>
                <th className="px-3 py-2">Avg FPS</th>
                <th className="px-3 py-2">Median (ms)</th>
                <th className="px-3 py-2">P95 (ms)</th>
                <th className="px-3 py-2">P99 (ms)</th>
                <th className="px-3 py-2">Size (MB)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {backends.map((b, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-2 font-mono text-white uppercase">{String(b.backend)}</td>
                  <td className="px-3 py-2 font-mono text-cyan-300 uppercase">{String(b.device)}</td>
                  <td className="px-3 py-2 font-mono font-semibold text-emerald-400">
                    {String(b.average_fps)}
                  </td>
                  <td className="px-3 py-2 font-mono">{String(b.median_latency_ms)}</td>
                  <td className="px-3 py-2 font-mono">{String(b.p95_latency_ms)}</td>
                  <td className="px-3 py-2 font-mono">{String(b.p99_latency_ms)}</td>
                  <td className="px-3 py-2 font-mono">{String(b.model_size_mb)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-xs text-slate-500">
          No saved benchmark report found yet. Run <code className="font-mono">python backend/benchmarks/run_benchmark.py</code> or click &quot;Run Live Latency Check&quot;.
        </p>
      )}
    </div>
  );
};
