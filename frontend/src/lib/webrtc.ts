import { getWebSocketBase } from './api';

export type ConnectionStatus =
  | 'disconnected'
  | 'waiting'
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'error';

export interface HostWebRTCCallbacks {
  onStatusChange: (status: ConnectionStatus, detail?: string) => void;
  onRemoteStream: (stream: MediaStream) => void;
  onCameraInfo?: (info: { facing?: string; width?: number; height?: number }) => void;
}

/**
 * Desktop-side WebRTC receiver connected to FastAPI WebSocket signaling.
 */
export class HostWebRTCReceiver {
  private ws: WebSocket | null = null;
  private pc: RTCPeerConnection | null = null;
  private pendingCandidates: RTCIceCandidateInit[] = [];
  private closed = false;

  constructor(
    private readonly sessionId: string,
    private readonly hostToken: string,
    private readonly iceServers: RTCIceServer[],
    private readonly callbacks: HostWebRTCCallbacks,
  ) {}

  connect(): void {
    this.closed = false;
    this.callbacks.onStatusChange('waiting', 'Waiting for phone to scan QR code...');

    const url = `${getWebSocketBase()}/ws/signal/${encodeURIComponent(
      this.sessionId,
    )}?role=host&token=${encodeURIComponent(this.hostToken)}`;
    const ws = new WebSocket(url);
    this.ws = ws;

    ws.onopen = () => {
      this.callbacks.onStatusChange('waiting', 'Signaling ready — scan QR on iPhone');
    };

    ws.onmessage = async (event) => {
      let msg: Record<string, unknown>;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }

      const type = String(msg.type || '');
      if (type === 'peer-joined' && msg.role === 'phone') {
        this.callbacks.onStatusChange('connecting', 'Phone joined — negotiating WebRTC...');
      } else if (type === 'peer-left' && msg.role === 'phone') {
        this.callbacks.onStatusChange('waiting', 'Phone disconnected — waiting for reconnect');
        this.closePeer();
      } else if (type === 'camera-info') {
        this.callbacks.onCameraInfo?.({
          facing: typeof msg.facing === 'string' ? msg.facing : undefined,
          width: typeof msg.width === 'number' ? msg.width : undefined,
          height: typeof msg.height === 'number' ? msg.height : undefined,
        });
      } else if (type === 'offer' && msg.sdp) {
        await this.handleOffer(msg.sdp as RTCSessionDescriptionInit);
      } else if (type === 'ice' && msg.candidate) {
        const cand = msg.candidate as RTCIceCandidateInit;
        if (this.pc && this.pc.remoteDescription) {
          try {
            await this.pc.addIceCandidate(cand);
          } catch {
            // ignore transient candidate error
          }
        } else {
          this.pendingCandidates.push(cand);
        }
      } else if (type === 'bye') {
        this.callbacks.onStatusChange('disconnected', 'Phone stopped camera sharing');
        this.closePeer();
      }
    };

    ws.onerror = () => {
      if (!this.closed) {
        this.callbacks.onStatusChange('error', 'Signaling connection error');
      }
    };

    ws.onclose = () => {
      if (!this.closed) {
        this.callbacks.onStatusChange('disconnected', 'Signaling channel closed');
      }
    };
  }

  sendCommand(command: string, payload: Record<string, unknown> = {}): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: 'command', command, ...payload }));
    }
  }

  private createPeer(): RTCPeerConnection {
    this.closePeer();
    const pc = new RTCPeerConnection({ iceServers: this.iceServers });
    this.pc = pc;

    pc.onicecandidate = (ev) => {
      if (ev.candidate && this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'ice', candidate: ev.candidate.toJSON() }));
      }
    };

    pc.ontrack = (ev) => {
      const stream = ev.streams[0] || new MediaStream([ev.track]);
      this.callbacks.onRemoteStream(stream);
    };

    pc.onconnectionstatechange = () => {
      const state = pc.connectionState;
      if (state === 'connected') {
        this.callbacks.onStatusChange('connected', 'Live WebRTC video connected');
      } else if (state === 'connecting') {
        this.callbacks.onStatusChange('connecting', 'Establishing WebRTC media path...');
      } else if (state === 'disconnected') {
        this.callbacks.onStatusChange('reconnecting', 'WebRTC interrupted — reconnecting...');
      } else if (state === 'failed') {
        this.callbacks.onStatusChange('error', 'WebRTC connection failed (check TURN/firewall)');
      }
    };

    return pc;
  }

  private async handleOffer(sdp: RTCSessionDescriptionInit): Promise<void> {
    const pc = this.createPeer();
    await pc.setRemoteDescription(new RTCSessionDescription(sdp));
    for (const c of this.pendingCandidates) {
      try {
        await pc.addIceCandidate(c);
      } catch {
        // ignore
      }
    }
    this.pendingCandidates = [];

    const answer = await pc.createAnswer();
    await pc.setLocalDescription(answer);
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: 'answer', sdp: pc.localDescription }));
    }
  }

  private closePeer(): void {
    if (this.pc) {
      this.pc.ontrack = null;
      this.pc.onicecandidate = null;
      this.pc.onconnectionstatechange = null;
      this.pc.close();
      this.pc = null;
    }
    this.pendingCandidates = [];
  }

  disconnect(): void {
    this.closed = true;
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      try {
        this.ws.send(JSON.stringify({ type: 'bye' }));
      } catch {
        // ignore
      }
    }
    this.closePeer();
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}

/**
 * Wait until a local video element backed by a camera MediaStream actually produces
 * live, unmuted frames with non-zero dimensions (critical for iOS Safari).
 */
export async function waitForLiveVideoFrames(
  videoEl: HTMLVideoElement,
  stream: MediaStream,
  timeoutMs = 10_000,
): Promise<{ width: number; height: number }> {
  videoEl.srcObject = stream;
  videoEl.muted = true;
  videoEl.playsInline = true;
  videoEl.autoplay = true;

  try {
    await videoEl.play();
  } catch {
    // iOS Safari may resolve play on next microtask after user gesture
  }

  const start = performance.now();
  while (performance.now() - start < timeoutMs) {
    const track = stream.getVideoTracks()[0];
    if (
      track &&
      track.readyState === 'live' &&
      !track.muted &&
      videoEl.readyState >= 2 &&
      videoEl.videoWidth > 0 &&
      videoEl.videoHeight > 0
    ) {
      return { width: videoEl.videoWidth, height: videoEl.videoHeight };
    }
    await new Promise((r) => setTimeout(r, 120));
  }

  if (videoEl.videoWidth > 0 && videoEl.videoHeight > 0) {
    return { width: videoEl.videoWidth, height: videoEl.videoHeight };
  }
  throw new Error(
    'Camera opened but produced no video frames within 10s. Ensure no other app is using the camera and try again.',
  );
}
