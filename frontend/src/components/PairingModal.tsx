import React, { useState } from 'react';
import { Check, Copy, QrCode, RefreshCw, ShieldCheck, Smartphone, X } from 'lucide-react';
import type { SessionCreateResponse } from '../types/vision';
import type { ConnectionStatus } from '../lib/webrtc';

interface PairingModalProps {
  open: boolean;
  session: SessionCreateResponse | null;
  connectionStatus: ConnectionStatus;
  statusDetail: string;
  onClose: () => void;
  onRegenerate: () => void;
}

export const PairingModal: React.FC<PairingModalProps> = ({
  open,
  session,
  connectionStatus,
  statusDetail,
  onClose,
  onRegenerate,
}) => {
  const [copied, setCopied] = useState(false);

  if (!open || !session) return null;

  const isLocalhostUrl =
    session.phone_url.includes('localhost') || session.phone_url.includes('127.0.0.1');
  const isInsecureHttp = session.phone_url.startsWith('http://');

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(session.phone_url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-surface-900 shadow-2xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <QrCode className="w-5 h-5 text-cyan-400" />
            <h3 className="font-semibold text-white">Pair iPhone Camera</h3>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            aria-label="Close pairing dialog"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="flex flex-col items-center">
            <div className="p-3 bg-white rounded-xl shadow-inner">
              <img
                src={session.qr_data_url}
                alt="VisionBridge Device Pairing QR Code"
                className="w-52 h-52 object-contain"
              />
            </div>

            <div className="mt-3 text-center">
              <div className="text-xs uppercase tracking-wider text-slate-400">
                Single-Use Pairing PIN
              </div>
              <div className="text-2xl font-mono font-bold tracking-[0.28em] text-cyan-300 mt-0.5">
                {session.pin.slice(0, 3)} {session.pin.slice(3)}
              </div>
            </div>
          </div>

          <div className="rounded-lg bg-surface-800 border border-slate-700/70 p-2.5 flex items-center justify-between gap-2">
            <span className="text-xs font-mono text-slate-300 truncate">{session.phone_url}</span>
            <button
              onClick={copyLink}
              className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-700 hover:bg-slate-600 text-xs text-white"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>

          {(isLocalhostUrl || isInsecureHttp) && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200 leading-relaxed">
              <strong>iPhone HTTPS Notice:</strong> iOS Safari requires an{' '}
              <code className="font-mono">https://</code> URL reachable from your phone (LAN IP with
              local TLS cert via <code className="font-mono">scripts/generate_certs.sh</code> or a
              Cloudflare tunnel with <code className="font-mono">PUBLIC_URL</code>).
            </div>
          )}

          <div className="flex items-center justify-between text-xs text-slate-400 bg-surface-800/60 rounded-lg px-3 py-2">
            <span className="flex items-center gap-1.5">
              <Smartphone className="w-3.5 h-3.5 text-cyan-400" />
              {statusDetail}
            </span>
            <span className="uppercase font-mono text-[11px] text-cyan-300">
              {connectionStatus}
            </span>
          </div>

          <div className="flex items-center justify-between pt-1">
            <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
              Single-use token · expires in 10 min
            </span>
            <button
              onClick={onRegenerate}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
            >
              <RefreshCw className="w-3.5 h-3.5" /> New QR
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
