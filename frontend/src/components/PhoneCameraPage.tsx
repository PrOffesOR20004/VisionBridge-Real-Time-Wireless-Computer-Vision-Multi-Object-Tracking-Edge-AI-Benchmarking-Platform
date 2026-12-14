import React, { useEffect, useRef, useState } from 'react';
import { Camera, RefreshCw, ShieldCheck, Smartphone, Square, Wifi, WifiOff } from 'lucide-react';
import { api, getWebSocketBase } from '../lib/api';
import { waitForLiveVideoFrames } from '../lib/webrtc';

export const PhoneCameraPage: React.FC = () => {
  const params = new URLSearchParams(window.location.search);
  const urlSid = params.get('sid') || '';
  const urlToken = params.get('pt') || '';

  const [pin, setPin] = useState('');
  const [facing, setFacing] = useState<'environment' | 'user'>('environment');
  const [paired, setPaired] = useState<{
    sessionId: string;
    phoneToken: string;
    iceServers: RTCIceServer[];
  } | null>(null);
  const [status, setStatus] = useState<string>('Ready to pair with laptop');
  const [error, setError] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);

  const isSecureContextOk =
    window.isSecureContext ||
    window.location.hostname === 'localhost' ||
    window.location.hostname === '127.0.0.1';

  useEffect(() => {
    if (urlSid && urlToken && !paired) {
      setStatus('Verifying QR pairing token...');
      api
        .pairByToken(urlSid, urlToken)
        .then((res) => {
          setPaired({
            sessionId: res.session_id,
            phoneToken: res.phone_token,
            iceServers: res.ice_servers,
          });
          setStatus('Paired! Tap "Allow Camera & Start Streaming" below.');
        })
        .catch((err) => {
          setError(err instanceof Error ? err.message : 'Pairing failed');
          setStatus('Pairing failed — enter a fresh 6-digit PIN');
        });
    }
    return () => {
      stopStreaming();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handlePinSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const cleaned = pin.replace(/\s+/g, '');
    if (cleaned.length !== 6) {
      setError('Enter the 6-digit pairing PIN shown on your laptop.');
      return;
    }
    try {
      setStatus('Pairing...');
      const res = await api.pairByPin(cleaned);
      setPaired({
        sessionId: res.session_id,
        phoneToken: res.phone_token,
        iceServers: res.ice_servers,
      });
      setStatus('Paired! Tap "Allow Camera & Start Streaming".');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid PIN');
      setStatus('Pairing failed');
    }
  };

  const stopStreaming = () => {
    if (wsRef.current) {
      try {
        if (wsRef.current.readyState === WebSocket.OPEN) {
          wsRef.current.send(JSON.stringify({ type: 'bye' }));
        }
        wsRef.current.close();
      } catch {
        // ignore
      }
      wsRef.current = null;
    }
    if (pcRef.current) {
      pcRef.current.close();
      pcRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setStreaming(false);
    setStatus('Camera stopped');
  };

  const openCameraStream = async (desiredFacing: 'environment' | 'user') => {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error(
        'Camera API unavailable. Open VisionBridge over HTTPS (required by iOS Safari).',
      );
    }
    return navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: { ideal: desiredFacing },
        width: { ideal: 1280 },
        height: { ideal: 720 },
        frameRate: { ideal: 24, max: 30 },
      },
    });
  };

  const startStreaming = async () => {
    if (!paired || !videoRef.current) return;
    setError(null);
    setStreaming(true);
    setStatus('Requesting camera permission...');

    try {
      const stream = await openCameraStream(facing);
      streamRef.current = stream;

      // Critical iOS Safari fix: reveal & play local preview BEFORE creating WebRTC offer
      setStatus('Starting local camera preview...');
      const dims = await waitForLiveVideoFrames(videoRef.current, stream, 10_000);

      setStatus('Connecting to VisionBridge signaling...');
      const wsUrl = `${getWebSocketBase()}/ws/signal/${encodeURIComponent(
        paired.sessionId,
      )}?role=phone&token=${encodeURIComponent(paired.phoneToken)}`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      const pc = new RTCPeerConnection({ iceServers: paired.iceServers });
      pcRef.current = pc;

      stream.getTracks().forEach((track) => pc.addTrack(track, stream));

      pc.onicecandidate = (ev) => {
        if (ev.candidate && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'ice', candidate: ev.candidate.toJSON() }));
        }
      };

      pc.onconnectionstatechange = () => {
        if (pc.connectionState === 'connected') {
          setStatus(`LIVE · Streaming ${dims.width}×${dims.height} via WebRTC`);
        } else if (pc.connectionState === 'failed') {
          setError('WebRTC peer connection failed. Configure TURN for restrictive networks.');
        }
      };

      ws.onopen = async () => {
        ws.send(
          JSON.stringify({
            type: 'camera-info',
            facing,
            width: dims.width,
            height: dims.height,
          }),
        );
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        ws.send(JSON.stringify({ type: 'offer', sdp: pc.localDescription }));
        setStatus('Offer sent — connecting to laptop...');
      };

      ws.onmessage = async (event) => {
        let msg: Record<string, unknown>;
        try {
          msg = JSON.parse(event.data);
        } catch {
          return;
        }
        if (msg.type === 'answer' && msg.sdp) {
          await pc.setRemoteDescription(
            new RTCSessionDescription(msg.sdp as RTCSessionDescriptionInit),
          );
        } else if (msg.type === 'ice' && msg.candidate) {
          try {
            await pc.addIceCandidate(msg.candidate as RTCIceCandidateInit);
          } catch {
            // ignore
          }
        } else if (msg.type === 'command' && msg.command === 'flip') {
          await flipCamera();
        } else if (msg.type === 'bye' || msg.type === 'session-closed') {
          stopStreaming();
        }
      };

      ws.onerror = () => {
        setError('Signaling WebSocket error');
      };
    } catch (err) {
      stopStreaming();
      setError(err instanceof Error ? err.message : 'Unable to start camera');
    }
  };

  const flipCamera = async () => {
    const nextFacing = facing === 'environment' ? 'user' : 'environment';
    setFacing(nextFacing);
    if (!streaming || !pcRef.current || !videoRef.current) return;

    try {
      const newStream = await openCameraStream(nextFacing);
      const dims = await waitForLiveVideoFrames(videoRef.current, newStream, 10_000);
      const newTrack = newStream.getVideoTracks()[0];
      const sender = pcRef.current.getSenders().find((s) => s.track?.kind === 'video');
      if (sender && newTrack) {
        await sender.replaceTrack(newTrack);
      }
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = newStream;
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: 'camera-info',
            facing: nextFacing,
            width: dims.width,
            height: dims.height,
          }),
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to switch camera');
    }
  };

  return (
    <div className="min-h-screen bg-surface-950 text-slate-100 flex flex-col items-center justify-center p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-surface-900 overflow-hidden shadow-2xl">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Smartphone className="w-5 h-5 text-cyan-400" />
            <span className="font-semibold">VisionBridge Camera</span>
          </div>
          {streaming ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-rose-500/20 border border-rose-500/40 text-rose-300 text-xs font-semibold">
              <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse" /> LIVE
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 text-xs text-slate-400">
              {paired ? <Wifi className="w-3.5 h-3.5 text-emerald-400" /> : <WifiOff className="w-3.5 h-3.5" />}
              {paired ? 'Paired' : 'Unpaired'}
            </span>
          )}
        </div>

        <div className="p-5 space-y-4">
          {!isSecureContextOk && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              <strong>HTTPS Required:</strong> Mobile browsers block camera access on insecure HTTP.
              Open the <code className="font-mono">https://</code> URL from your laptop.
            </div>
          )}

          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              {error}
            </div>
          )}

          <div
            className={`relative aspect-video rounded-xl bg-black overflow-hidden border border-slate-800 ${
              streaming ? 'block' : 'hidden'
            }`}
          >
            <video
              ref={videoRef}
              playsInline
              muted
              autoPlay
              className="w-full h-full object-cover"
            />
          </div>

          {!paired ? (
            <form onSubmit={handlePinSubmit} className="space-y-3">
              <label className="block text-xs text-slate-400">
                Enter the 6-digit PIN shown on your laptop:
              </label>
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="123456"
                value={pin}
                onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 6))}
                className="w-full text-center text-2xl font-mono tracking-[0.35em] rounded-xl bg-surface-800 border border-slate-700 py-3 text-white focus:outline-none focus:border-cyan-400"
              />
              <button
                type="submit"
                className="w-full py-3 rounded-xl bg-cyan-600 hover:bg-cyan-500 font-semibold text-white transition-colors"
              >
                Pair Device
              </button>
            </form>
          ) : !streaming ? (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setFacing('environment')}
                  className={`py-2.5 rounded-xl text-xs font-medium border ${
                    facing === 'environment'
                      ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                      : 'bg-surface-800 border-slate-700 text-slate-400'
                  }`}
                >
                  Rear Camera
                </button>
                <button
                  type="button"
                  onClick={() => setFacing('user')}
                  className={`py-2.5 rounded-xl text-xs font-medium border ${
                    facing === 'user'
                      ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                      : 'bg-surface-800 border-slate-700 text-slate-400'
                  }`}
                >
                  Front Camera
                </button>
              </div>
              <button
                type="button"
                onClick={startStreaming}
                className="w-full py-3.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 font-semibold text-white flex items-center justify-center gap-2"
              >
                <Camera className="w-5 h-5" /> Allow Camera & Start Streaming
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={flipCamera}
                className="py-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium text-white flex items-center justify-center gap-2 border border-slate-700"
              >
                <RefreshCw className="w-4 h-4" /> Flip Camera
              </button>
              <button
                type="button"
                onClick={stopStreaming}
                className="py-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-sm font-semibold text-white flex items-center justify-center gap-2"
              >
                <Square className="w-4 h-4" /> Stop Sharing
              </button>
            </div>
          )}

          <div className="text-center text-xs text-slate-400 pt-1">{status}</div>
          <div className="flex items-center justify-center gap-1.5 text-[11px] text-slate-500">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            Encrypted WebRTC stream · stops immediately when closed
          </div>
        </div>
      </div>
    </div>
  );
};
