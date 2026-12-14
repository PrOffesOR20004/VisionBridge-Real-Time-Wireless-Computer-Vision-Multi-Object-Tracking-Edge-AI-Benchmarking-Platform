import type { ObjectCategory, TrackedObject } from '../types/vision';

export const CATEGORY_COLORS: Record<ObjectCategory, string> = {
  HUMAN: '#22d3ee',   // cyan-400
  ANIMAL: '#f59e0b',  // amber-500
  BIRD: '#a855f7',    // purple-500
  VEHICLE: '#10b981', // emerald-500
  OTHER: '#94a3b8',   // slate-400
};

export const CATEGORY_BG: Record<ObjectCategory, string> = {
  HUMAN: 'rgba(34, 211, 238, 0.18)',
  ANIMAL: 'rgba(245, 158, 11, 0.18)',
  BIRD: 'rgba(168, 85, 247, 0.18)',
  VEHICLE: 'rgba(16, 185, 129, 0.18)',
  OTHER: 'rgba(148, 163, 184, 0.18)',
};

/**
 * Render bounding boxes, persistent tracking IDs, category labels, and confidence badges
 * onto the overlay canvas aligned with the inference frame dimensions.
 */
export function drawDetectionsOverlay(
  canvas: HTMLCanvasElement,
  tracks: TrackedObject[],
  frameWidth: number,
  frameHeight: number,
): void {
  const ctx = canvas.getContext('2d');
  if (!ctx || frameWidth <= 0 || frameHeight <= 0) return;

  const rect = canvas.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const targetW = Math.max(1, Math.round(rect.width * dpr));
  const targetH = Math.max(1, Math.round(rect.height * dpr));

  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW;
    canvas.height = targetH;
  }

  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, rect.width, rect.height);

  // Compute object-contain letterbox mapping so boxes align accurately regardless of aspect ratio
  const scale = Math.min(rect.width / frameWidth, rect.height / frameHeight);
  const renderW = frameWidth * scale;
  const renderH = frameHeight * scale;
  const offsetX = (rect.width - renderW) * 0.5;
  const offsetY = (rect.height - renderH) * 0.5;

  for (const track of tracks) {
    const color = CATEGORY_COLORS[track.category] || '#94a3b8';
    const x1 = offsetX + track.bbox.x1 * scale;
    const y1 = offsetY + track.bbox.y1 * scale;
    const w = track.bbox.width * scale;
    const h = track.bbox.height * scale;

    // Subtle tinted box fill
    ctx.fillStyle = CATEGORY_BG[track.category] || 'rgba(148,163,184,0.14)';
    ctx.fillRect(x1, y1, w, h);

    // Crisp outer bounding box
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.2;
    ctx.strokeRect(x1, y1, w, h);

    // Corner accents
    const corner = Math.min(12, w * 0.25, h * 0.25);
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.moveTo(x1, y1 + corner);
    ctx.lineTo(x1, y1);
    ctx.lineTo(x1 + corner, y1);
    ctx.moveTo(x1 + w - corner, y1);
    ctx.lineTo(x1 + w, y1);
    ctx.lineTo(x1 + w, y1 + corner);
    ctx.moveTo(x1, y1 + h - corner);
    ctx.lineTo(x1, y1 + h);
    ctx.lineTo(x1 + corner, y1 + h);
    ctx.moveTo(x1 + w - corner, y1 + h);
    ctx.lineTo(x1 + w, y1 + h);
    ctx.lineTo(x1 + w, y1 + h - corner);
    ctx.stroke();

    // Label pill: "Person #001 — HUMAN · 92%"
    const confPct = Math.round(track.confidence * 100);
    const labelText = `${track.label} · ${confPct}%`;
    ctx.font = '600 12px Inter, ui-sans-serif, system-ui, sans-serif';
    const textW = ctx.measureText(labelText).width;
    const pillH = 22;
    const pillW = textW + 14;
    const pillX = Math.max(2, Math.min(x1, rect.width - pillW - 2));
    const pillY = y1 >= pillH + 4 ? y1 - pillH - 2 : y1 + 2;

    ctx.fillStyle = 'rgba(7, 11, 20, 0.88)';
    ctx.beginPath();
    ctx.roundRect(pillX, pillY, pillW, pillH, 5);
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.2;
    ctx.stroke();

    ctx.fillStyle = '#f8fafc';
    ctx.fillText(labelText, pillX + 7, pillY + 15);
  }
}
