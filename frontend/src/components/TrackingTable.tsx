import React from 'react';
import { Crosshair } from 'lucide-react';
import type { ObjectCategory, TrackedObject } from '../types/vision';

interface TrackingTableProps {
  tracks: TrackedObject[];
}

const BADGE_STYLE: Record<ObjectCategory, string> = {
  HUMAN: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  ANIMAL: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  BIRD: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
  VEHICLE: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  OTHER: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
};

const STATUS_DOT: Record<string, string> = {
  active: 'bg-emerald-400',
  lost: 'bg-amber-400',
  expired: 'bg-slate-500',
};

function fmtTime(ts: number): string {
  return new Date(ts * 1000).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export const TrackingTable: React.FC<TrackingTableProps> = ({ tracks }) => {
  return (
    <div className="rounded-xl border border-slate-800 bg-surface-900 overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
          <Crosshair className="w-4 h-4 text-cyan-400" />
          Object Tracking Table
        </h2>
        <span className="text-xs text-slate-400">{tracks.length} tracked entries</span>
      </div>

      <div className="overflow-x-auto max-h-80 overflow-y-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-surface-800/80 text-slate-400 sticky top-0">
            <tr>
              <th className="px-3 py-2 font-medium">Track ID</th>
              <th className="px-3 py-2 font-medium">Category</th>
              <th className="px-3 py-2 font-medium">Model Class</th>
              <th className="px-3 py-2 font-medium">Confidence</th>
              <th className="px-3 py-2 font-medium">Position (cx, cy)</th>
              <th className="px-3 py-2 font-medium">First Seen</th>
              <th className="px-3 py-2 font-medium">Last Seen</th>
              <th className="px-3 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {tracks.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                  No tracked objects yet. Start a camera or test stream to run live YOLO + ByteTrack inference.
                </td>
              </tr>
            ) : (
              tracks.map((t) => (
                <tr key={t.track_id} className="hover:bg-surface-800/50 transition-colors">
                  <td className="px-3 py-2 font-mono font-semibold text-white">
                    #{String(t.track_id).padStart(3, '0')}
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={`inline-flex items-center px-2 py-0.5 rounded border text-[11px] font-medium ${
                        BADGE_STYLE[t.category]
                      }`}
                    >
                      {t.category}
                    </span>
                  </td>
                  <td className="px-3 py-2 capitalize text-slate-200">{t.original_class}</td>
                  <td className="px-3 py-2 font-mono text-slate-200">
                    {(t.confidence * 100).toFixed(1)}%
                  </td>
                  <td className="px-3 py-2 font-mono text-slate-400">
                    ({Math.round(t.bbox.cx)}, {Math.round(t.bbox.cy)})
                  </td>
                  <td className="px-3 py-2 font-mono text-slate-400">
                    {fmtTime(t.first_detected_at)}
                  </td>
                  <td className="px-3 py-2 font-mono text-slate-400">
                    {fmtTime(t.last_detected_at)}
                  </td>
                  <td className="px-3 py-2">
                    <span className="inline-flex items-center gap-1.5 capitalize text-slate-300">
                      <span className={`w-2 h-2 rounded-full ${STATUS_DOT[t.status] || 'bg-slate-500'}`} />
                      {t.status}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
