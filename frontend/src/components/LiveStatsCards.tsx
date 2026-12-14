import React from 'react';
import { Bird, Car, Dog, Layers, Package, User } from 'lucide-react';
import type { CategoryCounts, ObjectCategory } from '../types/vision';

interface LiveStatsCardsProps {
  active: CategoryCounts;
  cumulative: CategoryCounts;
}

const CARDS: {
  key: ObjectCategory;
  label: string;
  accent: string;
  bg: string;
  icon: React.FC<{ className?: string }>;
}[] = [
  { key: 'HUMAN', label: 'Humans', accent: 'text-cyan-400', bg: 'bg-cyan-500/10 border-cyan-500/30', icon: User },
  { key: 'ANIMAL', label: 'Animals', accent: 'text-amber-400', bg: 'bg-amber-500/10 border-amber-500/30', icon: Dog },
  { key: 'BIRD', label: 'Birds', accent: 'text-purple-400', bg: 'bg-purple-500/10 border-purple-500/30', icon: Bird },
  { key: 'VEHICLE', label: 'Vehicles', accent: 'text-emerald-400', bg: 'bg-emerald-500/10 border-emerald-500/30', icon: Car },
  { key: 'OTHER', label: 'Other', accent: 'text-slate-300', bg: 'bg-slate-500/10 border-slate-500/30', icon: Package },
];

export const LiveStatsCards: React.FC<LiveStatsCardsProps> = ({ active, cumulative }) => {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
      <div className="rounded-xl border border-indigo-500/30 bg-surface-900 p-3.5 shadow-sm">
        <div className="flex items-center justify-between text-xs text-slate-400">
          <span>Active Tracked</span>
          <Layers className="w-4 h-4 text-indigo-400" />
        </div>
        <div className="mt-1.5 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-white tabular-nums">{active.total}</span>
          <span className="text-xs text-slate-400">/ {cumulative.total} total</span>
        </div>
        <div className="mt-1 text-[11px] text-indigo-300/80">Unique session tracks</div>
      </div>

      {CARDS.map(({ key, label, accent, bg, icon: Icon }) => (
        <div key={key} className={`rounded-xl border p-3.5 ${bg} bg-surface-900/80`}>
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>{label}</span>
            <Icon className={`w-4 h-4 ${accent}`} />
          </div>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className={`text-2xl font-bold tabular-nums ${accent}`}>{active[key]}</span>
            <span className="text-xs text-slate-400">live</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400 tabular-nums">
            Session total: <span className="text-slate-200 font-medium">{cumulative[key]}</span>
          </div>
        </div>
      ))}
    </div>
  );
};
