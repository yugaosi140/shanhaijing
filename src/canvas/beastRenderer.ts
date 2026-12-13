import type {
  BeastMotif,
  BeastSkin,
  BeastTemplate,
  BeastVisualConfig,
  EvolutionStage,
  Rarity,
} from '../types/game';

export interface DrawBeastOptions {
  x: number;
  y: number;
  size: number;
  time: number;
  evolution: EvolutionStage;
  rarity: Rarity;
  facing: 1 | -1;
  state: 'idle' | 'attack' | 'hit' | 'ult' | 'ko';
  hpRatio?: number;
  templateId?: string;
  skin?: BeastSkin;
}

function resolveSkinVisual(
  visual: BeastVisualConfig,
  skin: BeastSkin = 'classic',
): BeastVisualConfig {
  if (skin === 'gilded') {
    return {
      motif: visual.motif,
      primaryColor: '#e8b948',
      secondaryColor: '#8f5f14',
      accentColor: '#fff1a6',
      auraColor: '#ffd466',
    };
  }
  if (skin === 'ink') {
    return {
      motif: visual.motif,
      primaryColor: '#dce2ea',
      secondaryColor: '#1a1d24',
      accentColor: '#e34234',
      auraColor: '#f4f7fb',
    };
  }
  return visual;
}

const RARITY_GLOW: Record<Rarity, string> = {
  R: '#8fa4b8',
  SR: '#5ec2a4',
  SSR: '#b975f5',
  UR: '#f2a93b',
  SP: '#f25244',
};

const INK_DARK = '#120c09';
const GOLD_RIM = '#ffe4a0';
const portraitCache = new Map<string, string>();

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace('#', '').trim();
  if (clean.length === 3) {
    const r = parseInt(clean[0] + clean[0], 16);
    const g = parseInt(clean[1] + clean[1], 16);
    const b = parseInt(clean[2] + clean[2], 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }
  if (clean.length === 6) {
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b)) {
      return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }
  }
  return `rgba(230, 194, 120, ${alpha})`;
}

function makeRichGradient(
  ctx: CanvasRenderingContext2D,
  r: number,
  visual: BeastVisualConfig,
  vertical = false,
): CanvasGradient {
  const grad = vertical
    ? ctx.createLinearGradient(0, -r * 0.9, 0, r * 0.9)
    : ctx.createLinearGradient(-r * 0.85, -r * 0.85, r * 0.85, r * 0.85);
  grad.addColorStop(0, visual.accentColor);
  grad.addColorStop(0.35, visual.primaryColor);
  grad.addColorStop(0.78, visual.secondaryColor);
  grad.addColorStop(1, '#1a120e');
  return grad;
}

function strokeInkAndGold(
  ctx: CanvasRenderingContext2D,
  lineWidth: number,
  withGoldRim = false,
): void {
  ctx.save();
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.strokeStyle = INK_DARK;
  ctx.lineWidth = lineWidth;
  ctx.stroke();
  if (withGoldRim) {
    ctx.strokeStyle = 'rgba(255, 228, 160, 0.42)';
    ctx.lineWidth = Math.max(0.7, lineWidth * 0.36);
    ctx.stroke();
  }
  ctx.restore();
}

function traceRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  rad: number,
): void {
  const r = Math.min(rad, Math.abs(w) * 0.5, Math.abs(h) * 0.5);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function drawEye(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  rx: number,
  ry: number,
  color: string,
  fierce = false,
  doublePupil = false,
): void {
  ctx.save();
  ctx.translate(x, y);
  if (fierce) ctx.rotate(-0.24);

  // Dark eyeliner brow frame
  ctx.fillStyle = INK_DARK;
  ctx.beginPath();
  ctx.ellipse(0, 0, rx * 1.25, ry * 1.28, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.shadowColor = color;
  ctx.shadowBlur = rx * 3.8;
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = '#fffce8';
  if (doublePupil) {
    ctx.beginPath();
    ctx.arc(-rx * 0.25, 0, rx * 0.26, 0, Math.PI * 2);
    ctx.arc(rx * 0.26, 0, rx * 0.26, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.beginPath();
    ctx.ellipse(rx * 0.14, -ry * 0.12, rx * 0.42, ry * 0.42, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawBaguaHalo(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  auraColor: string,
  stage: EvolutionStage,
): void {
  ctx.save();
  ctx.rotate(time * (stage >= 3 ? 0.52 : 0.28));
  const ringR = r * (stage >= 3 ? 1.22 : 1.1);

  const haloGrad = ctx.createRadialGradient(0, 0, ringR * 0.65, 0, 0, ringR * 1.24);
  haloGrad.addColorStop(0, 'rgba(255, 225, 156, 0)');
  haloGrad.addColorStop(0.65, hexToRgba(GOLD_RIM, stage >= 3 ? 0.28 : 0.14));
  haloGrad.addColorStop(1, hexToRgba(auraColor, 0));
  ctx.fillStyle = haloGrad;
  ctx.beginPath();
  ctx.arc(0, 0, ringR * 1.24, 0, Math.PI * 2);
  ctx.fill();

  ctx.strokeStyle = stage >= 3 ? 'rgba(255, 226, 154, 0.88)' : hexToRgba(auraColor, 0.5);
  ctx.lineWidth = Math.max(1.2, r * 0.032);
  ctx.beginPath();
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI) / 4 + Math.PI / 8;
    const px = Math.cos(a) * ringR;
    const py = Math.sin(a) * ringR;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.stroke();

  ctx.strokeStyle = hexToRgba(auraColor, 0.58);
  ctx.lineWidth = Math.max(1, r * 0.02);
  ctx.beginPath();
  ctx.arc(0, 0, ringR * 0.84, 0, Math.PI * 2);
  ctx.stroke();

  if (stage >= 3) {
    for (let i = 0; i < 8; i++) {
      ctx.save();
      ctx.rotate((i * Math.PI) / 4);
      for (let bar = 0; bar < 3; bar++) {
        const by = -ringR * 0.96 + bar * (r * 0.044);
        const isBroken = ((i >> bar) & 1) === 1;
        ctx.strokeStyle = 'rgba(255, 234, 178, 0.9)';
        ctx.lineWidth = Math.max(1.2, r * 0.025);
        if (isBroken) {
          ctx.beginPath();
          ctx.moveTo(-r * 0.09, by);
          ctx.lineTo(-r * 0.02, by);
          ctx.moveTo(r * 0.02, by);
          ctx.lineTo(r * 0.09, by);
          ctx.stroke();
        } else {
          ctx.beginPath();
          ctx.moveTo(-r * 0.09, by);
          ctx.lineTo(r * 0.09, by);
          ctx.stroke();
        }
      }
      ctx.restore();
    }
  }
  ctx.restore();
}

function drawOrbitingFlames(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  visual: BeastVisualConfig,
): void {
  const count = 4;
  for (let i = 0; i < count; i++) {
    const angle = time * 1.9 + (i * Math.PI * 2) / count;
    const ox = Math.cos(angle) * r * 1.08;
    const oy = Math.sin(angle) * r * 0.58 - r * 0.08;
    const flicker = 1 + Math.sin(time * 9 + i * 2.1) * 0.18;
    const fr = r * 0.135 * flicker;

    ctx.save();
    ctx.translate(ox, oy);
    const flameGrad = ctx.createRadialGradient(0, 0, 0, 0, -fr * 0.2, fr * 1.55);
    flameGrad.addColorStop(0, '#fffce3');
    flameGrad.addColorStop(0.38, visual.accentColor);
    flameGrad.addColorStop(0.75, hexToRgba(visual.primaryColor, 0.45));
    flameGrad.addColorStop(1, hexToRgba(visual.auraColor, 0));
    ctx.fillStyle = flameGrad;
    ctx.beginPath();
    ctx.moveTo(0, -fr * 1.55);
    ctx.quadraticCurveTo(fr * 0.92, -fr * 0.2, 0, fr * 0.85);
    ctx.quadraticCurveTo(-fr * 0.92, -fr * 0.2, 0, -fr * 1.55);
    ctx.fill();
    ctx.restore();
  }
}

function drawEvolutionCrest(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  r: number,
  color: string,
): void {
  ctx.save();
  ctx.translate(x, y);
  ctx.shadowColor = color;
  ctx.shadowBlur = r * 0.32;
  ctx.fillStyle = '#fff6d8';
  ctx.beginPath();
  ctx.moveTo(0, -r * 0.14);
  ctx.lineTo(r * 0.072, 0);
  ctx.lineTo(0, r * 0.14);
  ctx.lineTo(-r * 0.072, 0);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = color;
  ctx.lineWidth = Math.max(1, r * 0.022);
  ctx.stroke();
  ctx.restore();
}

function drawCloudSwirl(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  color: string,
): void {
  ctx.save();
  ctx.translate(x, y);
  const g = ctx.createLinearGradient(-w * 0.5, 0, w * 0.5, 0);
  g.addColorStop(0, hexToRgba(color, 0.06));
  g.addColorStop(0.5, hexToRgba(color, 0.32));
  g.addColorStop(1, hexToRgba(GOLD_RIM, 0.14));
  ctx.fillStyle = g;
  ctx.strokeStyle = 'rgba(255, 236, 188, 0.45)';
  ctx.lineWidth = Math.max(1, w * 0.032);
  ctx.beginPath();
  ctx.moveTo(-w * 0.52, w * 0.02);
  ctx.bezierCurveTo(-w * 0.42, -w * 0.22, -w * 0.14, -w * 0.18, -w * 0.04, -w * 0.08);
  ctx.bezierCurveTo(w * 0.1, -w * 0.28, w * 0.36, -w * 0.14, w * 0.48, w * 0.02);
  ctx.bezierCurveTo(w * 0.34, w * 0.18, -w * 0.24, w * 0.16, -w * 0.52, w * 0.02);
  ctx.fill();
  ctx.stroke();
  ctx.restore();
}

function drawFeatheredWing(
  ctx: CanvasRenderingContext2D,
  originX: number,
  originY: number,
  span: number,
  dir: number,
  flap: number,
  primary: string,
  accent: string,
  strokeW: number,
): void {
  ctx.save();
  ctx.translate(originX, originY);
  ctx.scale(dir, 1);
  for (let layer = 0; layer < 2; layer++) {
    const s = layer === 0 ? 1 : 0.72;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(
      span * 0.35 * s,
      -span * 0.68 * s + flap,
      span * 0.85 * s,
      -span * 0.54 * s + flap,
      span * 1.04 * s,
      -span * 0.15 * s + flap,
    );
    ctx.quadraticCurveTo(span * 0.66 * s, span * 0.08 * s, span * 0.82 * s, span * 0.26 * s);
    ctx.quadraticCurveTo(span * 0.42 * s, span * 0.16 * s, 0, span * 0.12 * s);
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, -span * 0.5, span, span * 0.2);
    grad.addColorStop(0, layer === 0 ? primary : accent);
    grad.addColorStop(1, layer === 0 ? accent : GOLD_RIM);
    ctx.fillStyle = grad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.78, layer === 1);
  }
  ctx.restore();
}

function drawDragonMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const wave = Math.sin(time * 3.1) * r * 0.055;
  const isZhulong = templateId === 'zhulong';
  const isYinglong = templateId === 'yinglong';

  // Yinglong or evo >= 2: sweeping celestial feathered/lightning wings
  if (isYinglong || evo >= 2) {
    drawFeatheredWing(
      ctx,
      -r * 0.12,
      -r * 0.14,
      r * (0.85 + evo * 0.08),
      -1,
      wave,
      visual.secondaryColor,
      visual.accentColor,
      strokeW,
    );
  }

  // Zhulong cosmic sun-moon wheel behind head (太阳烛照·太阴幽荧)
  if (isZhulong) {
    ctx.save();
    ctx.translate(r * 0.14, -r * 0.24);
    const sunGrad = ctx.createRadialGradient(-r * 0.24, -r * 0.06, 0, -r * 0.24, -r * 0.06, r * 0.42);
    sunGrad.addColorStop(0, '#fff9d6');
    sunGrad.addColorStop(0.45, '#ff7b36');
    sunGrad.addColorStop(1, 'rgba(255,90,30,0)');
    ctx.fillStyle = sunGrad;
    ctx.beginPath();
    ctx.arc(-r * 0.24, -r * 0.06, r * 0.42, 0, Math.PI * 2);
    ctx.fill();

    // Solar & lunar dual arc halo
    ctx.strokeStyle = 'rgba(255, 224, 150, 0.82)';
    ctx.lineWidth = strokeW * 0.85;
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.52, -Math.PI * 0.75, Math.PI * 0.25);
    ctx.stroke();

    ctx.strokeStyle = 'rgba(130, 215, 255, 0.78)';
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.44, Math.PI * 0.25, Math.PI * 1.25);
    ctx.stroke();
    ctx.restore();
  }

  // Sinuous S-curved serpentine dragon body (tapered ribbon, not capsule)
  ctx.beginPath();
  ctx.moveTo(-r * 0.88, r * 0.42 + wave);
  ctx.bezierCurveTo(-r * 0.72, r * 0.62, -r * 0.3, r * 0.56, -r * 0.12, r * 0.28);
  ctx.bezierCurveTo(r * 0.06, 0, -r * 0.48, -r * 0.12, -r * 0.34, -r * 0.44);
  ctx.bezierCurveTo(-r * 0.24, -r * 0.66, r * 0.08, -r * 0.58, r * 0.24, -r * 0.38);
  ctx.lineTo(r * 0.18, -r * 0.2);
  ctx.bezierCurveTo(r * 0.04, -r * 0.36, -r * 0.16, -r * 0.42, -r * 0.18, -r * 0.32);
  ctx.bezierCurveTo(-r * 0.2, -r * 0.16, r * 0.3, -r * 0.02, r * 0.14, r * 0.32);
  ctx.bezierCurveTo(-r * 0.04, r * 0.68, -r * 0.62, r * 0.74, -r * 0.88, r * 0.42 + wave);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, evo >= 1);

  // Belly golden-ivory scale bands along the serpentine curve
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.58);
  ctx.lineWidth = strokeW * 0.55;
  const scalePts = [
    [-0.64, 0.5],
    [-0.44, 0.53],
    [-0.22, 0.44],
    [-0.02, 0.24],
    [-0.12, -0.06],
    [-0.24, -0.34],
  ];
  for (const [bx, by] of scalePts) {
    ctx.beginPath();
    ctx.arc(r * bx, r * by, r * 0.075, -0.6, 1.5);
    ctx.stroke();
  }

  // Dorsal spine/flame fins along the upper back
  const spinePts = [
    [-0.68, 0.44],
    [-0.46, 0.36],
    [-0.22, 0.14],
    [-0.36, -0.2],
    [-0.3, -0.46],
    [-0.1, -0.58],
  ];
  for (let i = 0; i < spinePts.length; i++) {
    const [sx, sy] = spinePts[i];
    const finH = isZhulong ? r * (0.16 + evo * 0.025) : r * (0.12 + evo * 0.02);
    ctx.beginPath();
    ctx.moveTo(r * sx - r * 0.04, r * sy);
    ctx.lineTo(r * sx - r * 0.03, r * sy - finH);
    ctx.lineTo(r * sx + r * 0.06, r * sy + r * 0.02);
    ctx.closePath();
    ctx.fillStyle = isZhulong && i % 2 === 0 ? '#ffcf56' : visual.accentColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.5);
  }

  // Four-clawed dragon forelimb
  ctx.strokeStyle = visual.primaryColor;
  ctx.lineWidth = strokeW * 1.4;
  ctx.beginPath();
  ctx.moveTo(r * 0.02, -r * 0.02);
  ctx.quadraticCurveTo(r * 0.24, r * 0.08, r * 0.3, r * 0.24);
  ctx.stroke();
  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 0.65;
  for (const cx of [-0.04, 0, 0.05]) {
    ctx.beginPath();
    ctx.moveTo(r * 0.3, r * 0.24);
    ctx.lineTo(r * (0.36 + cx), r * 0.32);
    ctx.stroke();
  }

  // Branching deer-antler dragon horns
  const hornScale = 0.8 + evo * 0.15;
  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 1.15;
  ctx.beginPath();
  ctx.moveTo(r * 0.04, -r * 0.46);
  ctx.quadraticCurveTo(-r * 0.14, -r * 0.84 * hornScale, -r * 0.34, -r * 0.9 * hornScale);
  ctx.moveTo(-r * 0.12, -r * 0.72 * hornScale);
  ctx.lineTo(-r * 0.06, -r * 0.92 * hornScale);
  ctx.moveTo(r * 0.18, -r * 0.46);
  ctx.quadraticCurveTo(r * 0.1, -r * 0.82 * hornScale, -r * 0.06, -r * 0.94 * hornScale);
  ctx.stroke();

  // Sculpted dragon head with brow ridge & snout
  ctx.beginPath();
  ctx.moveTo(-r * 0.02, -r * 0.46);
  ctx.lineTo(r * 0.26, -r * 0.56);
  ctx.lineTo(r * 0.56, -r * 0.38);
  ctx.quadraticCurveTo(r * 0.62, -r * 0.24, r * 0.42, -r * 0.18);
  ctx.lineTo(r * 0.16, -r * 0.2);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Flowing dragon whiskers
  ctx.strokeStyle = visual.accentColor;
  ctx.lineWidth = strokeW * 0.65;
  ctx.beginPath();
  ctx.moveTo(r * 0.5, -r * 0.32);
  ctx.bezierCurveTo(r * 0.78, -r * 0.46 + wave, r * 0.88, -r * 0.14 - wave, r * 0.72, -r * 0.02);
  ctx.moveTo(r * 0.44, -r * 0.22);
  ctx.bezierCurveTo(r * 0.72, -r * 0.04 - wave, r * 0.78, r * 0.2 + wave, r * 0.58, r * 0.26);
  ctx.stroke();

  // Dragon pearl (龙珠) floating before claws
  const pearlR = r * 0.095;
  const px = r * 0.54;
  const py = r * 0.05 + wave * 0.5;
  const pearlGrad = ctx.createRadialGradient(px - pearlR * 0.25, py - pearlR * 0.25, 0, px, py, pearlR * 1.4);
  pearlGrad.addColorStop(0, '#ffffff');
  pearlGrad.addColorStop(0.45, isZhulong ? '#ffcf56' : visual.accentColor);
  pearlGrad.addColorStop(1, hexToRgba(visual.auraColor, 0));
  ctx.fillStyle = pearlGrad;
  ctx.beginPath();
  ctx.arc(px, py, pearlR * 1.4, 0, Math.PI * 2);
  ctx.fill();

  drawEye(
    ctx,
    r * 0.28,
    -r * 0.39,
    r * 0.068,
    r * 0.044,
    isZhulong ? '#fff280' : visual.accentColor,
    state === 'attack' || state === 'ult',
    isZhulong,
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.15, -r * 0.48, r, visual.accentColor);
}

function drawFoxMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const isJiuweihu = templateId === 'jiuweihu';
  const tailCount = isJiuweihu
    ? evo === 0
      ? 3
      : evo === 1
        ? 5
        : evo === 2
          ? 7
          : 9
    : evo === 0
      ? 2
      : evo === 1
        ? 3
        : evo === 2
          ? 6
          : 9;

  // Radiant fanning nine-tails with layered flame tips
  for (let i = 0; i < tailCount; i++) {
    const norm = i / (tailCount - 1) - 0.5;
    const sway = Math.sin(time * 2.8 + i * 0.65) * 0.085;
    ctx.save();
    ctx.translate(-r * 0.16, r * 0.24);
    ctx.rotate(norm * 1.75 - 0.62 + sway);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(-r * 0.34, -r * 0.4, -r * 0.78, -r * 0.28, -r * 1.0, -r * 0.05);
    ctx.bezierCurveTo(-r * 0.78, r * 0.26, -r * 0.32, r * 0.22, 0, r * 0.08);
    ctx.closePath();
    const tailGrad = ctx.createLinearGradient(0, 0, -r * 1.0, 0);
    tailGrad.addColorStop(0, visual.secondaryColor);
    tailGrad.addColorStop(0.5, visual.primaryColor);
    tailGrad.addColorStop(0.82, visual.accentColor);
    tailGrad.addColorStop(1, '#fff9e8');
    ctx.fillStyle = tailGrad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.68, true);

    // Subtle flame-tip glow at tail end
    ctx.fillStyle = hexToRgba(visual.accentColor, 0.55);
    ctx.beginPath();
    ctx.arc(-r * 0.96, -r * 0.04, r * 0.06, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  // Graceful arched vulpine predator silhouette
  ctx.beginPath();
  ctx.moveTo(-r * 0.34, r * 0.34);
  ctx.bezierCurveTo(-r * 0.3, -r * 0.08, r * 0.14, -r * 0.16, r * 0.3, r * 0.08);
  ctx.bezierCurveTo(r * 0.36, r * 0.34, r * 0.08, r * 0.46, -r * 0.34, r * 0.34);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Slender forepaws
  ctx.strokeStyle = visual.primaryColor;
  ctx.lineWidth = strokeW * 1.35;
  ctx.beginPath();
  ctx.moveTo(r * 0.14, r * 0.26);
  ctx.lineTo(r * 0.22, r * 0.48);
  ctx.moveTo(r * 0.02, r * 0.28);
  ctx.lineTo(r * 0.08, r * 0.5);
  ctx.stroke();

  // Silky white-gold chest ruff
  ctx.beginPath();
  ctx.moveTo(r * 0.06, -r * 0.08);
  ctx.quadraticCurveTo(r * 0.38, r * 0.08, r * 0.16, r * 0.36);
  ctx.quadraticCurveTo(-r * 0.04, r * 0.22, r * 0.06, -r * 0.08);
  ctx.fillStyle = '#fff5e2';
  ctx.fill();

  // Tall pointed fox ears with inner crimson/gold tuft
  for (const offset of [-0.14, 0.1]) {
    ctx.beginPath();
    ctx.moveTo(r * (0.02 + offset), -r * 0.26);
    ctx.lineTo(r * (-0.04 + offset * 1.4), -r * 0.72);
    ctx.lineTo(r * (0.22 + offset), -r * 0.3);
    ctx.closePath();
    ctx.fillStyle = visual.primaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.8, true);
  }

  // Sculpted sleek fox head
  ctx.beginPath();
  ctx.moveTo(-r * 0.06, -r * 0.26);
  ctx.quadraticCurveTo(r * 0.2, -r * 0.44, r * 0.5, -r * 0.14);
  ctx.quadraticCurveTo(r * 0.24, r * 0.04, -r * 0.02, -r * 0.08);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Floating spirit orb (狐火珠)
  const orbY = -r * 0.04 + Math.sin(time * 3.8) * r * 0.05;
  const orbGrad = ctx.createRadialGradient(r * 0.56, orbY, 0, r * 0.56, orbY, r * 0.16);
  orbGrad.addColorStop(0, '#ffffff');
  orbGrad.addColorStop(0.45, visual.accentColor);
  orbGrad.addColorStop(1, hexToRgba(visual.auraColor, 0));
  ctx.fillStyle = orbGrad;
  ctx.beginPath();
  ctx.arc(r * 0.56, orbY, r * 0.16, 0, Math.PI * 2);
  ctx.fill();

  drawEye(
    ctx,
    r * 0.22,
    -r * 0.22,
    r * 0.06,
    r * 0.038,
    visual.accentColor,
    state === 'attack' || state === 'ult',
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.14, -r * 0.32, r, visual.accentColor);
}

function drawWhaleMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
): void {
  const strokeW = Math.max(1.4, r * 0.035);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const flap = Math.sin(time * 2.5) * r * 0.095;

  // Surging abyssal tidal wave beneath the Kunpeng
  drawCloudSwirl(ctx, -r * 0.2, r * 0.44, r * 0.88, visual.accentColor);
  drawCloudSwirl(ctx, r * 0.25, r * 0.42, r * 0.68, visual.auraColor);

  // Sweeping Kunpeng cloud-wings (present at all stages, grander at evo 1..3)
  const span = r * (0.66 + evo * 0.12);
  drawFeatheredWing(
    ctx,
    -r * 0.08,
    -r * 0.16,
    span,
    -1,
    flap,
    visual.primaryColor,
    visual.accentColor,
    strokeW,
  );
  if (evo >= 1) {
    drawFeatheredWing(
      ctx,
      r * 0.1,
      -r * 0.18,
      span * 0.86,
      1,
      flap * 0.82,
      visual.secondaryColor,
      GOLD_RIM,
      strokeW,
    );
  }

  // Sweeping crescent leviathan tail fluke
  ctx.beginPath();
  ctx.moveTo(-r * 0.42, r * 0.08);
  ctx.bezierCurveTo(-r * 0.72, -r * 0.22, -r * 0.94, -r * 0.42 + flap * 0.35, -r * 0.96, -r * 0.2);
  ctx.quadraticCurveTo(-r * 0.72, r * 0.04, -r * 0.92, r * 0.34);
  ctx.quadraticCurveTo(-r * 0.64, r * 0.24, -r * 0.42, r * 0.16);
  ctx.closePath();
  ctx.fillStyle = visual.secondaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Arched Kun-whale leviathan body (dynamic crest + tapered tail)
  ctx.beginPath();
  ctx.moveTo(-r * 0.52, r * 0.12);
  ctx.bezierCurveTo(-r * 0.42, -r * 0.46, r * 0.22, -r * 0.58, r * 0.66, -r * 0.12);
  ctx.quadraticCurveTo(r * 0.74, r * 0.06, r * 0.56, r * 0.22);
  ctx.bezierCurveTo(r * 0.24, r * 0.36, -r * 0.24, r * 0.3, -r * 0.52, r * 0.12);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Jade & gold dorsal crest fin
  ctx.beginPath();
  ctx.moveTo(-r * 0.16, -r * 0.32);
  ctx.quadraticCurveTo(-r * 0.26, -r * (0.56 + evo * 0.04), -r * 0.44, -r * 0.46);
  ctx.quadraticCurveTo(-r * 0.28, -r * 0.24, -r * 0.04, -r * 0.28);
  ctx.closePath();
  ctx.fillStyle = visual.accentColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.75, true);

  // Connected dorsal constellation stars (北斗星纹)
  const stars: [number, number][] = [
    [-0.24, -0.14],
    [-0.08, -0.22],
    [0.1, -0.24],
    [0.24, -0.16],
    [0.14, -0.06],
  ];
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.55);
  ctx.lineWidth = strokeW * 0.55;
  ctx.beginPath();
  stars.forEach(([sx, sy], idx) => {
    if (idx === 0) ctx.moveTo(r * sx, r * sy);
    else ctx.lineTo(r * sx, r * sy);
  });
  ctx.stroke();

  ctx.fillStyle = '#fff6cc';
  for (const [sx, sy] of stars) {
    ctx.beginPath();
    ctx.arc(r * sx, r * sy, r * 0.028, 0, Math.PI * 2);
    ctx.fill();
  }

  // Luminous golden-ivory belly grooves
  ctx.strokeStyle = 'rgba(255, 232, 178, 0.56)';
  ctx.lineWidth = strokeW * 0.58;
  for (let i = 0; i < 4; i++) {
    ctx.beginPath();
    ctx.moveTo(r * (-0.04 + i * 0.12), r * 0.18);
    ctx.quadraticCurveTo(r * (0.22 + i * 0.09), r * 0.27, r * (0.48 + i * 0.03), r * 0.12);
    ctx.stroke();
  }

  // Sweeping pectoral cloud-fin
  ctx.beginPath();
  ctx.moveTo(r * 0.08, r * 0.08);
  ctx.bezierCurveTo(-r * 0.04, r * 0.44 + flap, -r * 0.34, r * 0.62 + flap, -r * 0.54, r * 0.46 + flap);
  ctx.quadraticCurveTo(-r * 0.14, r * 0.24, r * 0.22, r * 0.14);
  ctx.closePath();
  ctx.fillStyle = visual.accentColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.82, true);

  drawEye(
    ctx,
    r * 0.44,
    -r * 0.06,
    r * 0.058,
    r * 0.045,
    '#fff6ce',
    state === 'attack' || state === 'ult',
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.28, -r * 0.24, r, GOLD_RIM);
}

function drawBirdMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const flap = Math.sin(time * 4.2) * r * 0.11;
  const isChongming = templateId === 'chongmingniao';
  const isBifang = templateId === 'bifang';
  const isJingwei = templateId === 'jingwei';

  // Long flowing tail ribbons with phoenix eye-feathers
  const tailCount = 3 + evo;
  for (let i = 0; i < tailCount; i++) {
    const off = (i - (tailCount - 1) / 2) * r * 0.13;
    ctx.beginPath();
    ctx.moveTo(-r * 0.12, r * 0.14);
    ctx.bezierCurveTo(
      -r * 0.52,
      r * 0.34 + off,
      -r * 0.74,
      -r * 0.14 + off + flap * 0.4,
      -r * 0.96,
      r * 0.2 + off,
    );
    ctx.strokeStyle = i % 2 === 0 ? visual.accentColor : visual.primaryColor;
    ctx.lineWidth = strokeW * 1.4;
    ctx.stroke();

    ctx.fillStyle = GOLD_RIM;
    ctx.beginPath();
    ctx.arc(-r * 0.96, r * 0.2 + off, r * 0.055, 0, Math.PI * 2);
    ctx.fill();
  }

  // Spread feathered wings (multi-layered Gongbi plumes)
  const span = r * (0.76 + evo * 0.08);
  drawFeatheredWing(ctx, -r * 0.04, -r * 0.06, span, -1, flap, visual.secondaryColor, visual.accentColor, strokeW);
  drawFeatheredWing(ctx, r * 0.06, -r * 0.06, span, 1, flap, visual.primaryColor, visual.accentColor, strokeW);

  // Bird body
  ctx.beginPath();
  ctx.ellipse(0, r * 0.05, r * 0.23, r * 0.29, 0.2, 0, Math.PI * 2);
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Bifang iconic single crane leg
  if (isBifang) {
    ctx.strokeStyle = GOLD_RIM;
    ctx.lineWidth = strokeW * 1.1;
    ctx.beginPath();
    ctx.moveTo(0, r * 0.3);
    ctx.lineTo(-r * 0.04, r * 0.6);
    ctx.moveTo(-r * 0.04, r * 0.6);
    ctx.lineTo(r * 0.08, r * 0.64);
    ctx.stroke();
  }

  // Crown plumage
  ctx.strokeStyle = visual.accentColor;
  ctx.lineWidth = strokeW * 1.15;
  ctx.beginPath();
  ctx.moveTo(r * 0.08, -r * 0.34);
  ctx.quadraticCurveTo(-r * 0.14, -r * 0.74, -r * 0.36, -r * 0.64);
  ctx.moveTo(r * 0.14, -r * 0.32);
  ctx.quadraticCurveTo(0, -r * 0.7, -r * 0.18, -r * 0.8);
  ctx.stroke();

  // Head & hooked beak
  ctx.beginPath();
  ctx.arc(r * 0.14, -r * 0.28, r * 0.155, 0, Math.PI * 2);
  ctx.fillStyle = visual.primaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  ctx.beginPath();
  ctx.moveTo(r * 0.26, -r * 0.32);
  ctx.lineTo(r * 0.5, -r * 0.24);
  ctx.lineTo(r * 0.26, -r * 0.18);
  ctx.closePath();
  ctx.fillStyle = GOLD_RIM;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.65);

  // Jingwei jade pebble in beak
  if (isJingwei) {
    ctx.fillStyle = '#7bf5d4';
    ctx.beginPath();
    ctx.arc(r * 0.5, -r * 0.22, r * 0.055, 0, Math.PI * 2);
    ctx.fill();
  }

  drawEye(
    ctx,
    r * 0.2,
    -r * 0.3,
    r * 0.054,
    r * 0.04,
    '#fff8dd',
    state === 'attack' || state === 'ult',
    isChongming,
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.12, -r * 0.4, r, visual.accentColor);
}

function drawTigerMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const tailWag = Math.sin(time * 3.4) * r * 0.09;
  const isQiongqi = templateId === 'qiongqi';
  const isLuwu = templateId === 'luwu';

  // Qiongqi demon wings or evo >= 2 war-tiger aura wings
  if (isQiongqi || evo >= 2) {
    drawFeatheredWing(
      ctx,
      -r * 0.08,
      -r * 0.16,
      r * (0.72 + evo * 0.07),
      -1,
      tailWag * 0.5,
      visual.secondaryColor,
      visual.accentColor,
      strokeW,
    );
  }

  // Luwu nine-tails or muscular striped whipping tiger tail
  const tails = isLuwu ? 3 + evo * 2 : 1;
  for (let i = 0; i < tails; i++) {
    const spread = tails === 1 ? 0 : (i / (tails - 1) - 0.5) * 0.95;
    ctx.save();
    ctx.translate(-r * 0.42, r * 0.16);
    ctx.rotate(spread);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(-r * 0.42, -r * 0.04, -r * 0.52, -r * 0.54 + tailWag, -r * 0.28, -r * 0.64 + tailWag);
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * (tails > 1 ? 1.8 : 2.6);
    ctx.stroke();
    ctx.strokeStyle = i % 2 === 0 ? visual.primaryColor : visual.accentColor;
    ctx.lineWidth = strokeW * (tails > 1 ? 1.2 : 1.85);
    ctx.stroke();
    ctx.restore();
  }

  // Dynamic rear haunch & stride leg
  ctx.strokeStyle = visual.secondaryColor;
  ctx.lineWidth = strokeW * 2.1;
  ctx.beginPath();
  ctx.moveTo(-r * 0.32, r * 0.2);
  ctx.lineTo(-r * 0.48, r * 0.48);
  ctx.stroke();

  // Arched muscular crouched predator torso
  ctx.beginPath();
  ctx.moveTo(-r * 0.5, r * 0.18);
  ctx.bezierCurveTo(-r * 0.38, -r * 0.24, r * 0.14, -r * 0.26, r * 0.34, -r * 0.04);
  ctx.bezierCurveTo(r * 0.42, r * 0.18, r * 0.22, r * 0.32, -r * 0.18, r * 0.28);
  ctx.quadraticCurveTo(-r * 0.38, r * 0.3, -r * 0.5, r * 0.18);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Muscular angled forelegs & glowing golden claws
  ctx.strokeStyle = visual.primaryColor;
  ctx.lineWidth = strokeW * 2.2;
  ctx.beginPath();
  ctx.moveTo(r * 0.18, r * 0.12);
  ctx.lineTo(r * 0.3, r * 0.34);
  ctx.lineTo(r * 0.38, r * 0.48);
  ctx.moveTo(r * 0.04, r * 0.16);
  ctx.lineTo(r * 0.1, r * 0.38);
  ctx.lineTo(r * 0.16, r * 0.5);
  ctx.stroke();

  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 0.72;
  for (const px of [0.38, 0.16]) {
    for (let c = 0; c < 3; c++) {
      ctx.beginPath();
      ctx.moveTo(r * (px + c * 0.03), r * 0.48);
      ctx.lineTo(r * (px + 0.05 + c * 0.03), r * 0.55);
      ctx.stroke();
    }
  }

  // Fierce sculpted tiger head, mane cheek-ruff & snarling jaw
  ctx.beginPath();
  ctx.moveTo(r * 0.04, -r * 0.28);
  ctx.lineTo(r * 0.28, -r * 0.44);
  ctx.lineTo(r * 0.54, -r * 0.24);
  ctx.lineTo(r * 0.58, -r * 0.06);
  ctx.lineTo(r * 0.42, r * 0.08);
  ctx.lineTo(r * 0.08, 0);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // White fangs in snarling jaw
  ctx.fillStyle = '#fff5dc';
  ctx.beginPath();
  ctx.moveTo(r * 0.46, -r * 0.05);
  ctx.lineTo(r * 0.5, r * 0.04);
  ctx.lineTo(r * 0.54, -r * 0.05);
  ctx.fill();

  // Pointed tiger ears
  for (const ex of [0.1, 0.3]) {
    ctx.beginPath();
    ctx.moveTo(r * ex, -r * 0.36);
    ctx.lineTo(r * (ex - 0.05), -r * 0.56);
    ctx.lineTo(r * (ex + 0.1), -r * 0.36);
    ctx.closePath();
    ctx.fillStyle = visual.secondaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.75, true);
  }

  // Bold ink tiger stripes across body & fierce brow + 王 mark
  ctx.strokeStyle = INK_DARK;
  ctx.lineWidth = strokeW * 0.95;
  for (let i = 0; i < 4; i++) {
    const sx = -r * 0.32 + i * r * 0.14;
    ctx.beginPath();
    ctx.moveTo(sx, -r * 0.1);
    ctx.quadraticCurveTo(sx + r * 0.04, r * 0.06, sx - r * 0.02, r * 0.22);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.moveTo(r * 0.24, -r * 0.35);
  ctx.lineTo(r * 0.36, -r * 0.35);
  ctx.moveTo(r * 0.3, -r * 0.37);
  ctx.lineTo(r * 0.3, -r * 0.25);
  ctx.stroke();

  drawEye(
    ctx,
    r * 0.38,
    -r * 0.2,
    r * 0.064,
    r * 0.04,
    visual.accentColor,
    state === 'attack' || state === 'ult',
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.3, -r * 0.4, r, visual.accentColor);
}

function drawTurtleMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const sway = Math.sin(time * 2.6) * r * 0.06;

  // Coiling Xuanwu spirit serpent rising behind shell
  ctx.beginPath();
  ctx.moveTo(-r * 0.34, r * 0.22);
  ctx.bezierCurveTo(-r * 0.76, -r * 0.04, -r * 0.7, -r * 0.62 + sway, -r * 0.32, -r * 0.66 + sway);
  ctx.strokeStyle = visual.accentColor;
  ctx.lineWidth = strokeW * (2.5 + evo * 0.35);
  ctx.stroke();
  ctx.strokeStyle = INK_DARK;
  ctx.lineWidth = strokeW * 0.7;
  ctx.stroke();

  drawEye(ctx, -r * 0.3, -r * 0.66 + sway, r * 0.045, r * 0.036, '#ffe699', true);

  // Domed armored carapace
  ctx.beginPath();
  ctx.arc(0, r * 0.14, r * 0.5, Math.PI, 0);
  ctx.quadraticCurveTo(r * 0.5, r * 0.34, 0, r * 0.36);
  ctx.quadraticCurveTo(-r * 0.5, r * 0.34, -r * 0.5, r * 0.14);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Hexagonal Bagua shell rune etchings
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.78);
  ctx.lineWidth = strokeW * 0.68;
  ctx.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI) / 3;
    const px = Math.cos(a) * r * 0.2;
    const py = -r * 0.02 + Math.sin(a) * r * 0.15;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.stroke();

  for (const lx of [-r * 0.32, r * 0.18]) {
    traceRoundedRect(ctx, lx, r * 0.28, r * 0.18, r * 0.22, r * 0.05);
    ctx.fillStyle = visual.secondaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.8);
  }

  ctx.beginPath();
  ctx.ellipse(r * 0.54, r * 0.08, r * 0.21, r * 0.15, -0.15, 0, Math.PI * 2);
  ctx.fillStyle = visual.primaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  drawEye(
    ctx,
    r * 0.6,
    r * 0.04,
    r * 0.054,
    r * 0.042,
    visual.accentColor,
    state === 'attack' || state === 'ult',
  );
  if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.04, r, visual.accentColor);
}

function drawFiendMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const pulse = Math.sin(time * 3.8) * r * 0.04;
  const isHundun = templateId === 'hundun';
  const isDijiang = templateId === 'dijiang';
  const isTaowu = templateId === 'taowu';

  // Hundun & Dijiang: iconic 6-winged primordial chaos orb!
  if (isHundun || isDijiang) {
    const flap = Math.sin(time * 3.6) * r * 0.08;
    for (let i = 0; i < 3; i++) {
      const yOff = (i - 1) * r * 0.22;
      drawFeatheredWing(ctx, -r * 0.18, yOff, r * (0.72 - i * 0.08), -1, flap, visual.secondaryColor, visual.accentColor, strokeW);
      drawFeatheredWing(ctx, r * 0.18, yOff, r * (0.72 - i * 0.08), 1, flap, visual.primaryColor, GOLD_RIM, strokeW);
    }

    // Spherical cinnabar/chaos body without normal eyes (面目浑沌)
    ctx.beginPath();
    ctx.arc(0, 0, r * (0.4 + evo * 0.03), 0, Math.PI * 2);
    ctx.fillStyle = bodyGrad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true);

    // Swirling chaos vortex sigil in center
    ctx.save();
    ctx.rotate(time * 1.4);
    ctx.strokeStyle = isDijiang ? GOLD_RIM : visual.accentColor;
    ctx.lineWidth = strokeW * 0.9;
    ctx.beginPath();
    for (let a = 0; a < Math.PI * 3.2; a += 0.25) {
      const rad = (a / (Math.PI * 3.2)) * r * 0.28;
      const sx = Math.cos(a) * rad;
      const sy = Math.sin(a) * rad;
      if (a === 0) ctx.moveTo(sx, sy);
      else ctx.lineTo(sx, sy);
    }
    ctx.stroke();
    ctx.restore();

    if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.28, r, visual.accentColor);
    return;
  }

  // Taotie / Taowu: swirling void aura + intricate bronze Taotie mask silhouette (no boxy triangle)
  ctx.save();
  ctx.rotate(time * 0.6);
  ctx.strokeStyle = hexToRgba(visual.accentColor, 0.42);
  ctx.lineWidth = strokeW * 0.85;
  ctx.beginPath();
  ctx.arc(0, 0, r * (0.64 + evo * 0.04) + pulse * 0.5, 0, Math.PI * 1.45);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(0, 0, r * (0.52 + evo * 0.03), Math.PI, Math.PI * 2.4);
  ctx.stroke();
  ctx.restore();

  // Flowing dark flame mane / bronze shoulder spikes
  for (const dir of [-1, 1]) {
    ctx.beginPath();
    ctx.moveTo(dir * r * 0.22, -r * 0.12);
    ctx.bezierCurveTo(
      dir * r * 0.68,
      -r * 0.42 + pulse,
      dir * r * 0.78,
      r * 0.08,
      dir * r * 0.42,
      r * 0.32,
    );
    ctx.closePath();
    ctx.fillStyle = visual.secondaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.8, true);
  }

  // Sculpted bronze Taotie mask torso & jaw
  ctx.beginPath();
  ctx.moveTo(-r * 0.44, -r * 0.2);
  ctx.bezierCurveTo(-r * 0.22, -r * 0.48, r * 0.22, -r * 0.48, r * 0.44, -r * 0.2);
  ctx.bezierCurveTo(r * 0.52, r * 0.2, r * 0.28, r * 0.48, 0, r * 0.5);
  ctx.bezierCurveTo(-r * 0.28, r * 0.48, -r * 0.52, r * 0.2, -r * 0.44, -r * 0.2);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Bronze cloud-scroll engravings (云雷纹) on mask cheeks
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.55);
  ctx.lineWidth = strokeW * 0.55;
  for (const dir of [-1, 1]) {
    ctx.beginPath();
    ctx.arc(dir * r * 0.28, r * 0.08, r * 0.1, 0, Math.PI * 1.6);
    ctx.stroke();
  }

  // Curved bronze Taotie ram horns / Taowu boar tusks
  for (const dir of [-1, 1]) {
    ctx.beginPath();
    ctx.moveTo(dir * r * 0.16, -r * 0.34);
    ctx.bezierCurveTo(
      dir * r * 0.62,
      -r * 0.86,
      dir * r * 0.88,
      -r * 0.42,
      dir * r * 0.58,
      -r * 0.14,
    );
    ctx.strokeStyle = GOLD_RIM;
    ctx.lineWidth = strokeW * (1.85 + evo * 0.25);
    ctx.stroke();
    strokeInkAndGold(ctx, strokeW * 0.6);
  }

  if (isTaowu) {
    // Wild spiked tail behind Taowu
    ctx.beginPath();
    ctx.moveTo(-r * 0.36, r * 0.24);
    ctx.quadraticCurveTo(-r * 0.82, r * 0.1, -r * 0.86, -r * 0.32);
    ctx.strokeStyle = visual.accentColor;
    ctx.lineWidth = strokeW * 2.2;
    ctx.stroke();
  }

  drawEye(ctx, -r * 0.15, -r * 0.08, r * 0.072, r * 0.048, visual.accentColor, true);
  drawEye(ctx, r * 0.15, -r * 0.08, r * 0.072, r * 0.048, visual.accentColor, true);
  if (evo >= 1) {
    drawEye(
      ctx,
      0,
      -r * 0.26,
      r * 0.058,
      r * 0.058,
      '#fff4cc',
      state === 'attack' || state === 'ult',
    );
  }

  // Ivory fangs
  ctx.fillStyle = '#fff5dc';
  for (const fx of [-r * 0.16, -r * 0.05, r * 0.05, r * 0.16]) {
    ctx.beginPath();
    ctx.moveTo(fx - r * 0.036, r * 0.2);
    ctx.lineTo(fx, r * 0.06);
    ctx.lineTo(fx + r * 0.036, r * 0.2);
    ctx.closePath();
    ctx.fill();
  }
}

function drawKirinMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const isFuzhu = templateId === 'fuzhu';
  const isBaize = templateId === 'baize';
  const maneWave = Math.sin(time * 3.4) * r * 0.04;

  // Auspicious swirling clouds beneath hooves
  drawCloudSwirl(ctx, -r * 0.28, r * 0.48, r * 0.68, visual.auraColor);
  drawCloudSwirl(ctx, r * 0.26, r * 0.44, r * 0.62, visual.accentColor);

  // Flowing flame-plume tail
  ctx.beginPath();
  ctx.moveTo(-r * 0.4, r * 0.08);
  ctx.bezierCurveTo(-r * 0.78, -r * 0.02, -r * 0.84, -r * 0.44 + maneWave, -r * 0.56, -r * 0.58 + maneWave);
  ctx.quadraticCurveTo(-r * 0.64, -r * 0.28, -r * 0.42, r * 0.02);
  ctx.fillStyle = visual.accentColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.75, true);

  // Four dynamic prancing legs with golden hooves
  ctx.strokeStyle = visual.secondaryColor;
  ctx.lineWidth = strokeW * 1.8;
  ctx.beginPath();
  ctx.moveTo(-r * 0.28, r * 0.2);
  ctx.lineTo(-r * 0.44, r * 0.44);
  ctx.moveTo(r * 0.06, r * 0.2);
  ctx.lineTo(-r * 0.04, r * 0.44);
  ctx.stroke();

  ctx.strokeStyle = visual.primaryColor;
  ctx.beginPath();
  ctx.moveTo(-r * 0.16, r * 0.2);
  ctx.lineTo(-r * 0.2, r * 0.48);
  // Raised prancing foreleg
  ctx.moveTo(r * 0.18, r * 0.18);
  ctx.lineTo(r * 0.34, r * 0.28);
  ctx.lineTo(r * 0.24, r * 0.42);
  ctx.stroke();

  // Golden cloven hooves
  ctx.fillStyle = GOLD_RIM;
  for (const [hx, hy] of [
    [-0.44, 0.45],
    [-0.2, 0.49],
    [-0.04, 0.45],
    [0.24, 0.43],
  ]) {
    ctx.beginPath();
    ctx.arc(r * hx, r * hy, r * 0.042, 0, Math.PI * 2);
    ctx.fill();
  }

  // Sculpted chimeric horse-dragon body
  ctx.beginPath();
  ctx.moveTo(-r * 0.44, r * 0.12);
  ctx.bezierCurveTo(-r * 0.34, -r * 0.16, r * 0.12, -r * 0.18, r * 0.24, r * 0.02);
  ctx.bezierCurveTo(r * 0.3, r * 0.24, -r * 0.18, r * 0.34, -r * 0.44, r * 0.12);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Flank scale-pattern arcs
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.48);
  ctx.lineWidth = strokeW * 0.5;
  for (let i = 0; i < 3; i++) {
    ctx.beginPath();
    ctx.arc(r * (-0.2 + i * 0.13), r * 0.1, r * 0.075, -0.7, 1.1);
    ctx.stroke();
  }

  // Flowing flame/cloud mane along arched neck
  for (let m = 0; m < 4; m++) {
    const my = -r * (0.04 + m * 0.09);
    const mx = r * (0.04 + m * 0.04);
    ctx.beginPath();
    ctx.moveTo(mx, my);
    ctx.quadraticCurveTo(mx - r * 0.24, my - r * 0.1 + maneWave, mx - r * 0.3, my + r * 0.04);
    ctx.quadraticCurveTo(mx - r * 0.14, my + r * 0.06, mx + r * 0.04, my + r * 0.05);
    ctx.fillStyle = m % 2 === 0 ? visual.accentColor : GOLD_RIM;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.55);
  }

  // Arched noble neck & sculpted dragon-kirin head
  ctx.beginPath();
  ctx.moveTo(r * 0.02, r * 0.02);
  ctx.quadraticCurveTo(r * 0.12, -r * 0.38, r * 0.34, -r * 0.44);
  ctx.lineTo(r * 0.58, -r * 0.32);
  ctx.quadraticCurveTo(r * 0.6, -r * 0.18, r * 0.38, -r * 0.15);
  ctx.quadraticCurveTo(r * 0.28, r * 0.08, r * 0.02, r * 0.02);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Dragon-kirin flowing whisker & chin beard
  ctx.strokeStyle = visual.accentColor;
  ctx.lineWidth = strokeW * 0.65;
  ctx.beginPath();
  ctx.moveTo(r * 0.52, -r * 0.24);
  ctx.quadraticCurveTo(r * 0.72, -r * 0.32 + maneWave, r * 0.74, -r * 0.12);
  ctx.moveTo(r * 0.42, -r * 0.16);
  ctx.quadraticCurveTo(r * 0.48, -r * 0.02, r * 0.36, r * 0.04);
  ctx.stroke();

  // Antlers: Fuzhu 4 white-jade antlers; Baize & Kirin branching golden antlers
  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 1.2;
  const hornCount = isFuzhu ? 4 : 2;
  for (let h = 0; h < hornCount; h++) {
    const hx = r * (0.3 - h * 0.065);
    ctx.beginPath();
    ctx.moveTo(hx, -r * 0.42);
    ctx.quadraticCurveTo(hx - r * 0.14, -r * 0.7, hx - r * 0.22, -r * (0.86 + evo * 0.04));
    ctx.stroke();
    if (!isFuzhu && h === 0) {
      ctx.beginPath();
      ctx.moveTo(hx - r * 0.1, -r * 0.64);
      ctx.lineTo(hx - r * 0.02, -r * 0.82);
      ctx.stroke();
    }
  }

  drawEye(
    ctx,
    r * 0.38,
    -r * 0.31,
    r * 0.058,
    r * 0.042,
    visual.accentColor,
    state === 'attack' || state === 'ult',
  );
  if (isBaize) {
    // Wise golden halo behind Baize's head + wisdom third eye
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 228, 160, 0.55)';
    ctx.lineWidth = strokeW * 0.75;
    ctx.beginPath();
    ctx.arc(r * 0.34, -r * 0.32, r * 0.28, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
    drawEvolutionCrest(ctx, r * 0.34, -r * 0.44, r * 0.9, '#fff7cc');
  } else if (evo >= 1) {
    const hover = Math.sin(time * 3) * r * 0.03;
    drawEvolutionCrest(ctx, r * 0.32, -r * 0.47 + hover, r, visual.accentColor);
  }
}

function drawFlowingRobes(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  visual: BeastVisualConfig,
  strokeW: number,
): void {
  const bodyGrad = makeRichGradient(ctx, r, visual, true);
  const sway = Math.sin(time * 2.8) * r * 0.04;

  // Fluttering celestial silk ribbon (飘带) behind shoulders
  ctx.strokeStyle = hexToRgba(visual.accentColor, 0.72);
  ctx.lineWidth = strokeW * 1.25;
  ctx.beginPath();
  ctx.moveTo(-r * 0.56, r * 0.08 + sway);
  ctx.bezierCurveTo(-r * 0.36, -r * 0.42, r * 0.36, -r * 0.42, r * 0.56, r * 0.08 - sway);
  ctx.stroke();

  // Wide flared Guofeng sleeves + tapered waist + flowing skirt hem
  ctx.beginPath();
  ctx.moveTo(-r * 0.16, -r * 0.24);
  ctx.quadraticCurveTo(-r * 0.48, -r * 0.16, -r * 0.52, r * 0.18 + sway * 0.5);
  ctx.quadraticCurveTo(-r * 0.32, r * 0.24, -r * 0.18, r * 0.06);
  ctx.quadraticCurveTo(-r * 0.26, r * 0.3, -r * 0.36, r * 0.5);
  ctx.quadraticCurveTo(0, r * 0.58, r * 0.36, r * 0.5);
  ctx.quadraticCurveTo(r * 0.26, r * 0.3, r * 0.18, r * 0.06);
  ctx.quadraticCurveTo(r * 0.32, r * 0.24, r * 0.52, r * 0.18 - sway * 0.5);
  ctx.quadraticCurveTo(r * 0.48, -r * 0.16, r * 0.16, -r * 0.24);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Overlapping V-collar lapel & golden jade waist sash (玉带)
  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 0.85;
  ctx.beginPath();
  ctx.moveTo(-r * 0.14, -r * 0.22);
  ctx.lineTo(r * 0.04, -r * 0.04);
  ctx.moveTo(r * 0.14, -r * 0.22);
  ctx.lineTo(-r * 0.04, -r * 0.04);
  ctx.stroke();

  ctx.fillStyle = visual.accentColor;
  traceRoundedRect(ctx, -r * 0.17, r * 0.02, r * 0.34, r * 0.085, r * 0.03);
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.65, true);
}

function drawLotusPedestal(
  ctx: CanvasRenderingContext2D,
  r: number,
  y: number,
  visual: BeastVisualConfig,
  strokeW: number,
): void {
  const petals = [-0.42, -0.22, 0, 0.22, 0.42];
  for (const px of petals) {
    ctx.beginPath();
    ctx.moveTo(r * px * 0.7, y + r * 0.12);
    ctx.quadraticCurveTo(
      r * (px - 0.12),
      y - r * 0.06,
      r * px,
      y - r * (0.14 - Math.abs(px) * 0.08),
    );
    ctx.quadraticCurveTo(r * (px + 0.12), y - r * 0.06, r * px * 0.7, y + r * 0.12);
    ctx.closePath();
    ctx.fillStyle = px === 0 ? GOLD_RIM : visual.accentColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.65, true);
  }
}

function drawGiantMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
): void {
  const strokeW = Math.max(1.4, r * 0.038);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const pulse = Math.sin(time * 3.2) * r * 0.03;
  const isYingzhao = templateId === 'yingzhao';

  // Yingzhao celestial wings
  if (isYingzhao) {
    const flap = Math.sin(time * 3.4) * r * 0.08;
    drawFeatheredWing(ctx, -r * 0.16, -r * 0.22, r * 0.85, -1, flap, visual.secondaryColor, GOLD_RIM, strokeW);
    drawFeatheredWing(ctx, r * 0.16, -r * 0.22, r * 0.85, 1, flap, visual.primaryColor, GOLD_RIM, strokeW);
  }

  // Sculpted muscular titan shoulders, cinched waist & armored tassets
  ctx.beginPath();
  ctx.moveTo(-r * 0.52, -r * 0.24);
  ctx.quadraticCurveTo(-r * 0.24, -r * 0.44, 0, -r * 0.36);
  ctx.quadraticCurveTo(r * 0.24, -r * 0.44, r * 0.52, -r * 0.24);
  ctx.quadraticCurveTo(r * 0.46, r * 0.02, r * 0.26, r * 0.14);
  ctx.lineTo(r * 0.36, r * 0.46);
  ctx.quadraticCurveTo(0, r * 0.54, -r * 0.36, r * 0.46);
  ctx.lineTo(-r * 0.26, r * 0.14);
  ctx.quadraticCurveTo(-r * 0.46, r * 0.02, -r * 0.52, -r * 0.24);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);

  // Bronze war-belt & shoulder pauldron spikes
  ctx.fillStyle = GOLD_RIM;
  traceRoundedRect(ctx, -r * 0.27, r * 0.12, r * 0.54, r * 0.09, r * 0.03);
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.65);

  // Massive bronze 干戚 battle-axe / halberd
  ctx.save();
  ctx.translate(r * 0.54, -r * 0.06);
  ctx.rotate(state === 'attack' ? 0.38 : -0.14);
  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 1.3;
  ctx.beginPath();
  ctx.moveTo(0, r * 0.48);
  ctx.lineTo(0, -r * 0.66);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(0, -r * 0.52);
  ctx.quadraticCurveTo(r * 0.42, -r * 0.62, r * 0.34, -r * 0.12);
  ctx.lineTo(0, -r * 0.26);
  ctx.closePath();
  ctx.fillStyle = visual.accentColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.8, true);
  ctx.restore();

  // Horned bronze shield on left arm
  ctx.save();
  ctx.translate(-r * 0.46, r * 0.08);
  const shieldR = r * (0.26 + evo * 0.025);
  ctx.beginPath();
  ctx.arc(0, 0, shieldR, 0, Math.PI * 2);
  ctx.fillStyle = visual.secondaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true);
  // Shield horn & boss
  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 0.9;
  ctx.beginPath();
  ctx.arc(0, 0, shieldR * 0.52, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  if (isYingzhao) {
    ctx.beginPath();
    ctx.arc(0, -r * 0.44, r * 0.18, 0, Math.PI * 2);
    ctx.fillStyle = visual.primaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true);
    drawEye(ctx, -r * 0.06, -r * 0.45, r * 0.044, r * 0.036, '#ffe699', true);
    drawEye(ctx, r * 0.08, -r * 0.45, r * 0.044, r * 0.036, '#ffe699', true);
  } else {
    // Xingtian iconic chest-eyes & fierce roar mouth (以乳为目，以脐为口)
    drawEye(ctx, -r * 0.15, -r * 0.1, r * 0.068, r * 0.048, '#ffe699', true);
    drawEye(ctx, r * 0.15, -r * 0.1, r * 0.068, r * 0.048, '#ffe699', true);
    ctx.strokeStyle = visual.accentColor;
    ctx.lineWidth = strokeW * 1.2;
    ctx.beginPath();
    ctx.moveTo(-r * 0.17, r * 0.04 + pulse * 0.4);
    ctx.quadraticCurveTo(0, r * 0.16, r * 0.17, r * 0.04 + pulse * 0.4);
    ctx.stroke();
  }

  if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.28, r, visual.accentColor);
}

function drawSerpentMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual);
  const heads = evo === 0 ? 3 : evo === 1 ? 5 : evo === 2 ? 7 : 9;

  // Subtle emerald/crimson poison mist cloud at base
  drawCloudSwirl(ctx, -r * 0.16, r * 0.44, r * 0.88, visual.accentColor);
  drawCloudSwirl(ctx, r * 0.2, r * 0.48, r * 0.72, visual.auraColor);

  // Coiled multi-loop serpent base (obsidian-jade scales)
  for (let loop = 0; loop < 2; loop++) {
    const ly = r * (0.38 - loop * 0.14);
    const lw = r * (0.58 - loop * 0.14);
    ctx.beginPath();
    ctx.ellipse(0, ly, lw, r * 0.15, 0, 0, Math.PI * 2);
    ctx.fillStyle = loop === 0 ? visual.secondaryColor : visual.primaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, evo >= 1);
  }

  // Sinuous S-curved hydra necks with tapered silhouette & horned viper heads
  for (let i = 0; i < heads; i++) {
    const norm = i / (heads - 1) - 0.5;
    const sway = Math.sin(time * 3.1 + i * 1.1) * r * 0.06;
    const baseX = norm * r * 0.36;
    const baseY = r * 0.24;
    const hx = norm * r * 1.02 + sway;
    const hy = -r * (0.56 - Math.abs(norm) * 0.28);

    // Double-inflection S-curve neck
    const cp1x = baseX - norm * r * 0.32;
    const cp1y = r * 0.02;
    const cp2x = hx + norm * r * 0.26;
    const cp2y = -r * 0.26;

    ctx.beginPath();
    ctx.moveTo(baseX, baseY);
    ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, hx, hy);
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * (heads > 5 ? 2.8 : 3.3);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(baseX, baseY);
    ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, hx, hy);
    ctx.strokeStyle = i % 2 === 0 ? visual.primaryColor : visual.secondaryColor;
    ctx.lineWidth = strokeW * (heads > 5 ? 1.9 : 2.35);
    ctx.stroke();

    // Viper head (diamond-shaped with curved horns & fangs)
    ctx.save();
    ctx.translate(hx, hy);
    ctx.rotate(norm * 0.42);

    ctx.beginPath();
    ctx.moveTo(-r * 0.11, 0);
    ctx.lineTo(-r * 0.03, -r * 0.09);
    ctx.lineTo(r * 0.14, -r * 0.03);
    ctx.lineTo(r * 0.16, r * 0.04);
    ctx.lineTo(-r * 0.02, r * 0.08);
    ctx.closePath();
    ctx.fillStyle = bodyGrad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.72, evo >= 2);

    // Viper horn & twin white fangs
    ctx.strokeStyle = GOLD_RIM;
    ctx.lineWidth = strokeW * 0.65;
    ctx.beginPath();
    ctx.moveTo(-r * 0.04, -r * 0.07);
    ctx.lineTo(-r * 0.13, -r * 0.15);
    ctx.stroke();

    ctx.fillStyle = '#fff5dc';
    ctx.beginPath();
    ctx.moveTo(r * 0.08, r * 0.05);
    ctx.lineTo(r * 0.11, r * 0.12);
    ctx.lineTo(r * 0.13, r * 0.04);
    ctx.fill();

    drawEye(
      ctx,
      r * 0.04,
      -r * 0.02,
      r * 0.034,
      r * 0.024,
      i % 2 === 0 ? '#ff5c52' : visual.accentColor,
      state === 'attack' || state === 'ult',
    );
    ctx.restore();
  }
  if (evo >= 1) drawEvolutionCrest(ctx, 0, r * 0.16, r, visual.accentColor);
}

function drawDeityMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId: string,
): boolean {
  const strokeW = Math.max(1.4, r * 0.035);
  const bodyGrad = makeRichGradient(ctx, r, visual, true);
  const floatWave = Math.sin(time * 3.1) * r * 0.05;

  switch (templateId) {
    case 'donghuangtaiyi': {
      // Imperial solar halo + Three-Legged Golden Crow sigil + Donghuang Bell Crown
      const flap = Math.sin(time * 3.8) * r * 0.08;
      drawFeatheredWing(ctx, -r * 0.18, -r * 0.14, r * 0.94, -1, flap, '#c94038', '#ffe49c', strokeW);
      drawFeatheredWing(ctx, r * 0.18, -r * 0.14, r * 0.94, 1, flap, '#f2a93b', '#fff5cc', strokeW);

      const sunGrad = ctx.createRadialGradient(0, -r * 0.3, 0, 0, -r * 0.3, r * 0.64);
      sunGrad.addColorStop(0, '#fffce0');
      sunGrad.addColorStop(0.5, 'rgba(242, 169, 59, 0.48)');
      sunGrad.addColorStop(1, 'rgba(242, 169, 59, 0)');
      ctx.fillStyle = sunGrad;
      ctx.beginPath();
      ctx.arc(0, -r * 0.3, r * 0.64, 0, Math.PI * 2);
      ctx.fill();

      // Imperial halo ring with solar rays
      ctx.strokeStyle = 'rgba(255, 228, 150, 0.85)';
      ctx.lineWidth = strokeW * 0.8;
      ctx.beginPath();
      ctx.arc(0, -r * 0.34, r * 0.36, 0, Math.PI * 2);
      ctx.stroke();

      drawFlowingRobes(ctx, r, time, visual, strokeW);

      // Head & Donghuang Bell Crown
      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.16, 0, Math.PI * 2);
      ctx.fillStyle = '#ffe8b8';
      ctx.fill();
      strokeInkAndGold(ctx, strokeW);

      ctx.beginPath();
      ctx.moveTo(-r * 0.18, -r * 0.5);
      ctx.quadraticCurveTo(0, -r * 0.86, r * 0.18, -r * 0.5);
      ctx.closePath();
      ctx.fillStyle = '#f2b84b';
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.85, true);

      // Three-legged golden crow sigil on chest
      ctx.fillStyle = '#fff5cc';
      ctx.beginPath();
      ctx.arc(0, -r * 0.08, r * 0.075, 0, Math.PI * 2);
      ctx.fill();

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.036, r * 0.028, '#ffcf56', state === 'ult');
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.036, r * 0.028, '#ffcf56', state === 'ult');
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.66, r, GOLD_RIM);
      return true;
    }

    case 'nuwa': {
      // Celestial silk ribbons (混天绫) + Jade Serpent lower coil + 5-color 补天石 orbs
      ctx.strokeStyle = hexToRgba(visual.accentColor, 0.78);
      ctx.lineWidth = strokeW * 1.4;
      ctx.beginPath();
      ctx.moveTo(-r * 0.68, -r * 0.05 + floatWave);
      ctx.bezierCurveTo(-r * 0.35, -r * 0.58, r * 0.35, -r * 0.58, r * 0.68, -r * 0.05 - floatWave);
      ctx.stroke();

      // Coiled iridescent serpent lower body (人首蛇身)
      ctx.beginPath();
      ctx.moveTo(-r * 0.66, r * 0.46 + floatWave * 0.5);
      ctx.bezierCurveTo(-r * 0.36, r * 0.64, r * 0.58, r * 0.58, r * 0.44, r * 0.24);
      ctx.bezierCurveTo(r * 0.3, r * 0.02, -r * 0.24, r * 0.1, -r * 0.14, -r * 0.08);
      ctx.lineTo(r * 0.14, -r * 0.08);
      ctx.bezierCurveTo(r * 0.24, r * 0.22, -r * 0.24, r * 0.28, -r * 0.66, r * 0.46 + floatWave * 0.5);
      ctx.closePath();
      ctx.fillStyle = bodyGrad;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true);

      // Goddess upper robe & head
      ctx.beginPath();
      ctx.moveTo(-r * 0.2, -r * 0.04);
      ctx.quadraticCurveTo(-r * 0.26, -r * 0.24, -r * 0.12, -r * 0.28);
      ctx.lineTo(r * 0.12, -r * 0.28);
      ctx.quadraticCurveTo(r * 0.26, -r * 0.24, r * 0.2, -r * 0.04);
      ctx.closePath();
      ctx.fillStyle = visual.primaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.85, true);

      ctx.beginPath();
      ctx.arc(0, -r * 0.42, r * 0.15, 0, Math.PI * 2);
      ctx.fillStyle = '#fff0db';
      ctx.fill();
      strokeInkAndGold(ctx, strokeW);

      // Five-Color 补天石 orbs arcing behind Nuwa
      const fiveColors = ['#6ce3c4', '#f2a93b', '#ef5c52', '#4a90d9', '#b975f5'];
      fiveColors.forEach((col, idx) => {
        const a = -Math.PI * 0.85 + (idx / 4) * Math.PI * 0.7;
        const ox = Math.cos(a) * r * 0.58;
        const oy = -r * 0.22 + Math.sin(a) * r * 0.52 + floatWave * 0.3;
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(ox, oy, r * 0.065, 0, Math.PI * 2);
        ctx.fill();
        strokeInkAndGold(ctx, strokeW * 0.45);
      });

      drawEye(ctx, -r * 0.05, -r * 0.43, r * 0.034, r * 0.025, visual.accentColor);
      drawEye(ctx, r * 0.05, -r * 0.43, r * 0.034, r * 0.025, visual.accentColor);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.58, r, GOLD_RIM);
      return true;
    }

    case 'zhurong': {
      // Southern Fire Ancestor-Deity: blazing flame crown, ember cape & fiery halo
      for (let i = 0; i < 9; i++) {
        const a = -Math.PI * 0.92 + (i / 8) * Math.PI * 0.84;
        const fx = Math.cos(a) * r * (0.7 + evo * 0.05);
        const fy = -r * 0.14 + Math.sin(a) * r * 0.72 + floatWave;
        ctx.beginPath();
        ctx.moveTo(0, -r * 0.12);
        ctx.quadraticCurveTo(fx * 0.65, fy - r * 0.14, fx, fy);
        ctx.quadraticCurveTo(fx * 0.45, fy + r * 0.18, 0, 0);
        ctx.fillStyle = i % 2 === 0 ? '#ff6136' : '#ffcf56';
        ctx.fill();
      }

      // Fiery halo
      ctx.strokeStyle = 'rgba(255, 207, 86, 0.72)';
      ctx.lineWidth = strokeW * 0.85;
      ctx.beginPath();
      ctx.arc(0, -r * 0.34, r * 0.32, 0, Math.PI * 2);
      ctx.stroke();

      drawFlowingRobes(ctx, r, time, visual, strokeW);

      // Crowned head & flame crest
      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.15, 0, Math.PI * 2);
      ctx.fillStyle = '#ffd5b3';
      ctx.fill();
      strokeInkAndGold(ctx, strokeW);

      // Flame Spear
      ctx.strokeStyle = GOLD_RIM;
      ctx.lineWidth = strokeW * 1.2;
      ctx.beginPath();
      ctx.moveTo(r * 0.5, r * 0.52);
      ctx.lineTo(r * 0.5, -r * 0.68);
      ctx.stroke();

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#fff4a8', true);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#fff4a8', true);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.58, r, '#ffcf56');
      return true;
    }

    case 'gonggong': {
      // Northern Water Ancestor-Deity: surging crashing tidal waves + twin horns + flowing robes
      ctx.beginPath();
      ctx.moveTo(-r * 0.84, r * 0.5);
      ctx.bezierCurveTo(-r * 0.58, r * 0.04 + floatWave, -r * 0.14, r * 0.18, r * 0.15, r * 0.34);
      ctx.bezierCurveTo(r * 0.52, -r * 0.02 - floatWave, r * 0.78, r * 0.28, r * 0.84, r * 0.5);
      ctx.closePath();
      ctx.fillStyle = hexToRgba('#3fa9f5', 0.68);
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.8, true);

      drawFlowingRobes(ctx, r, time, visual, strokeW);

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = visual.primaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true);

      // Twin sea-dragon horns
      ctx.strokeStyle = '#99ecff';
      ctx.lineWidth = strokeW * 1.3;
      ctx.beginPath();
      ctx.moveTo(-r * 0.12, -r * 0.46);
      ctx.quadraticCurveTo(-r * 0.34, -r * 0.74, -r * 0.2, -r * 0.84);
      ctx.moveTo(r * 0.12, -r * 0.46);
      ctx.quadraticCurveTo(r * 0.34, -r * 0.74, r * 0.2, -r * 0.84);
      ctx.stroke();

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#a6f4ff', true);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#a6f4ff', true);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.54, r, '#7ee8ff');
      return true;
    }

    case 'jumang': {
      // Spring Wood Deity: layered flowing emerald robes, golden wood-halo, blossoming willow staff!
      const flap = Math.sin(time * 3.1) * r * 0.07;
      drawFeatheredWing(ctx, -r * 0.18, -r * 0.16, r * 0.8, -1, flap, visual.secondaryColor, visual.accentColor, strokeW);
      drawFeatheredWing(ctx, r * 0.18, -r * 0.16, r * 0.8, 1, flap, visual.primaryColor, GOLD_RIM, strokeW);

      // Golden wood-halo behind head
      ctx.save();
      ctx.strokeStyle = 'rgba(255, 224, 145, 0.78)';
      ctx.lineWidth = strokeW * 0.85;
      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.32, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      drawFlowingRobes(ctx, r, time, visual, strokeW);

      // Blossoming willow/branch staff (春柳木杖)
      ctx.strokeStyle = GOLD_RIM;
      ctx.lineWidth = strokeW * 1.15;
      ctx.beginPath();
      ctx.moveTo(r * 0.44, r * 0.52);
      ctx.quadraticCurveTo(r * 0.48, -r * 0.1, r * 0.4, -r * 0.64);
      ctx.stroke();
      for (const [bx, by] of [
        [0.4, -0.64],
        [0.52, -0.52],
        [0.32, -0.46],
      ]) {
        ctx.fillStyle = '#7bf5a8';
        ctx.beginPath();
        ctx.arc(r * bx, r * by, r * 0.055, 0, Math.PI * 2);
        ctx.fill();
      }

      // Crowned deity head
      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = '#f5ebd6';
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true);

      // Leaf crown
      ctx.strokeStyle = '#7bf5a8';
      ctx.lineWidth = strokeW * 1.1;
      ctx.beginPath();
      ctx.moveTo(-r * 0.18, -r * 0.5);
      ctx.quadraticCurveTo(0, -r * 0.78, r * 0.18, -r * 0.5);
      ctx.stroke();

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.038, r * 0.028, '#3fb89a', true);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.038, r * 0.028, '#3fb89a', true);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.56, r, visual.accentColor);
      return true;
    }

    case 'houtu': {
      // Serene Earth-Mother Deity on a Golden Jade Lotus Pedestal!
      ctx.save();
      ctx.strokeStyle = 'rgba(255, 224, 145, 0.72)';
      ctx.lineWidth = strokeW * 0.85;
      ctx.strokeRect(-r * 0.32, -r * 0.68, r * 0.64, r * 0.58);
      ctx.restore();

      drawFlowingRobes(ctx, r, time, visual, strokeW);
      drawLotusPedestal(ctx, r, r * 0.48, visual, strokeW);

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = '#fff0db';
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true);

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.036, r * 0.028, visual.accentColor);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.036, r * 0.028, visual.accentColor);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.56, r, GOLD_RIM);
      return true;
    }

    case 'xuanming':
    case 'rushou': {
      const flap = Math.sin(time * 3.2) * r * 0.07;
      drawFeatheredWing(ctx, -r * 0.16, -r * 0.14, r * 0.82, -1, flap, visual.secondaryColor, visual.accentColor, strokeW);
      drawFeatheredWing(ctx, r * 0.16, -r * 0.14, r * 0.82, 1, flap, visual.primaryColor, GOLD_RIM, strokeW);

      drawFlowingRobes(ctx, r, time, visual, strokeW);

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = visual.primaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true);

      ctx.strokeStyle = visual.accentColor;
      ctx.lineWidth = strokeW * 1.1;
      if (templateId === 'xuanming') {
        for (let k = 0; k < 3; k++) {
          ctx.save();
          ctx.translate(0, -r * 0.66);
          ctx.rotate((k * Math.PI) / 3);
          ctx.beginPath();
          ctx.moveTo(-r * 0.14, 0);
          ctx.lineTo(r * 0.14, 0);
          ctx.stroke();
          ctx.restore();
        }
      } else {
        ctx.beginPath();
        ctx.arc(0, -r * 0.38, r * 0.44, -Math.PI * 0.85, -Math.PI * 0.15);
        ctx.stroke();
      }

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.04, r * 0.03, '#fff6cc', true);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.04, r * 0.03, '#fff6cc', true);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.56, r, visual.accentColor);
      return true;
    }

    default:
      return false;
  }
}

const MOTIF_DRAWERS: Record<
  BeastMotif,
  (
    ctx: CanvasRenderingContext2D,
    r: number,
    time: number,
    evo: EvolutionStage,
    visual: BeastVisualConfig,
    state: DrawBeastOptions['state'],
    templateId?: string,
  ) => void
> = {
  dragon: drawDragonMotif,
  fox: drawFoxMotif,
  whale: drawWhaleMotif,
  bird: drawBirdMotif,
  tiger: drawTigerMotif,
  turtle: drawTurtleMotif,
  fiend: drawFiendMotif,
  kirin: drawKirinMotif,
  giant: drawGiantMotif,
  serpent: drawSerpentMotif,
};

export function drawBeast(
  ctx: CanvasRenderingContext2D,
  rawVisual: BeastVisualConfig,
  opts: DrawBeastOptions,
): void {
  const {
    x,
    y,
    size,
    time,
    evolution,
    rarity,
    facing,
    state,
    hpRatio = 1,
    templateId,
    skin = 'classic',
  } = opts;
  const visual = resolveSkinVisual(rawVisual, skin);
  const evoScale = 0.86 + evolution * 0.095;
  const r = size * 0.48 * evoScale;

  ctx.save();
  ctx.translate(x, y);

  let bobY = Math.sin(time * 2.6) * size * 0.025;
  let tilt = 0;
  let scaleX = facing;
  let scaleY = 1;

  if (state === 'attack') {
    bobY = -size * 0.04;
    tilt = facing * 0.12;
    scaleX *= 1.08;
  } else if (state === 'hit') {
    bobY = size * 0.02;
    tilt = -facing * 0.14;
    scaleX *= 0.94;
    scaleY = 1.05;
  } else if (state === 'ult') {
    bobY = -size * 0.07;
    scaleX *= 1.14;
    scaleY = 1.14;
  } else if (state === 'ko') {
    bobY = size * 0.12;
    tilt = -facing * 0.48;
    ctx.globalAlpha = 0.34;
  }

  if (state !== 'ko') {
    ctx.save();
    ctx.fillStyle = 'rgba(0, 0, 0, 0.42)';
    ctx.beginPath();
    ctx.ellipse(0, r * 0.62, r * 0.72, r * 0.18, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  ctx.translate(0, bobY);
  ctx.rotate(tilt);

  if (state !== 'ko') {
    const auraColor = evolution >= 2 ? visual.auraColor : RARITY_GLOW[rarity];
    const auraPulse = 1 + Math.sin(time * 3.4) * 0.06;
    const auraGrad = ctx.createRadialGradient(0, 0, r * 0.15, 0, 0, r * 1.24 * auraPulse);
    auraGrad.addColorStop(0, hexToRgba(auraColor, evolution >= 1 ? 0.38 : 0.22));
    auraGrad.addColorStop(0.65, hexToRgba(visual.auraColor, 0.14 + evolution * 0.04));
    auraGrad.addColorStop(1, hexToRgba(auraColor, 0));
    ctx.fillStyle = auraGrad;
    ctx.beginPath();
    ctx.arc(0, 0, r * 1.24 * auraPulse, 0, Math.PI * 2);
    ctx.fill();
  }

  // Stage 2 subtle rune ring, Stage 3 full rotating golden Bagua halo
  if (evolution >= 2 && state !== 'ko') {
    drawBaguaHalo(ctx, r, time, visual.auraColor, evolution);
  }

  // Skin-specific ambient aura (Gilded imperial shimmer / Sumi-e ink-seal aura)
  if (skin === 'gilded' && state !== 'ko') {
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 232, 152, 0.72)';
    ctx.lineWidth = Math.max(1.4, r * 0.032);
    ctx.beginPath();
    ctx.arc(0, 0, r * 1.04, 0, Math.PI * 2);
    ctx.stroke();
    for (let s = 0; s < 5; s++) {
      const a = time * 1.4 + (s * Math.PI * 2) / 5;
      const sx = Math.cos(a) * r * 0.98;
      const sy = Math.sin(a) * r * 0.78;
      ctx.fillStyle = '#fff9d6';
      ctx.beginPath();
      ctx.arc(sx, sy, r * 0.045, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  } else if (skin === 'ink' && state !== 'ko') {
    ctx.save();
    ctx.strokeStyle = 'rgba(244, 247, 251, 0.48)';
    ctx.lineWidth = Math.max(1.2, r * 0.028);
    ctx.beginPath();
    ctx.arc(0, 0, r * 1.02, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = 'rgba(227, 66, 52, 0.55)';
    ctx.lineWidth = Math.max(1, r * 0.02);
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.94, -0.4, 1.4);
    ctx.stroke();
    ctx.restore();
  }

  if (state === 'ult') {
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 224, 140, 0.88)';
    ctx.lineWidth = Math.max(2, r * 0.045);
    ctx.beginPath();
    ctx.arc(0, 0, r * (1.06 + Math.sin(time * 10) * 0.06), 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }

  ctx.save();
  ctx.scale(scaleX, scaleY);

  const handledDeity = templateId
    ? drawDeityMotif(ctx, r, time, evolution, visual, state, templateId)
    : false;
  if (!handledDeity) {
    const drawer = MOTIF_DRAWERS[visual.motif] ?? drawDragonMotif;
    drawer(ctx, r, time, evolution, visual, state, templateId);
  }

  if (evolution >= 2 && state !== 'ko') {
    drawCloudSwirl(ctx, 0, r * 0.45, r * 0.86, visual.auraColor);
  }

  ctx.restore();

  if (evolution >= 3 && state !== 'ko') {
    drawOrbitingFlames(ctx, r, time, visual);
  }

  if (state === 'hit') {
    const hitGrad = ctx.createRadialGradient(0, 0, 0, 0, 0, r * 0.92);
    hitGrad.addColorStop(0, 'rgba(255, 240, 230, 0.58)');
    hitGrad.addColorStop(0.6, 'rgba(239, 92, 82, 0.32)');
    hitGrad.addColorStop(1, 'rgba(239, 92, 82, 0)');
    ctx.fillStyle = hitGrad;
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.92, 0, Math.PI * 2);
    ctx.fill();
  }

  if (hpRatio < 0.25 && state !== 'ko') {
    ctx.strokeStyle = 'rgba(239, 92, 82, 0.45)';
    ctx.lineWidth = Math.max(1.2, r * 0.03);
    ctx.beginPath();
    ctx.arc(0, r * 0.62, r * 0.72, 0, Math.PI * 2);
    ctx.stroke();
  }

  ctx.restore();
}

export function renderBeastPortraitDataUrl(
  template: BeastTemplate,
  evolution: EvolutionStage = 0,
  size = 128,
  skin: BeastSkin = 'classic',
): string {
  const key = `${template.id}_${evolution}_${size}_${skin}`;
  const cached = portraitCache.get(key);
  if (cached !== undefined) {
    return cached;
  }

  if (typeof document === 'undefined') {
    return '';
  }

  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    return '';
  }

  const effectiveVisual = resolveSkinVisual(template.visual, skin);
  const bg = ctx.createRadialGradient(
    size * 0.5,
    size * 0.4,
    size * 0.06,
    size * 0.5,
    size * 0.5,
    size * 0.7,
  );
  if (skin === 'gilded') {
    bg.addColorStop(0, 'rgba(255, 212, 102, 0.45)');
    bg.addColorStop(0.56, '#241a0d');
    bg.addColorStop(1, '#0d0904');
  } else if (skin === 'ink') {
    bg.addColorStop(0, 'rgba(220, 226, 234, 0.34)');
    bg.addColorStop(0.56, '#1a1d24');
    bg.addColorStop(1, '#090b0f');
  } else {
    bg.addColorStop(0, hexToRgba(effectiveVisual.auraColor, 0.42));
    bg.addColorStop(0.56, '#1b1511');
    bg.addColorStop(1, '#0b0908');
  }
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, size, size);

  // Layered ink-wash mountains inside portrait medallion
  ctx.fillStyle = skin === 'ink' ? 'rgba(15, 18, 24, 0.68)' : 'rgba(12, 9, 8, 0.58)';
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(0, size * 0.76);
  ctx.quadraticCurveTo(size * 0.28, size * 0.63, size * 0.55, size * 0.75);
  ctx.quadraticCurveTo(size * 0.8, size * 0.66, size, size * 0.78);
  ctx.lineTo(size, size);
  ctx.closePath();
  ctx.fill();

  const ringColor =
    skin === 'gilded'
      ? '#ffd466'
      : skin === 'ink'
        ? '#e34234'
        : RARITY_GLOW[template.rarity];
  ctx.strokeStyle = hexToRgba(ringColor, 0.52);
  ctx.lineWidth = Math.max(1.2, size * 0.016);
  ctx.beginPath();
  ctx.arc(size * 0.5, size * 0.5, size * 0.45, 0, Math.PI * 2);
  ctx.stroke();

  drawBeast(ctx, template.visual, {
    x: size * 0.5,
    y: size * 0.53,
    size: size * 0.96,
    time: 0.42,
    evolution,
    rarity: template.rarity,
    facing: 1,
    state: 'idle',
    templateId: template.id,
    skin,
  });

  const url = canvas.toDataURL('image/png');
  portraitCache.set(key, url);
  return url;
}
