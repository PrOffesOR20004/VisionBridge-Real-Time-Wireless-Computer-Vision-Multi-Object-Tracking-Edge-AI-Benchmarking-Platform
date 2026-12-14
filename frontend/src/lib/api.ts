import type {
  PairResponse,
  PipelineConfigUpdate,
  SessionCreateResponse,
  SessionSummaryReport,
  SystemInfo,
} from '../types/vision';

const API_BASE = '';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore parse errors
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function getWebSocketBase(): string {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}`;
}

export const api = {
  getHealth: () => requestJson<Record<string, unknown>>('/api/health'),
  getSystemInfo: () => requestJson<SystemInfo>('/api/system'),
  createSession: () =>
    requestJson<SessionCreateResponse>('/api/sessions', { method: 'POST' }),

  pairByPin: (pin: string) =>
    requestJson<PairResponse>('/api/sessions/pair', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pin }),
    }),

  pairByToken: (sessionId: string, pairingToken: string) =>
    requestJson<PairResponse>(`/api/sessions/${encodeURIComponent(sessionId)}/pair`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pairing_token: pairingToken }),
    }),

  deleteSession: (sessionId: string, hostToken: string) =>
    requestJson<{ status: string }>(`/api/sessions/${encodeURIComponent(sessionId)}`, {
      method: 'DELETE',
      headers: { 'X-Session-Token': hostToken },
    }),

  getSessionStats: (sessionId: string, hostToken: string) =>
    requestJson<SessionSummaryReport>(`/api/sessions/${encodeURIComponent(sessionId)}/stats`, {
      headers: { 'X-Session-Token': hostToken },
    }),

  controlSession: (
    sessionId: string,
    hostToken: string,
    action: 'start' | 'pause' | 'resume' | 'stop' | 'clear',
  ) =>
    requestJson<{ state: string }>(
      `/api/sessions/${encodeURIComponent(sessionId)}/control/${action}`,
      {
        method: 'POST',
        headers: { 'X-Session-Token': hostToken },
      },
    ),

  updateConfig: (sessionId: string, hostToken: string, config: PipelineConfigUpdate) =>
    requestJson<Record<string, unknown>>(
      `/api/sessions/${encodeURIComponent(sessionId)}/config`,
      {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'X-Session-Token': hostToken,
        },
        body: JSON.stringify(config),
      },
    ),

  exportReport: async (sessionId: string, hostToken: string, fmt: 'json' | 'csv') => {
    const res = await fetch(
      `/api/sessions/${encodeURIComponent(sessionId)}/export?fmt=${fmt}`,
      { headers: { 'X-Session-Token': hostToken } },
    );
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `visionbridge-${sessionId}.${fmt}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  getBenchmarkResults: () =>
    requestJson<{ available: boolean; results: Record<string, unknown> | null }>(
      '/api/benchmarks/results',
    ),

  runQuickBenchmark: (frames = 30) =>
    requestJson<Record<string, unknown>>(`/api/benchmarks/quick-latency?frames=${frames}`, {
      method: 'POST',
    }),
};
