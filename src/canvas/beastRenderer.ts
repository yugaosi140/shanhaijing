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
      primaryColor: '#eab949',
      secondaryColor: '#8d5912',
      accentColor: '#fff2a8',
      auraColor: '#ffd466',
    };
  }
  if (skin === 'ink') {
    return {
      motif: visual.motif,
      primaryColor: '#dde3eb',
      secondaryColor: '#1b2029',
      accentColor: '#e34234',
      auraColor: '#f2f6fa',
    };
  }
  return visual;
}

function pickSkinTone(
  skin: BeastSkin,
  classicColor: string,
  gildedColor: string,
  inkColor: string,
): string {
  if (skin === 'gilded') return gildedColor;
  if (skin === 'ink') return inkColor;
  return classicColor;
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
  skin: BeastSkin = 'classic',
): CanvasGradient {
  const grad = vertical
    ? ctx.createLinearGradient(0, -r * 0.9, 0, r * 0.9)
    : ctx.createLinearGradient(-r * 0.85, -r * 0.85, r * 0.85, r * 0.85);
  if (skin === 'gilded') {
    grad.addColorStop(0, '#fff8cf');
    grad.addColorStop(0.28, visual.primaryColor);
    grad.addColorStop(0.68, visual.secondaryColor);
    grad.addColorStop(1, '#3d2204');
    return grad;
  }
  if (skin === 'ink') {
    grad.addColorStop(0, '#f5f7fa');
    grad.addColorStop(0.36, '#aeb7c4');
    grad.addColorStop(0.75, '#2b303a');
    grad.addColorStop(1, '#0c0e13');
    return grad;
  }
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
  skin: BeastSkin = 'classic',
  evo: EvolutionStage = 1,
): void {
  ctx.save();
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.strokeStyle = skin === 'ink' ? '#0c0f14' : INK_DARK;
  ctx.lineWidth = skin === 'ink' ? lineWidth * 1.12 : lineWidth;
  ctx.stroke();
  if (withGoldRim || skin === 'gilded' || evo >= 1) {
    const rimAlpha =
      skin === 'gilded'
        ? 0.72
        : skin === 'ink'
          ? evo >= 2
            ? 0.45
            : 0.22
          : evo >= 3
            ? 0.65
            : evo >= 2
              ? 0.5
              : 0.34;
    ctx.strokeStyle =
      skin === 'ink'
        ? `rgba(227, 66, 52, ${rimAlpha})`
        : `rgba(255, 228, 160, ${rimAlpha})`;
    ctx.lineWidth = Math.max(0.7, lineWidth * (evo >= 3 ? 0.44 : 0.36));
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
  skin: BeastSkin = 'classic',
): void {
  ctx.save();
  ctx.translate(x, y);
  if (fierce) ctx.rotate(-0.24);

  const eyeColor = skin === 'ink' ? '#e34234' : skin === 'gilded' ? '#fff4b0' : color;

  ctx.fillStyle = INK_DARK;
  ctx.beginPath();
  ctx.ellipse(0, 0, rx * 1.28, ry * 1.3, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.shadowColor = eyeColor;
  ctx.shadowBlur = rx * 4;
  ctx.fillStyle = eyeColor;
  ctx.beginPath();
  ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = skin === 'ink' ? '#fff1ec' : '#fffce8';
  if (doublePupil) {
    ctx.beginPath();
    ctx.arc(-rx * 0.28, 0, rx * 0.25, 0, Math.PI * 2);
    ctx.arc(rx * 0.28, 0, rx * 0.25, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.beginPath();
    ctx.ellipse(rx * 0.14, -ry * 0.12, rx * 0.4, ry * 0.4, 0, 0, Math.PI * 2);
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
  skin: BeastSkin = 'classic',
): void {
  ctx.save();
  ctx.rotate(time * (stage >= 3 ? 0.52 : 0.28));
  const ringR = r * (stage >= 3 ? 1.24 : 1.1);
  const rim = pickSkinTone(skin, GOLD_RIM, '#fff2ad', '#e34234');

  const haloGrad = ctx.createRadialGradient(0, 0, ringR * 0.65, 0, 0, ringR * 1.24);
  haloGrad.addColorStop(0, 'rgba(255, 225, 156, 0)');
  haloGrad.addColorStop(0.65, hexToRgba(rim, stage >= 3 ? 0.28 : 0.14));
  haloGrad.addColorStop(1, hexToRgba(auraColor, 0));
  ctx.fillStyle = haloGrad;
  ctx.beginPath();
  ctx.arc(0, 0, ringR * 1.24, 0, Math.PI * 2);
  ctx.fill();

  ctx.strokeStyle =
    stage >= 3 ? hexToRgba(rim, 0.88) : hexToRgba(auraColor, 0.52);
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
        ctx.strokeStyle = hexToRgba(rim, 0.92);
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
  skin: BeastSkin = 'classic',
): void {
  const count = 5;
  for (let i = 0; i < count; i++) {
    const angle = time * 1.9 + (i * Math.PI * 2) / count;
    const ox = Math.cos(angle) * r * 1.08;
    const oy = Math.sin(angle) * r * 0.58 - r * 0.08;
    const flicker = 1 + Math.sin(time * 9 + i * 2.1) * 0.18;
    const fr = r * 0.13 * flicker;

    ctx.save();
    ctx.translate(ox, oy);
    const flameGrad = ctx.createRadialGradient(0, 0, 0, 0, -fr * 0.2, fr * 1.55);
    flameGrad.addColorStop(0, '#fffce3');
    flameGrad.addColorStop(0.38, skin === 'ink' ? '#e34234' : visual.accentColor);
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
  evo: EvolutionStage = 1,
): void {
  const scale = 0.85 + evo * 0.16;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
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
  g.addColorStop(0, hexToRgba(color, 0.08));
  g.addColorStop(0.5, hexToRgba(color, 0.34));
  g.addColorStop(1, hexToRgba(GOLD_RIM, 0.16));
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

function drawGroundAltar(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  skin: BeastSkin,
): void {
  if (evo === 0) return;
  const strokeW = Math.max(1.1, r * 0.026);
  const rimColor = pickSkinTone(skin, visual.auraColor, '#ffd466', '#e34234');
  ctx.save();
  ctx.translate(0, r * 0.56);

  // Stage 1+: glowing ground rune ellipse
  ctx.strokeStyle = hexToRgba(rimColor, 0.42 + evo * 0.12);
  ctx.lineWidth = strokeW;
  ctx.beginPath();
  ctx.ellipse(0, 0, r * (0.64 + evo * 0.08), r * 0.16, 0, 0, Math.PI * 2);
  ctx.stroke();

  if (evo >= 2) {
    // Stage 2+: Xuan-tan octagonal pedestal & cloud mist
    ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.55);
    ctx.beginPath();
    ctx.ellipse(0, 0, r * 0.92, r * 0.23, 0, 0, Math.PI * 2);
    ctx.stroke();

    for (let i = 0; i < 6; i++) {
      const a = time * 0.7 + (i * Math.PI) / 3;
      const px = Math.cos(a) * r * 0.85;
      const py = Math.sin(a) * r * 0.21;
      ctx.fillStyle = hexToRgba(rimColor, 0.75);
      ctx.beginPath();
      ctx.arc(px, py, r * 0.032, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  if (evo >= 3) {
    // Stage 3: radiant lotus altar petals beneath feet
    for (const px of [-0.46, -0.24, 0, 0.24, 0.46]) {
      ctx.beginPath();
      ctx.moveTo(r * px * 0.7, r * 0.06);
      ctx.quadraticCurveTo(
        r * (px - 0.12),
        -r * 0.1,
        r * px,
        -r * (0.16 - Math.abs(px) * 0.09),
      );
      ctx.quadraticCurveTo(r * (px + 0.12), -r * 0.1, r * px * 0.7, r * 0.06);
      ctx.closePath();
      ctx.fillStyle = hexToRgba(px === 0 ? GOLD_RIM : visual.accentColor, 0.36);
      ctx.fill();
      ctx.strokeStyle = hexToRgba(rimColor, 0.58);
      ctx.lineWidth = strokeW * 0.7;
      ctx.stroke();
    }
  }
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
  skin: BeastSkin = 'classic',
  evo: EvolutionStage = 1,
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
    grad.addColorStop(1, layer === 0 ? accent : pickSkinTone(skin, GOLD_RIM, '#fff9d6', '#e34234'));
    ctx.fillStyle = grad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.78, layer === 1, skin, evo);
  }
  // Fine Gongbi feather vane lines
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.35);
  ctx.lineWidth = strokeW * 0.42;
  for (let f = 1; f <= 3; f++) {
    ctx.beginPath();
    ctx.moveTo(span * 0.14 * f, -span * 0.04);
    ctx.quadraticCurveTo(span * (0.28 + f * 0.14), -span * 0.22 + flap * 0.5, span * (0.36 + f * 0.18), -span * 0.08 + flap * 0.6);
    ctx.stroke();
  }
  ctx.restore();
}

function drawConstellationStars(
  ctx: CanvasRenderingContext2D,
  r: number,
  pts: [number, number][],
  strokeW: number,
  color: string,
): void {
  ctx.save();
  ctx.strokeStyle = hexToRgba(color, 0.62);
  ctx.lineWidth = strokeW * 0.55;
  ctx.beginPath();
  pts.forEach(([sx, sy], idx) => {
    if (idx === 0) ctx.moveTo(r * sx, r * sy);
    else ctx.lineTo(r * sx, r * sy);
  });
  ctx.stroke();

  ctx.fillStyle = '#fff6cc';
  for (const [sx, sy] of pts) {
    ctx.beginPath();
    ctx.arc(r * sx, r * sy, r * 0.028, 0, Math.PI * 2);
    ctx.fill();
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
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const wave = Math.sin(time * 3.1) * r * 0.055;
  const isZhulong = templateId === 'zhulong';
  const isYinglong = templateId === 'yinglong';
  const isQinglong = templateId === 'qinglong';

  // Yinglong golden celestial wings; or evo >= 2 aura wings
  if (isYinglong || evo >= 2) {
    const wingPrimary = isYinglong
      ? pickSkinTone(skin, '#d49a2a', visual.primaryColor, visual.secondaryColor)
      : visual.secondaryColor;
    const wingAccent = isYinglong
      ? pickSkinTone(skin, '#fff1a6', '#fff9d6', '#e34234')
      : visual.accentColor;
    drawFeatheredWing(
      ctx,
      -r * 0.12,
      -r * 0.14,
      r * ((isYinglong ? 0.96 : 0.8) + evo * 0.08),
      -1,
      wave,
      wingPrimary,
      wingAccent,
      strokeW,
      skin,
      evo,
    );
    if (isYinglong) {
      drawFeatheredWing(
        ctx,
        r * 0.06,
        -r * 0.18,
        r * (0.76 + evo * 0.06),
        1,
        wave * 0.7,
        wingAccent,
        GOLD_RIM,
        strokeW,
        skin,
        evo,
      );
    }
  }

  // Qinglong: Eastern Azure Dragon wood-spirit star orbital track & emerald leaves
  if (isQinglong) {
    ctx.save();
    ctx.rotate(-0.25);
    ctx.strokeStyle = hexToRgba(pickSkinTone(skin, '#7bf5b8', '#ffe49c', '#e34234'), 0.45);
    ctx.lineWidth = strokeW * 0.65;
    ctx.beginPath();
    ctx.ellipse(0, 0, r * 0.96, r * 0.48, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
    drawConstellationStars(
      ctx,
      r,
      [
        [-0.72, -0.35],
        [-0.46, -0.58],
        [-0.12, -0.68],
        [0.24, -0.56],
      ],
      strokeW,
      pickSkinTone(skin, '#9cf5c8', GOLD_RIM, '#e34234'),
    );
    for (let lf = 0; lf < 3; lf++) {
      const a = time * 1.4 + lf * 2.1;
      const lx = Math.cos(a) * r * 0.78;
      const ly = Math.sin(a) * r * 0.42;
      ctx.fillStyle = pickSkinTone(skin, '#6ce3a4', '#ffe49c', '#e34234');
      ctx.beginPath();
      ctx.ellipse(lx, ly, r * 0.05, r * 0.024, a, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Zhulong: solar-lunar cosmic ring behind Mount Zhong deity dragon
  if (isZhulong) {
    ctx.save();
    ctx.translate(r * 0.14, -r * 0.24);
    const sunGrad = ctx.createRadialGradient(-r * 0.24, -r * 0.06, 0, -r * 0.24, -r * 0.06, r * 0.44);
    sunGrad.addColorStop(0, '#fff9d6');
    sunGrad.addColorStop(0.45, pickSkinTone(skin, '#ff7b36', '#ffd466', '#e34234'));
    sunGrad.addColorStop(1, 'rgba(255,90,30,0)');
    ctx.fillStyle = sunGrad;
    ctx.beginPath();
    ctx.arc(-r * 0.24, -r * 0.06, r * 0.44, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = 'rgba(255, 224, 150, 0.82)';
    ctx.lineWidth = strokeW * 0.85;
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.54, -Math.PI * 0.75, Math.PI * 0.25);
    ctx.stroke();

    ctx.strokeStyle = 'rgba(130, 215, 255, 0.78)';
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.44, Math.PI * 0.25, Math.PI * 1.25);
    ctx.stroke();
    ctx.restore();
  }

  // Sinuous S-curved serpentine dragon body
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
  strokeInkAndGold(ctx, strokeW, evo >= 1, skin, evo);

  // Belly golden-ivory scale bands
  ctx.strokeStyle = hexToRgba(pickSkinTone(skin, GOLD_RIM, '#fff9d6', '#e34234'), 0.6);
  ctx.lineWidth = strokeW * 0.55;
  const scalePts: [number, number][] = [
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

  // Dorsal spine/flame fins
  const spinePts: [number, number][] = [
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
    strokeInkAndGold(ctx, strokeW * 0.5, false, skin, evo);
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
  ctx.strokeStyle = pickSkinTone(skin, GOLD_RIM, '#fff4b8', '#dce2ea');
  ctx.lineWidth = strokeW * 1.15;
  ctx.beginPath();
  ctx.moveTo(r * 0.04, -r * 0.46);
  ctx.quadraticCurveTo(-r * 0.14, -r * 0.84 * hornScale, -r * 0.34, -r * 0.9 * hornScale);
  ctx.moveTo(-r * 0.12, -r * 0.72 * hornScale);
  ctx.lineTo(-r * 0.06, -r * 0.92 * hornScale);
  ctx.moveTo(r * 0.18, -r * 0.46);
  ctx.quadraticCurveTo(r * 0.1, -r * 0.82 * hornScale, -r * 0.06, -r * 0.94 * hornScale);
  ctx.stroke();

  // Sculpted dragon head
  ctx.beginPath();
  ctx.moveTo(-r * 0.02, -r * 0.46);
  ctx.lineTo(r * 0.26, -r * 0.56);
  ctx.lineTo(r * 0.56, -r * 0.38);
  ctx.quadraticCurveTo(r * 0.62, -r * 0.24, r * 0.42, -r * 0.18);
  ctx.lineTo(r * 0.16, -r * 0.2);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Flowing whiskers (Yinglong crackles with lightning arcs)
  ctx.strokeStyle = isYinglong
    ? pickSkinTone(skin, '#7bf0ff', '#fff9c4', '#e34234')
    : visual.accentColor;
  ctx.lineWidth = strokeW * 0.68;
  ctx.beginPath();
  ctx.moveTo(r * 0.5, -r * 0.32);
  if (isYinglong) {
    ctx.lineTo(r * 0.68, -r * 0.42 + wave);
    ctx.lineTo(r * 0.78, -r * 0.28 - wave);
    ctx.lineTo(r * 0.92, -r * 0.35 + wave);
  } else {
    ctx.bezierCurveTo(r * 0.78, -r * 0.46 + wave, r * 0.88, -r * 0.14 - wave, r * 0.72, -r * 0.02);
  }
  ctx.moveTo(r * 0.44, -r * 0.22);
  ctx.bezierCurveTo(r * 0.72, -r * 0.04 - wave, r * 0.78, r * 0.2 + wave, r * 0.58, r * 0.26);
  ctx.stroke();

  // Zhulong: blazing Sun Orb held right inside/before jaws (衔耀眼日轮); others: floating dragon pearl
  const pearlR = isZhulong ? r * 0.15 : r * 0.095;
  const px = isZhulong ? r * 0.58 : r * 0.54;
  const py = isZhulong ? -r * 0.22 : r * 0.05 + wave * 0.5;
  const pearlGrad = ctx.createRadialGradient(px - pearlR * 0.25, py - pearlR * 0.25, 0, px, py, pearlR * 1.45);
  pearlGrad.addColorStop(0, '#ffffff');
  pearlGrad.addColorStop(0.45, isZhulong ? '#ffcf56' : visual.accentColor);
  pearlGrad.addColorStop(1, hexToRgba(visual.auraColor, 0));
  ctx.fillStyle = pearlGrad;
  ctx.beginPath();
  ctx.arc(px, py, pearlR * 1.45, 0, Math.PI * 2);
  ctx.fill();

  if (isZhulong) {
    ctx.strokeStyle = '#fff5bd';
    ctx.lineWidth = strokeW * 0.5;
    ctx.beginPath();
    ctx.arc(px, py, pearlR * 0.92, 0, Math.PI * 2);
    ctx.stroke();
  }

  drawEye(
    ctx,
    r * 0.28,
    -r * 0.39,
    r * 0.068,
    r * 0.044,
    isZhulong ? '#fff280' : visual.accentColor,
    state === 'attack' || state === 'ult',
    isZhulong,
    skin,
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.15, -r * 0.48, r, visual.accentColor, evo);
}

function drawFoxMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const isJiuweihu = templateId === 'jiuweihu';
  const tailCount = isJiuweihu
    ? 9
    : evo === 0
      ? 3
      : evo === 1
        ? 5
        : evo === 2
          ? 7
          : 9;

  // Radiant fanning nine-tails with gradient flame tips
  const fanSpan = isJiuweihu ? 1.85 + evo * 0.1 : 1.75;
  const tailScale = isJiuweihu ? 0.88 + evo * 0.05 : 1;
  for (let i = 0; i < tailCount; i++) {
    const norm = i / (tailCount - 1) - 0.5;
    const sway = Math.sin(time * 2.8 + i * 0.65) * 0.075;
    ctx.save();
    ctx.translate(-r * 0.16, r * 0.24);
    ctx.rotate(norm * fanSpan - 0.62 + sway);
    ctx.scale(tailScale, tailScale);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(-r * 0.34, -r * 0.36, -r * 0.78, -r * 0.24, -r * 1.0, -r * 0.04);
    ctx.bezierCurveTo(-r * 0.78, r * 0.22, -r * 0.32, r * 0.2, 0, r * 0.08);
    ctx.closePath();
    const tailGrad = ctx.createLinearGradient(0, 0, -r * 1.0, 0);
    tailGrad.addColorStop(0, visual.secondaryColor);
    tailGrad.addColorStop(0.5, visual.primaryColor);
    tailGrad.addColorStop(0.82, visual.accentColor);
    tailGrad.addColorStop(1, '#fff9e8');
    ctx.fillStyle = tailGrad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.66, true, skin, evo);

    ctx.fillStyle = hexToRgba(visual.accentColor, 0.55);
    ctx.beginPath();
    ctx.arc(-r * 0.96, -r * 0.04, r * 0.058, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  // Graceful arched vulpine silhouette
  ctx.beginPath();
  ctx.moveTo(-r * 0.34, r * 0.34);
  ctx.bezierCurveTo(-r * 0.3, -r * 0.08, r * 0.14, -r * 0.16, r * 0.3, r * 0.08);
  ctx.bezierCurveTo(r * 0.36, r * 0.34, r * 0.08, r * 0.46, -r * 0.34, r * 0.34);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Slender forepaws
  ctx.strokeStyle = visual.primaryColor;
  ctx.lineWidth = strokeW * 1.35;
  ctx.beginPath();
  ctx.moveTo(r * 0.14, r * 0.26);
  ctx.lineTo(r * 0.22, r * 0.48);
  ctx.moveTo(r * 0.02, r * 0.28);
  ctx.lineTo(r * 0.08, r * 0.5);
  ctx.stroke();

  // Silky chest ruff
  ctx.beginPath();
  ctx.moveTo(r * 0.06, -r * 0.08);
  ctx.quadraticCurveTo(r * 0.38, r * 0.08, r * 0.16, r * 0.36);
  ctx.quadraticCurveTo(-r * 0.04, r * 0.22, r * 0.06, -r * 0.08);
  ctx.fillStyle = pickSkinTone(skin, '#fff5e2', '#fff7cc', '#f2f5fa');
  ctx.fill();

  // Tall pointed fox ears
  for (const offset of [-0.14, 0.1]) {
    ctx.beginPath();
    ctx.moveTo(r * (0.02 + offset), -r * 0.26);
    ctx.lineTo(r * (-0.04 + offset * 1.4), -r * 0.72);
    ctx.lineTo(r * (0.22 + offset), -r * 0.3);
    ctx.closePath();
    ctx.fillStyle = visual.primaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.8, true, skin, evo);
  }

  // Sculpted sleek fox head
  ctx.beginPath();
  ctx.moveTo(-r * 0.06, -r * 0.26);
  ctx.quadraticCurveTo(r * 0.2, -r * 0.44, r * 0.5, -r * 0.14);
  ctx.quadraticCurveTo(r * 0.24, r * 0.04, -r * 0.02, -r * 0.08);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Jiuweihu iconic forehead demon-petal sigil (额心妖印)
  if (isJiuweihu) {
    ctx.save();
    ctx.translate(r * 0.18, -r * 0.31);
    ctx.fillStyle = pickSkinTone(skin, '#ff4d88', '#fff5b0', '#e34234');
    ctx.beginPath();
    ctx.moveTo(0, -r * 0.065);
    ctx.quadraticCurveTo(r * 0.045, 0, 0, r * 0.065);
    ctx.quadraticCurveTo(-r * 0.045, 0, 0, -r * 0.065);
    ctx.fill();
    ctx.restore();
  }

  // Floating fox-fire spirit orb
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
    false,
    skin,
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.14, -r * 0.34, r, visual.accentColor, evo);
}

function drawWhaleMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  _templateId?: string,
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.035);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const flap = Math.sin(time * 2.5) * r * 0.095;

  drawCloudSwirl(ctx, -r * 0.2, r * 0.44, r * 0.88, visual.accentColor);
  drawCloudSwirl(ctx, r * 0.25, r * 0.42, r * 0.68, visual.auraColor);

  // Sweeping Kunpeng cosmic star-sea dual wings
  const span = r * (0.72 + evo * 0.12);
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
    skin,
    evo,
  );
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
    skin,
    evo,
  );

  // Starfield sparkles on Kunpeng wings (星海双翼)
  drawConstellationStars(
    ctx,
    r,
    [
      [-0.55, -0.45],
      [-0.36, -0.34],
      [0.42, -0.42],
      [0.62, -0.28],
    ],
    strokeW,
    pickSkinTone(skin, '#9ef0ff', '#fff9d0', '#e34234'),
  );

  // Massive crescent leviathan tail fluke
  ctx.beginPath();
  ctx.moveTo(-r * 0.42, r * 0.08);
  ctx.bezierCurveTo(-r * 0.72, -r * 0.24, -r * 0.98, -r * 0.46 + flap * 0.35, -r * 1.0, -r * 0.22);
  ctx.quadraticCurveTo(-r * 0.72, r * 0.04, -r * 0.96, r * 0.36);
  ctx.quadraticCurveTo(-r * 0.64, r * 0.24, -r * 0.42, r * 0.16);
  ctx.closePath();
  ctx.fillStyle = visual.secondaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Arched Kun-whale body
  ctx.beginPath();
  ctx.moveTo(-r * 0.52, r * 0.12);
  ctx.bezierCurveTo(-r * 0.42, -r * 0.46, r * 0.22, -r * 0.58, r * 0.66, -r * 0.12);
  ctx.quadraticCurveTo(r * 0.74, r * 0.06, r * 0.56, r * 0.22);
  ctx.bezierCurveTo(r * 0.24, r * 0.36, -r * 0.24, r * 0.3, -r * 0.52, r * 0.12);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Dorsal crest fin
  ctx.beginPath();
  ctx.moveTo(-r * 0.16, -r * 0.32);
  ctx.quadraticCurveTo(-r * 0.26, -r * (0.56 + evo * 0.04), -r * 0.44, -r * 0.46);
  ctx.quadraticCurveTo(-r * 0.28, -r * 0.24, -r * 0.04, -r * 0.28);
  ctx.closePath();
  ctx.fillStyle = visual.accentColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.75, true, skin, evo);

  // Beidou constellation stars along back
  drawConstellationStars(
    ctx,
    r,
    [
      [-0.24, -0.14],
      [-0.08, -0.22],
      [0.1, -0.24],
      [0.24, -0.16],
      [0.14, -0.06],
    ],
    strokeW,
    GOLD_RIM,
  );

  // Belly grooves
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
  strokeInkAndGold(ctx, strokeW * 0.82, true, skin, evo);

  drawEye(
    ctx,
    r * 0.44,
    -r * 0.06,
    r * 0.058,
    r * 0.045,
    '#fff6ce',
    state === 'attack' || state === 'ult',
    false,
    skin,
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.28, -r * 0.24, r, GOLD_RIM, evo);
}

function drawBirdMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const flap = Math.sin(time * 4.2) * r * 0.11;
  const isZhuque = templateId === 'zhuque';
  const isChongming = templateId === 'chongmingniao';
  const isBifang = templateId === 'bifang';
  const isJingwei = templateId === 'jingwei';
  const isQinyuan = templateId === 'qinyuan';

  if (isQinyuan) {
    // Qinyuan: segmented wasp-like toxic tail abdomen & venomous stinger (蜂形毒尾赤鸟)
    ctx.save();
    ctx.translate(-r * 0.12, r * 0.12);
    for (let seg = 0; seg < 4; seg++) {
      const sx = -r * (0.18 + seg * 0.15);
      const sy = r * (0.04 + Math.sin(seg * 0.8) * 0.08);
      const sr = r * (0.14 - seg * 0.02);
      ctx.beginPath();
      ctx.ellipse(sx, sy, sr, sr * 0.72, -0.35, 0, Math.PI * 2);
      ctx.fillStyle = seg % 2 === 0 ? visual.secondaryColor : pickSkinTone(skin, '#d9ff4d', '#fff1a6', '#e34234');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.65, true, skin, evo);
    }
    // Sharp barbed stinger
    ctx.beginPath();
    ctx.moveTo(-r * 0.7, r * 0.08);
    ctx.lineTo(-r * 0.94, -r * 0.04);
    ctx.lineTo(-r * 0.66, r * 0.16);
    ctx.closePath();
    ctx.fillStyle = pickSkinTone(skin, '#b7f763', '#ffe49c', '#e34234');
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.6, false, skin, evo);
    ctx.restore();
  } else {
    // Flowing phoenix / crane tail ribbons
    const tailCount = isZhuque ? 5 + evo : isJingwei ? 2 + Math.min(2, evo) : 3 + evo;
    for (let i = 0; i < tailCount; i++) {
      const off = (i - (tailCount - 1) / 2) * r * 0.13;
      ctx.beginPath();
      ctx.moveTo(-r * 0.12, r * 0.14);
      ctx.bezierCurveTo(
        -r * 0.52,
        r * 0.34 + off,
        -r * 0.76,
        -r * 0.14 + off + flap * 0.4,
        -r * (isZhuque ? 1.06 : 0.94),
        r * 0.2 + off,
      );
      ctx.strokeStyle = i % 2 === 0 ? visual.accentColor : visual.primaryColor;
      ctx.lineWidth = strokeW * (isZhuque ? 1.6 : 1.35);
      ctx.stroke();

      ctx.fillStyle = isZhuque
        ? pickSkinTone(skin, '#ff8a36', '#fff2a6', '#e34234')
        : GOLD_RIM;
      ctx.beginPath();
      ctx.arc(-r * (isZhuque ? 1.06 : 0.94), r * 0.2 + off, r * (isZhuque ? 0.068 : 0.052), 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Zhuque: blazing Nanming fire aura behind wings
  if (isZhuque) {
    const fireGlow = ctx.createRadialGradient(0, 0, r * 0.1, 0, 0, r * 0.92);
    fireGlow.addColorStop(0, hexToRgba('#ffcf56', 0.32));
    fireGlow.addColorStop(1, 'rgba(255, 80, 20, 0)');
    ctx.fillStyle = fireGlow;
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.92, 0, Math.PI * 2);
    ctx.fill();
  }

  // Spread feathered wings
  const span = r * ((isJingwei ? 0.64 : 0.78) + evo * 0.08);
  drawFeatheredWing(ctx, -r * 0.04, -r * 0.06, span, -1, flap, visual.secondaryColor, visual.accentColor, strokeW, skin, evo);
  drawFeatheredWing(ctx, r * 0.06, -r * 0.06, span, 1, flap, visual.primaryColor, visual.accentColor, strokeW, skin, evo);

  // Bird body
  ctx.beginPath();
  ctx.ellipse(0, r * 0.05, r * (isJingwei ? 0.19 : 0.23), r * (isJingwei ? 0.24 : 0.29), 0.2, 0, Math.PI * 2);
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Bifang: single crane leg; Jingwei: twin red feet over sea waves
  if (isBifang) {
    ctx.strokeStyle = pickSkinTone(skin, '#ff8e53', GOLD_RIM, '#e34234');
    ctx.lineWidth = strokeW * 1.15;
    ctx.beginPath();
    ctx.moveTo(0, r * 0.3);
    ctx.lineTo(-r * 0.04, r * 0.62);
    ctx.moveTo(-r * 0.04, r * 0.62);
    ctx.lineTo(r * 0.09, r * 0.66);
    ctx.moveTo(-r * 0.04, r * 0.62);
    ctx.lineTo(-r * 0.14, r * 0.66);
    ctx.stroke();
  } else if (isJingwei) {
    ctx.strokeStyle = pickSkinTone(skin, '#ff5c52', GOLD_RIM, '#e34234');
    ctx.lineWidth = strokeW * 0.95;
    for (const fx of [-0.07, 0.07]) {
      ctx.beginPath();
      ctx.moveTo(r * fx, r * 0.26);
      ctx.lineTo(r * fx, r * 0.5);
      ctx.lineTo(r * (fx + 0.08), r * 0.53);
      ctx.stroke();
    }
    drawCloudSwirl(ctx, 0, r * 0.56, r * 0.72, '#5aa9e6');
  }

  // Crown plumage (Chongming has golden phoenix halo; Jingwei has patterned floral crest)
  if (isChongming) {
    ctx.strokeStyle = pickSkinTone(skin, '#ffd966', '#fff8d6', '#e34234');
    ctx.lineWidth = strokeW * 0.8;
    ctx.beginPath();
    ctx.arc(r * 0.14, -r * 0.28, r * 0.28, -Math.PI * 0.9, Math.PI * 0.1);
    ctx.stroke();
  }
  ctx.strokeStyle = isJingwei ? pickSkinTone(skin, '#ff8a80', GOLD_RIM, '#e34234') : visual.accentColor;
  ctx.lineWidth = strokeW * 1.15;
  ctx.beginPath();
  ctx.moveTo(r * 0.08, -r * 0.34);
  ctx.quadraticCurveTo(-r * 0.14, -r * 0.74, -r * 0.36, -r * 0.64);
  ctx.moveTo(r * 0.14, -r * 0.32);
  ctx.quadraticCurveTo(0, -r * 0.7, -r * 0.18, -r * 0.8);
  ctx.stroke();

  // Head & beak (Jingwei has crisp white beak; Bifang slender crane neck/beak)
  ctx.beginPath();
  ctx.arc(r * 0.14, -r * 0.28, r * (isJingwei ? 0.145 : 0.155), 0, Math.PI * 2);
  ctx.fillStyle = visual.primaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  if (isJingwei) {
    // Floral head markings (文首)
    ctx.fillStyle = pickSkinTone(skin, '#ff948a', '#fff6cc', '#e34234');
    ctx.beginPath();
    ctx.arc(r * 0.09, -r * 0.35, r * 0.042, 0, Math.PI * 2);
    ctx.arc(r * 0.17, -r * 0.38, r * 0.032, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.beginPath();
  ctx.moveTo(r * 0.26, -r * 0.32);
  ctx.lineTo(r * (isBifang ? 0.56 : 0.5), -r * 0.24);
  ctx.lineTo(r * 0.26, -r * 0.18);
  ctx.closePath();
  ctx.fillStyle = isJingwei ? '#fffcf2' : GOLD_RIM;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.65, false, skin, evo);

  // Jingwei holds a twig/pebble in beak; Bifang holds a glowing flame orb in beak
  if (isJingwei) {
    ctx.strokeStyle = '#a67642';
    ctx.lineWidth = strokeW * 0.7;
    ctx.beginPath();
    ctx.moveTo(r * 0.4, -r * 0.22);
    ctx.lineTo(r * 0.64, -r * 0.12);
    ctx.stroke();
    ctx.fillStyle = '#7bf5a8';
    ctx.beginPath();
    ctx.ellipse(r * 0.62, -r * 0.14, r * 0.055, r * 0.028, -0.4, 0, Math.PI * 2);
    ctx.fill();
  } else if (isBifang) {
    const fGrad = ctx.createRadialGradient(r * 0.56, -r * 0.22, 0, r * 0.56, -r * 0.22, r * 0.14);
    fGrad.addColorStop(0, '#fffce0');
    fGrad.addColorStop(0.5, '#ff6a33');
    fGrad.addColorStop(1, 'rgba(255, 100, 40, 0)');
    ctx.fillStyle = fGrad;
    ctx.beginPath();
    ctx.arc(r * 0.56, -r * 0.22, r * 0.14, 0, Math.PI * 2);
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
    skin,
  );
  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.12, -r * 0.4, r, visual.accentColor, evo);
}

function drawTigerMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const tailWag = Math.sin(time * 3.4) * r * 0.09;
  const isQiongqi = templateId === 'qiongqi';
  const isLuwu = templateId === 'luwu';
  const isBaihu = templateId === 'baihu';

  // Qiongqi demon wings (bat/fiend style); or evo >= 2 war-tiger wings
  if (isQiongqi || evo >= 2) {
    drawFeatheredWing(
      ctx,
      -r * 0.08,
      -r * 0.16,
      r * ((isQiongqi ? 0.88 : 0.72) + evo * 0.07),
      -1,
      tailWag * 0.5,
      isQiongqi ? pickSkinTone(skin, '#3f225c', visual.secondaryColor, '#1b2029') : visual.secondaryColor,
      isQiongqi ? pickSkinTone(skin, '#e05a47', '#fff1a6', '#e34234') : visual.accentColor,
      strokeW,
      skin,
      evo,
    );
  }

  // Luwu nine-tails (九尾) vs single muscular striped tiger tail
  const tails = isLuwu ? 9 : 1;
  for (let i = 0; i < tails; i++) {
    const spread = tails === 1 ? 0 : (i / (tails - 1) - 0.5) * 1.15;
    ctx.save();
    ctx.translate(-r * 0.42, r * 0.16);
    ctx.rotate(spread);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(-r * 0.42, -r * 0.04, -r * 0.52, -r * 0.54 + tailWag, -r * 0.28, -r * 0.64 + tailWag);
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * (tails > 1 ? 1.55 : 2.6);
    ctx.stroke();
    ctx.strokeStyle = i % 2 === 0 ? visual.primaryColor : visual.accentColor;
    ctx.lineWidth = strokeW * (tails > 1 ? 1.0 : 1.85);
    ctx.stroke();
    ctx.restore();
  }

  // Rear haunch & leg
  ctx.strokeStyle = visual.secondaryColor;
  ctx.lineWidth = strokeW * 2.1;
  ctx.beginPath();
  ctx.moveTo(-r * 0.32, r * 0.2);
  ctx.lineTo(-r * 0.48, r * 0.48);
  ctx.stroke();

  // Arched muscular torso
  ctx.beginPath();
  ctx.moveTo(-r * 0.5, r * 0.18);
  ctx.bezierCurveTo(-r * 0.38, -r * 0.24, r * 0.14, -r * 0.26, r * 0.34, -r * 0.04);
  ctx.bezierCurveTo(r * 0.42, r * 0.18, r * 0.22, r * 0.32, -r * 0.18, r * 0.28);
  ctx.quadraticCurveTo(-r * 0.38, r * 0.3, -r * 0.5, r * 0.18);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Baihu: golden-engraved war armor plate on chest & shoulder (金纹战甲)
  if (isBaihu) {
    ctx.beginPath();
    ctx.moveTo(r * 0.02, -r * 0.16);
    ctx.lineTo(r * 0.32, -r * 0.05);
    ctx.lineTo(r * 0.24, r * 0.22);
    ctx.lineTo(-r * 0.08, r * 0.14);
    ctx.closePath();
    ctx.fillStyle = pickSkinTone(skin, '#d9b55c', '#fff4b8', '#7d8896');
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.72, true, skin, evo);
  }

  // Forelegs & golden claws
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

  if (isLuwu) {
    // Luwu: stern crowned Kunlun human face (人面虎身)
    ctx.beginPath();
    ctx.arc(r * 0.34, -r * 0.2, r * 0.18, 0, Math.PI * 2);
    ctx.fillStyle = pickSkinTone(skin, '#f5d7b0', '#ffe49c', '#dde3eb');
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true, skin, evo);
    // Golden crown & flowing beard
    ctx.beginPath();
    ctx.moveTo(r * 0.2, -r * 0.34);
    ctx.lineTo(r * 0.34, -r * 0.52);
    ctx.lineTo(r * 0.48, -r * 0.34);
    ctx.closePath();
    ctx.fillStyle = GOLD_RIM;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.65, false, skin, evo);
    drawEye(ctx, r * 0.28, -r * 0.22, r * 0.038, r * 0.028, visual.accentColor, true, false, skin);
    drawEye(ctx, r * 0.41, -r * 0.22, r * 0.038, r * 0.028, visual.accentColor, true, false, skin);
  } else {
    // Fierce sculpted tiger head & snarling jaw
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
    strokeInkAndGold(ctx, strokeW, true, skin, evo);

    // White fangs
    ctx.fillStyle = '#fff5dc';
    ctx.beginPath();
    ctx.moveTo(r * 0.46, -r * 0.05);
    ctx.lineTo(r * 0.5, r * 0.04);
    ctx.lineTo(r * 0.54, -r * 0.05);
    ctx.fill();

    // Pointed tiger ears (Qiongqi gets demon horns too)
    for (const ex of [0.1, 0.3]) {
      ctx.beginPath();
      ctx.moveTo(r * ex, -r * 0.36);
      ctx.lineTo(r * (ex - 0.05), -r * 0.56);
      ctx.lineTo(r * (ex + 0.1), -r * 0.36);
      ctx.closePath();
      ctx.fillStyle = visual.secondaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.75, true, skin, evo);
    }

    // Bold tiger stripes & forehead 「王」 glyph
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * 0.95;
    for (let i = 0; i < 4; i++) {
      const sx = -r * 0.32 + i * r * 0.14;
      ctx.beginPath();
      ctx.moveTo(sx, -r * 0.1);
      ctx.quadraticCurveTo(sx + r * 0.04, r * 0.06, sx - r * 0.02, r * 0.22);
      ctx.stroke();
    }
    ctx.strokeStyle = isBaihu ? pickSkinTone(skin, '#f2b84b', '#fff5b8', '#e34234') : INK_DARK;
    ctx.beginPath();
    ctx.moveTo(r * 0.24, -r * 0.36);
    ctx.lineTo(r * 0.36, -r * 0.36);
    ctx.moveTo(r * 0.26, -r * 0.3);
    ctx.lineTo(r * 0.34, -r * 0.3);
    ctx.moveTo(r * 0.24, -r * 0.24);
    ctx.lineTo(r * 0.36, -r * 0.24);
    ctx.moveTo(r * 0.3, -r * 0.36);
    ctx.lineTo(r * 0.3, -r * 0.24);
    ctx.stroke();

    drawEye(
      ctx,
      r * 0.38,
      -r * 0.2,
      r * 0.064,
      r * 0.04,
      visual.accentColor,
      state === 'attack' || state === 'ult',
      false,
      skin,
    );
  }

  if (evo >= 1) drawEvolutionCrest(ctx, r * 0.3, -r * 0.42, r, visual.accentColor, evo);
}

function drawTurtleMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  _templateId?: string,
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const sway = Math.sin(time * 2.6) * r * 0.06;

  // Xuanwu Dark-Water Rune Disc (玄水阵盘) behind tortoise
  ctx.save();
  ctx.rotate(-time * 0.45);
  ctx.strokeStyle = hexToRgba(pickSkinTone(skin, '#7be3c8', '#ffe49c', '#e34234'), 0.45);
  ctx.lineWidth = strokeW * 0.72;
  ctx.beginPath();
  ctx.arc(0, 0, r * 0.78, 0, Math.PI * 2);
  ctx.stroke();
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2;
    ctx.beginPath();
    ctx.arc(Math.cos(a) * r * 0.78, Math.sin(a) * r * 0.78, r * 0.05, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.restore();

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

  drawEye(ctx, -r * 0.3, -r * 0.66 + sway, r * 0.045, r * 0.036, '#ffe699', true, false, skin);

  // Domed armored carapace
  ctx.beginPath();
  ctx.arc(0, r * 0.14, r * 0.5, Math.PI, 0);
  ctx.quadraticCurveTo(r * 0.5, r * 0.34, 0, r * 0.36);
  ctx.quadraticCurveTo(-r * 0.5, r * 0.34, -r * 0.5, r * 0.14);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Hexagonal Bagua shell rune etchings
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.78);
  ctx.lineWidth = strokeW * 0.68;
  ctx.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI) / 3;
    const px = Math.cos(a) * r * 0.22;
    const py = -r * 0.02 + Math.sin(a) * r * 0.16;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.stroke();

  for (const lx of [-r * 0.32, r * 0.18]) {
    traceRoundedRect(ctx, lx, r * 0.28, r * 0.18, r * 0.22, r * 0.05);
    ctx.fillStyle = visual.secondaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.8, false, skin, evo);
  }

  // Tortoise dragon-head
  ctx.beginPath();
  ctx.ellipse(r * 0.54, r * 0.08, r * 0.21, r * 0.15, -0.15, 0, Math.PI * 2);
  ctx.fillStyle = visual.primaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  drawEye(
    ctx,
    r * 0.6,
    r * 0.04,
    r * 0.054,
    r * 0.042,
    visual.accentColor,
    state === 'attack' || state === 'ult',
    false,
    skin,
  );
  if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.04, r, visual.accentColor, evo);
}

function drawFiendMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.036);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const pulse = Math.sin(time * 3.8) * r * 0.04;
  const isHundun = templateId === 'hundun';
  const isDijiang = templateId === 'dijiang';
  const isTaowu = templateId === 'taowu';

  // Hundun & Dijiang: iconic 6-legged, 4-winged faceless primordial sac!
  if (isHundun || isDijiang) {
    const flap = Math.sin(time * 3.6) * r * 0.08;
    // Four wings (upper & lower pairs)
    for (let i = 0; i < 2; i++) {
      const yOff = (i === 0 ? -1 : 1) * r * 0.14;
      drawFeatheredWing(ctx, -r * 0.2, yOff, r * (0.76 - i * 0.12), -1, flap, visual.secondaryColor, visual.accentColor, strokeW, skin, evo);
      drawFeatheredWing(ctx, r * 0.2, yOff, r * (0.76 - i * 0.12), 1, flap, visual.primaryColor, GOLD_RIM, strokeW, skin, evo);
    }

    // Six nimble legs underneath (六足)
    ctx.strokeStyle = visual.accentColor;
    ctx.lineWidth = strokeW * 1.15;
    for (let leg = 0; leg < 6; leg++) {
      const lx = (leg - 2.5) * r * 0.13;
      ctx.beginPath();
      ctx.moveTo(lx * 0.7, r * 0.34);
      ctx.quadraticCurveTo(lx * 1.1, r * 0.48, lx * 1.25, r * 0.58);
      ctx.stroke();
    }

    // Spherical cinnabar/chaos body without normal eyes (无面红囊)
    ctx.beginPath();
    ctx.arc(0, 0, r * (0.4 + evo * 0.03), 0, Math.PI * 2);
    ctx.fillStyle = bodyGrad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true, skin, evo);

    if (isDijiang) {
      // Dijiang musical-rhythm rings (乐律环)
      ctx.save();
      ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.75);
      ctx.lineWidth = strokeW * 0.72;
      ctx.beginPath();
      ctx.ellipse(0, 0, r * 0.68, r * 0.24, 0.35, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.ellipse(0, 0, r * 0.68, r * 0.24, -0.35, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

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

    if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.28, r, visual.accentColor, evo);
    return;
  }

  // Taowu: ferocious tiger-bodied, human-faced beast with long spiked tail (虎身人面长尾凶相)
  if (isTaowu) {
    // Long spiked tail whipping behind
    ctx.beginPath();
    ctx.moveTo(-r * 0.38, r * 0.16);
    ctx.bezierCurveTo(-r * 0.84, r * 0.1, -r * 0.96, -r * 0.42, -r * 0.62, -r * 0.62);
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * 2.5;
    ctx.stroke();
    ctx.strokeStyle = visual.accentColor;
    ctx.lineWidth = strokeW * 1.7;
    ctx.stroke();

    // Tiger-striped body
    ctx.beginPath();
    ctx.ellipse(-r * 0.08, r * 0.16, r * 0.44, r * 0.24, -0.1, 0, Math.PI * 2);
    ctx.fillStyle = bodyGrad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true, skin, evo);
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * 0.9;
    for (const sx of [-0.28, -0.12, 0.04]) {
      ctx.beginPath();
      ctx.moveTo(r * sx, 0);
      ctx.lineTo(r * (sx - 0.04), r * 0.3);
      ctx.stroke();
    }

    // Grim human-like scowling head with wild boar tusks
    ctx.beginPath();
    ctx.arc(r * 0.34, -r * 0.16, r * 0.22, 0, Math.PI * 2);
    ctx.fillStyle = pickSkinTone(skin, '#c89b6e', '#eab949', '#c2cad6');
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true, skin, evo);

    // Boar tusks
    ctx.fillStyle = '#fff5dc';
    for (const dir of [-1, 1]) {
      ctx.beginPath();
      ctx.moveTo(r * (0.34 + dir * 0.08), -r * 0.06);
      ctx.lineTo(r * (0.34 + dir * 0.18), -r * 0.2);
      ctx.lineTo(r * (0.34 + dir * 0.14), -r * 0.04);
      ctx.closePath();
      ctx.fill();
    }

    drawEye(ctx, r * 0.27, -r * 0.2, r * 0.046, r * 0.034, visual.accentColor, true, false, skin);
    drawEye(ctx, r * 0.42, -r * 0.2, r * 0.046, r * 0.034, visual.accentColor, true, false, skin);
    if (evo >= 1) drawEvolutionCrest(ctx, r * 0.34, -r * 0.4, r, visual.accentColor, evo);
    return;
  }

  // Taotie: swirling void aura + intricate bronze Taotie mask with gaping gluttonous maw (青铜饕餮贪食巨口与羊角)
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

  for (const dir of [-1, 1]) {
    ctx.beginPath();
    ctx.moveTo(dir * r * 0.22, -r * 0.12);
    ctx.bezierCurveTo(dir * r * 0.68, -r * 0.42 + pulse, dir * r * 0.78, r * 0.08, dir * r * 0.42, r * 0.32);
    ctx.closePath();
    ctx.fillStyle = visual.secondaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.8, true, skin, evo);
  }

  ctx.beginPath();
  ctx.moveTo(-r * 0.44, -r * 0.2);
  ctx.bezierCurveTo(-r * 0.22, -r * 0.48, r * 0.22, -r * 0.48, r * 0.44, -r * 0.2);
  ctx.bezierCurveTo(r * 0.52, r * 0.2, r * 0.28, r * 0.48, 0, r * 0.5);
  ctx.bezierCurveTo(-r * 0.28, r * 0.48, -r * 0.52, r * 0.2, -r * 0.44, -r * 0.2);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Gaping dark gluttonous maw in center
  ctx.beginPath();
  ctx.ellipse(0, r * 0.18, r * 0.24, r * 0.15, 0, 0, Math.PI * 2);
  ctx.fillStyle = '#0a0508';
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.7, true, skin, evo);

  // Bronze cloud-scroll engravings
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.55);
  ctx.lineWidth = strokeW * 0.55;
  for (const dir of [-1, 1]) {
    ctx.beginPath();
    ctx.arc(dir * r * 0.28, r * 0.08, r * 0.1, 0, Math.PI * 1.6);
    ctx.stroke();
  }

  // Curved bronze ram horns
  for (const dir of [-1, 1]) {
    ctx.beginPath();
    ctx.moveTo(dir * r * 0.16, -r * 0.34);
    ctx.bezierCurveTo(dir * r * 0.62, -r * 0.86, dir * r * 0.88, -r * 0.42, dir * r * 0.58, -r * 0.14);
    ctx.strokeStyle = GOLD_RIM;
    ctx.lineWidth = strokeW * (1.85 + evo * 0.25);
    ctx.stroke();
    strokeInkAndGold(ctx, strokeW * 0.6, false, skin, evo);
  }

  drawEye(ctx, -r * 0.15, -r * 0.08, r * 0.072, r * 0.048, visual.accentColor, true, false, skin);
  drawEye(ctx, r * 0.15, -r * 0.08, r * 0.072, r * 0.048, visual.accentColor, true, false, skin);
  if (evo >= 1) {
    drawEye(ctx, 0, -r * 0.26, r * 0.058, r * 0.058, '#fff4cc', state === 'attack' || state === 'ult', false, skin);
  }

  // Ivory fangs lining the maw
  ctx.fillStyle = '#fff5dc';
  for (const fx of [-r * 0.16, -r * 0.05, r * 0.05, r * 0.16]) {
    ctx.beginPath();
    ctx.moveTo(fx - r * 0.036, r * 0.25);
    ctx.lineTo(fx, r * 0.09);
    ctx.lineTo(fx + r * 0.036, r * 0.25);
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
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const isFuzhu = templateId === 'fuzhu';
  const isBaize = templateId === 'baize';
  const isQilin = templateId === 'qilin';
  const maneWave = Math.sin(time * 3.4) * r * 0.04;

  // Fuzhu treads water waves; Qilin treads blazing fire clouds
  if (isFuzhu) {
    ctx.strokeStyle = hexToRgba(pickSkinTone(skin, '#7ce2ff', '#ffe49c', '#dde3eb'), 0.72);
    ctx.lineWidth = strokeW * 0.85;
    for (let w = 0; w < 2; w++) {
      ctx.beginPath();
      ctx.ellipse(0, r * (0.48 + w * 0.07), r * (0.58 + w * 0.16), r * 0.1, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
  } else {
    drawCloudSwirl(ctx, -r * 0.28, r * 0.48, r * 0.68, isQilin ? '#ff8a33' : visual.auraColor);
    drawCloudSwirl(ctx, r * 0.26, r * 0.44, r * 0.62, visual.accentColor);
  }

  // Baize: floating unfurled ancient wisdom scroll (悬停古卷轴)
  if (isBaize) {
    const hover = Math.sin(time * 2.5) * r * 0.04;
    ctx.save();
    ctx.translate(-r * 0.58, -r * 0.34 + hover);
    ctx.rotate(-0.18);
    traceRoundedRect(ctx, -r * 0.16, -r * 0.12, r * 0.32, r * 0.24, r * 0.03);
    ctx.fillStyle = pickSkinTone(skin, '#f5ebd1', '#fff4b8', '#dce2ea');
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.65, true, skin, evo);
    ctx.strokeStyle = '#7c5328';
    ctx.lineWidth = strokeW * 0.45;
    for (const ly of [-0.04, 0.02, 0.07]) {
      ctx.beginPath();
      ctx.moveTo(-r * 0.1, r * ly);
      ctx.lineTo(r * 0.1, r * ly);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Flowing flame-plume tail
  ctx.beginPath();
  ctx.moveTo(-r * 0.4, r * 0.08);
  ctx.bezierCurveTo(-r * 0.78, -r * 0.02, -r * 0.84, -r * 0.44 + maneWave, -r * 0.56, -r * 0.58 + maneWave);
  ctx.quadraticCurveTo(-r * 0.64, -r * 0.28, -r * 0.42, r * 0.02);
  ctx.fillStyle = visual.accentColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.75, true, skin, evo);

  // Four prancing legs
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
  ctx.moveTo(r * 0.18, r * 0.18);
  ctx.lineTo(r * 0.34, r * 0.28);
  ctx.lineTo(r * 0.24, r * 0.42);
  ctx.stroke();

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

  // Sculpted body
  ctx.beginPath();
  ctx.moveTo(-r * 0.44, r * 0.12);
  ctx.bezierCurveTo(-r * 0.34, -r * 0.16, r * 0.12, -r * 0.18, r * 0.24, r * 0.02);
  ctx.bezierCurveTo(r * 0.3, r * 0.24, -r * 0.18, r * 0.34, -r * 0.44, r * 0.12);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Flank scale-pattern arcs
  ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.52);
  ctx.lineWidth = strokeW * 0.5;
  for (let i = 0; i < 3; i++) {
    ctx.beginPath();
    ctx.arc(r * (-0.2 + i * 0.13), r * 0.1, r * 0.075, -0.7, 1.1);
    ctx.stroke();
  }

  // Flowing neck mane
  for (let m = 0; m < 4; m++) {
    const my = -r * (0.04 + m * 0.09);
    const mx = r * (0.04 + m * 0.04);
    ctx.beginPath();
    ctx.moveTo(mx, my);
    ctx.quadraticCurveTo(mx - r * 0.24, my - r * 0.1 + maneWave, mx - r * 0.3, my + r * 0.04);
    ctx.quadraticCurveTo(mx - r * 0.14, my + r * 0.06, mx + r * 0.04, my + r * 0.05);
    ctx.fillStyle = m % 2 === 0 ? visual.accentColor : GOLD_RIM;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.55, false, skin, evo);
  }

  // Arched neck & head
  ctx.beginPath();
  ctx.moveTo(r * 0.02, r * 0.02);
  ctx.quadraticCurveTo(r * 0.12, -r * 0.38, r * 0.34, -r * 0.44);
  ctx.lineTo(r * 0.58, -r * 0.32);
  ctx.quadraticCurveTo(r * 0.6, -r * 0.18, r * 0.38, -r * 0.15);
  ctx.quadraticCurveTo(r * 0.28, r * 0.08, r * 0.02, r * 0.02);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  // Whisker & beard
  ctx.strokeStyle = visual.accentColor;
  ctx.lineWidth = strokeW * 0.65;
  ctx.beginPath();
  ctx.moveTo(r * 0.52, -r * 0.24);
  ctx.quadraticCurveTo(r * 0.72, -r * 0.32 + maneWave, r * 0.74, -r * 0.12);
  ctx.moveTo(r * 0.42, -r * 0.16);
  ctx.quadraticCurveTo(r * 0.48, -r * 0.02, r * 0.36, r * 0.04);
  ctx.stroke();

  // Antlers: Fuzhu 4 white-jade antlers; Baize curved ram horns; Qilin dragon antlers
  ctx.strokeStyle = isFuzhu ? '#e8faff' : GOLD_RIM;
  ctx.lineWidth = strokeW * 1.2;
  if (isBaize) {
    for (const hx of [0.24, 0.34]) {
      ctx.beginPath();
      ctx.moveTo(r * hx, -r * 0.42);
      ctx.bezierCurveTo(r * (hx - 0.16), -r * 0.74, r * (hx - 0.32), -r * 0.52, r * (hx - 0.22), -r * 0.38);
      ctx.stroke();
    }
  } else {
    const hornCount = isFuzhu ? 4 : 2;
    for (let h = 0; h < hornCount; h++) {
      const hx = r * (0.3 - h * 0.065);
      ctx.beginPath();
      ctx.moveTo(hx, -r * 0.42);
      ctx.quadraticCurveTo(hx - r * 0.14, -r * 0.7, hx - r * 0.22, -r * (0.86 + evo * 0.04));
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
    false,
    skin,
  );
  if (isBaize) {
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 228, 160, 0.55)';
    ctx.lineWidth = strokeW * 0.75;
    ctx.beginPath();
    ctx.arc(r * 0.34, -r * 0.32, r * 0.28, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
    // Third eye (通天眼)
    drawEye(ctx, r * 0.38, -r * 0.42, r * 0.046, r * 0.032, '#fff7cc', false, false, skin);
  } else if (evo >= 1) {
    const hover = Math.sin(time * 3) * r * 0.03;
    drawEvolutionCrest(ctx, r * 0.32, -r * 0.47 + hover, r, visual.accentColor, evo);
  }
}

function drawFlowingRobes(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  visual: BeastVisualConfig,
  strokeW: number,
  skin: BeastSkin = 'classic',
  evo: EvolutionStage = 1,
): void {
  const bodyGrad = makeRichGradient(ctx, r, visual, true, skin);
  const sway = Math.sin(time * 2.8) * r * 0.04;

  ctx.strokeStyle = hexToRgba(visual.accentColor, 0.72);
  ctx.lineWidth = strokeW * 1.25;
  ctx.beginPath();
  ctx.moveTo(-r * 0.56, r * 0.08 + sway);
  ctx.bezierCurveTo(-r * 0.36, -r * 0.42, r * 0.36, -r * 0.42, r * 0.56, r * 0.08 - sway);
  ctx.stroke();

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
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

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
  strokeInkAndGold(ctx, strokeW * 0.65, true, skin, evo);
}

function drawLotusPedestal(
  ctx: CanvasRenderingContext2D,
  r: number,
  y: number,
  visual: BeastVisualConfig,
  strokeW: number,
  skin: BeastSkin = 'classic',
  evo: EvolutionStage = 1,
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
    strokeInkAndGold(ctx, strokeW * 0.65, true, skin, evo);
  }
}

function drawTwinDragonsBase(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  primary: string,
  accent: string,
  strokeW: number,
  skin: BeastSkin,
  evo: EvolutionStage,
): void {
  const bob = Math.sin(time * 3.2) * r * 0.04;
  for (const dir of [-1, 1]) {
    ctx.save();
    ctx.scale(dir, 1);
    ctx.beginPath();
    ctx.moveTo(r * 0.18, r * 0.48);
    ctx.bezierCurveTo(r * 0.56, r * 0.56, r * 0.72, r * 0.22 + bob, r * 0.54, r * 0.08 + bob);
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * 2.5;
    ctx.stroke();
    ctx.strokeStyle = primary;
    ctx.lineWidth = strokeW * 1.7;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(r * 0.56, r * 0.06 + bob, r * 0.08, 0, Math.PI * 2);
    ctx.fillStyle = accent;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.6, true, skin, evo);
    ctx.restore();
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
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.038);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const pulse = Math.sin(time * 3.2) * r * 0.03;
  const isYingzhao = templateId === 'yingzhao';

  if (isYingzhao) {
    // Yingzhao: human-faced winged horse with tiger stripes (人面马身虎纹双翼)
    const flap = Math.sin(time * 3.4) * r * 0.08;
    drawFeatheredWing(ctx, -r * 0.1, -r * 0.16, r * 0.84, -1, flap, visual.secondaryColor, GOLD_RIM, strokeW, skin, evo);
    drawFeatheredWing(ctx, r * 0.12, -r * 0.16, r * 0.84, 1, flap, visual.primaryColor, GOLD_RIM, strokeW, skin, evo);

    // Equine prancing legs
    ctx.strokeStyle = visual.secondaryColor;
    ctx.lineWidth = strokeW * 1.6;
    ctx.beginPath();
    ctx.moveTo(-r * 0.34, r * 0.2);
    ctx.lineTo(-r * 0.44, r * 0.48);
    ctx.moveTo(r * 0.14, r * 0.18);
    ctx.lineTo(r * 0.26, r * 0.32);
    ctx.lineTo(r * 0.18, r * 0.46);
    ctx.stroke();

    // Striped horse body
    ctx.beginPath();
    ctx.ellipse(-r * 0.08, r * 0.12, r * 0.4, r * 0.22, -0.08, 0, Math.PI * 2);
    ctx.fillStyle = bodyGrad;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true, skin, evo);

    // Tiger stripes on equine flank
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * 0.85;
    for (const sx of [-0.24, -0.1, 0.04]) {
      ctx.beginPath();
      ctx.moveTo(r * sx, -r * 0.04);
      ctx.lineTo(r * (sx - 0.04), r * 0.24);
      ctx.stroke();
    }

    // Arched neck & crowned human face
    ctx.beginPath();
    ctx.moveTo(r * 0.08, 0);
    ctx.lineTo(r * 0.26, -r * 0.34);
    ctx.lineTo(r * 0.38, -r * 0.24);
    ctx.lineTo(r * 0.24, r * 0.06);
    ctx.closePath();
    ctx.fillStyle = visual.primaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW * 0.8, true, skin, evo);

    ctx.beginPath();
    ctx.arc(r * 0.32, -r * 0.42, r * 0.16, 0, Math.PI * 2);
    ctx.fillStyle = pickSkinTone(skin, '#f5d7b0', '#ffe49c', '#dde3eb');
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, true, skin, evo);

    drawEye(ctx, r * 0.26, -r * 0.44, r * 0.038, r * 0.028, '#ffe699', true, false, skin);
    drawEye(ctx, r * 0.39, -r * 0.44, r * 0.038, r * 0.028, '#ffe699', true, false, skin);
    if (evo >= 1) drawEvolutionCrest(ctx, r * 0.32, -r * 0.6, r, visual.accentColor, evo);
    return;
  }

  // Xingtian: headless titan warrior (无首巨神，双乳为目，脐为口，手持干戚盾斧)
  ctx.beginPath();
  ctx.moveTo(-r * 0.52, -r * 0.24);
  ctx.quadraticCurveTo(-r * 0.22, -r * 0.36, 0, -r * 0.28);
  ctx.quadraticCurveTo(r * 0.22, -r * 0.36, r * 0.52, -r * 0.24);
  ctx.quadraticCurveTo(r * 0.46, r * 0.02, r * 0.26, r * 0.14);
  ctx.lineTo(r * 0.36, r * 0.46);
  ctx.quadraticCurveTo(0, r * 0.54, -r * 0.36, r * 0.46);
  ctx.lineTo(-r * 0.26, r * 0.14);
  ctx.quadraticCurveTo(-r * 0.46, r * 0.02, -r * 0.52, -r * 0.24);
  ctx.closePath();
  ctx.fillStyle = bodyGrad;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);

  ctx.fillStyle = GOLD_RIM;
  traceRoundedRect(ctx, -r * 0.27, r * 0.18, r * 0.54, r * 0.085, r * 0.03);
  ctx.fill();
  strokeInkAndGold(ctx, strokeW * 0.65, false, skin, evo);

  // Massive bronze 戚 battle-axe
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
  strokeInkAndGold(ctx, strokeW * 0.8, true, skin, evo);
  ctx.restore();

  // Horned bronze shield 干
  ctx.save();
  ctx.translate(-r * 0.46, r * 0.08);
  const shieldR = r * (0.26 + evo * 0.025);
  ctx.beginPath();
  ctx.arc(0, 0, shieldR, 0, Math.PI * 2);
  ctx.fillStyle = visual.secondaryColor;
  ctx.fill();
  strokeInkAndGold(ctx, strokeW, true, skin, evo);
  ctx.strokeStyle = GOLD_RIM;
  ctx.lineWidth = strokeW * 0.9;
  ctx.beginPath();
  ctx.arc(0, 0, shieldR * 0.52, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  // Chest eyes & abdomen roaring mouth
  drawEye(ctx, -r * 0.15, -r * 0.1, r * 0.068, r * 0.048, '#ffe699', true, false, skin);
  drawEye(ctx, r * 0.15, -r * 0.1, r * 0.068, r * 0.048, '#ffe699', true, false, skin);
  ctx.strokeStyle = visual.accentColor;
  ctx.lineWidth = strokeW * 1.2;
  ctx.beginPath();
  ctx.moveTo(-r * 0.17, r * 0.04 + pulse * 0.4);
  ctx.quadraticCurveTo(0, r * 0.16, r * 0.17, r * 0.04 + pulse * 0.4);
  ctx.stroke();

  if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.28, r, visual.accentColor, evo);
}

function drawSerpentMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId?: string,
  skin: BeastSkin = 'classic',
): void {
  const strokeW = Math.max(1.4, r * 0.034);
  const bodyGrad = makeRichGradient(ctx, r, visual, false, skin);
  const isXiangliu = templateId === 'xiangliu';
  const heads = isXiangliu ? 9 : evo === 0 ? 3 : evo === 1 ? 5 : evo === 2 ? 7 : 9;

  // Toxic mist clouds at base
  drawCloudSwirl(ctx, -r * 0.16, r * 0.44, r * 0.88, visual.accentColor);
  drawCloudSwirl(ctx, r * 0.2, r * 0.48, r * 0.72, visual.auraColor);

  // Coiled multi-loop serpent base
  for (let loop = 0; loop < 2; loop++) {
    const ly = r * (0.38 - loop * 0.14);
    const lw = r * (0.58 - loop * 0.14);
    ctx.beginPath();
    ctx.ellipse(0, ly, lw, r * 0.15, 0, 0, Math.PI * 2);
    ctx.fillStyle = loop === 0 ? visual.secondaryColor : visual.primaryColor;
    ctx.fill();
    strokeInkAndGold(ctx, strokeW, evo >= 1, skin, evo);
  }

  for (let i = 0; i < heads; i++) {
    const norm = i / (heads - 1) - 0.5;
    const sway = Math.sin(time * 3.1 + i * 1.1) * r * 0.06;
    const baseX = norm * r * 0.36;
    const baseY = r * 0.24;
    const hx = norm * r * 1.02 + sway;
    const hy = -r * (0.56 - Math.abs(norm) * 0.28);

    const cp1x = baseX - norm * r * 0.32;
    const cp1y = r * 0.02;
    const cp2x = hx + norm * r * 0.26;
    const cp2y = -r * 0.26;

    ctx.beginPath();
    ctx.moveTo(baseX, baseY);
    ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, hx, hy);
    ctx.strokeStyle = INK_DARK;
    ctx.lineWidth = strokeW * 2.6;
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(baseX, baseY);
    ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, hx, hy);
    ctx.strokeStyle = i % 2 === 0 ? visual.primaryColor : visual.secondaryColor;
    ctx.lineWidth = strokeW * 1.8;
    ctx.stroke();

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
    strokeInkAndGold(ctx, strokeW * 0.72, evo >= 2, skin, evo);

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
      false,
      skin,
    );
    ctx.restore();
  }
  if (evo >= 1) drawEvolutionCrest(ctx, 0, r * 0.16, r, visual.accentColor, evo);
}

function drawDeityMotif(
  ctx: CanvasRenderingContext2D,
  r: number,
  time: number,
  evo: EvolutionStage,
  visual: BeastVisualConfig,
  state: DrawBeastOptions['state'],
  templateId: string,
  skin: BeastSkin = 'classic',
): boolean {
  const strokeW = Math.max(1.4, r * 0.035);
  const bodyGrad = makeRichGradient(ctx, r, visual, true, skin);
  const floatWave = Math.sin(time * 3.1) * r * 0.05;

  switch (templateId) {
    case 'donghuangtaiyi': {
      const flap = Math.sin(time * 3.8) * r * 0.08;
      drawFeatheredWing(ctx, -r * 0.18, -r * 0.14, r * 0.94, -1, flap, pickSkinTone(skin, '#c94038', visual.secondaryColor, '#1b2029'), pickSkinTone(skin, '#ffe49c', '#fff4b8', '#e34234'), strokeW, skin, evo);
      drawFeatheredWing(ctx, r * 0.18, -r * 0.14, r * 0.94, 1, flap, pickSkinTone(skin, '#f2a93b', visual.primaryColor, '#dde3eb'), '#fff5cc', strokeW, skin, evo);

      const sunGrad = ctx.createRadialGradient(0, -r * 0.3, 0, 0, -r * 0.3, r * 0.64);
      sunGrad.addColorStop(0, '#fffce0');
      sunGrad.addColorStop(0.5, hexToRgba(pickSkinTone(skin, '#f2a93b', '#ffd466', '#e34234'), 0.48));
      sunGrad.addColorStop(1, 'rgba(242, 169, 59, 0)');
      ctx.fillStyle = sunGrad;
      ctx.beginPath();
      ctx.arc(0, -r * 0.3, r * 0.64, 0, Math.PI * 2);
      ctx.fill();

      // Imperial solar wheel with rays
      ctx.strokeStyle = 'rgba(255, 228, 150, 0.85)';
      ctx.lineWidth = strokeW * 0.8;
      ctx.beginPath();
      ctx.arc(0, -r * 0.34, r * 0.38, 0, Math.PI * 2);
      ctx.stroke();
      for (let ray = 0; ray < 8; ray++) {
        const a = (ray * Math.PI) / 4 + time * 0.4;
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * r * 0.38, -r * 0.34 + Math.sin(a) * r * 0.38);
        ctx.lineTo(Math.cos(a) * r * 0.5, -r * 0.34 + Math.sin(a) * r * 0.5);
        ctx.stroke();
      }

      drawFlowingRobes(ctx, r, time, visual, strokeW, skin, evo);

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.16, 0, Math.PI * 2);
      ctx.fillStyle = pickSkinTone(skin, '#ffe8b8', '#fff4c8', '#dde3eb');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, false, skin, evo);

      // Donghuang Bell Crown
      ctx.beginPath();
      ctx.moveTo(-r * 0.18, -r * 0.5);
      ctx.quadraticCurveTo(0, -r * 0.86, r * 0.18, -r * 0.5);
      ctx.closePath();
      ctx.fillStyle = pickSkinTone(skin, '#f2b84b', '#ffd466', '#4a5260');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.85, true, skin, evo);

      // Three-legged golden crow sigil on chest
      ctx.fillStyle = '#fff5cc';
      ctx.beginPath();
      ctx.arc(0, -r * 0.08, r * 0.075, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = '#ff6a33';
      ctx.lineWidth = strokeW * 0.55;
      for (const leg of [-0.05, 0, 0.05]) {
        ctx.beginPath();
        ctx.moveTo(0, -r * 0.08);
        ctx.lineTo(r * leg, r * 0.02);
        ctx.stroke();
      }

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.036, r * 0.028, '#ffcf56', state === 'ult', false, skin);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.036, r * 0.028, '#ffcf56', state === 'ult', false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.66, r, GOLD_RIM, evo);
      return true;
    }

    case 'nuwa': {
      ctx.strokeStyle = hexToRgba(visual.accentColor, 0.78);
      ctx.lineWidth = strokeW * 1.4;
      ctx.beginPath();
      ctx.moveTo(-r * 0.68, -r * 0.05 + floatWave);
      ctx.bezierCurveTo(-r * 0.35, -r * 0.58, r * 0.35, -r * 0.58, r * 0.68, -r * 0.05 - floatWave);
      ctx.stroke();

      // Coiled serpent lower body
      ctx.beginPath();
      ctx.moveTo(-r * 0.66, r * 0.46 + floatWave * 0.5);
      ctx.bezierCurveTo(-r * 0.36, r * 0.64, r * 0.58, r * 0.58, r * 0.44, r * 0.24);
      ctx.bezierCurveTo(r * 0.3, r * 0.02, -r * 0.24, r * 0.1, -r * 0.14, -r * 0.08);
      ctx.lineTo(r * 0.14, -r * 0.08);
      ctx.bezierCurveTo(r * 0.24, r * 0.22, -r * 0.24, r * 0.28, -r * 0.66, r * 0.46 + floatWave * 0.5);
      ctx.closePath();
      ctx.fillStyle = bodyGrad;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true, skin, evo);

      ctx.beginPath();
      ctx.moveTo(-r * 0.2, -r * 0.04);
      ctx.quadraticCurveTo(-r * 0.26, -r * 0.24, -r * 0.12, -r * 0.28);
      ctx.lineTo(r * 0.12, -r * 0.28);
      ctx.quadraticCurveTo(r * 0.26, -r * 0.24, r * 0.2, -r * 0.04);
      ctx.closePath();
      ctx.fillStyle = visual.primaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.85, true, skin, evo);

      ctx.beginPath();
      ctx.arc(0, -r * 0.42, r * 0.15, 0, Math.PI * 2);
      ctx.fillStyle = pickSkinTone(skin, '#fff0db', '#fff5cc', '#e5eaf0');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, false, skin, evo);

      // Five-Color 补天灵石光环
      ctx.strokeStyle = hexToRgba(GOLD_RIM, 0.52);
      ctx.lineWidth = strokeW * 0.55;
      ctx.beginPath();
      ctx.arc(0, -r * 0.22, r * 0.58, -Math.PI * 0.88, -Math.PI * 0.12);
      ctx.stroke();

      const fiveColors = ['#6ce3c4', '#f2a93b', '#ef5c52', '#4a90d9', '#b975f5'];
      fiveColors.forEach((col, idx) => {
        const a = -Math.PI * 0.85 + (idx / 4) * Math.PI * 0.7;
        const ox = Math.cos(a) * r * 0.58;
        const oy = -r * 0.22 + Math.sin(a) * r * 0.52 + floatWave * 0.3;
        ctx.fillStyle = skin === 'gilded' ? '#ffe899' : skin === 'ink' && idx === 2 ? '#e34234' : col;
        ctx.beginPath();
        ctx.arc(ox, oy, r * 0.068, 0, Math.PI * 2);
        ctx.fill();
        strokeInkAndGold(ctx, strokeW * 0.45, false, skin, evo);
      });

      drawEye(ctx, -r * 0.05, -r * 0.43, r * 0.034, r * 0.025, visual.accentColor, false, false, skin);
      drawEye(ctx, r * 0.05, -r * 0.43, r * 0.034, r * 0.025, visual.accentColor, false, false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.58, r, GOLD_RIM, evo);
      return true;
    }

    case 'zhurong': {
      // Twin fire-dragons beneath feet + Nanming Flame Wheel behind
      drawTwinDragonsBase(ctx, r, time, pickSkinTone(skin, '#e04f26', '#ffd466', '#2b303a'), pickSkinTone(skin, '#ffe066', '#fff8cc', '#e34234'), strokeW, skin, evo);

      for (let i = 0; i < 9; i++) {
        const a = -Math.PI * 0.92 + (i / 8) * Math.PI * 0.84;
        const fx = Math.cos(a) * r * (0.72 + evo * 0.05);
        const fy = -r * 0.14 + Math.sin(a) * r * 0.72 + floatWave;
        ctx.beginPath();
        ctx.moveTo(0, -r * 0.12);
        ctx.quadraticCurveTo(fx * 0.65, fy - r * 0.14, fx, fy);
        ctx.quadraticCurveTo(fx * 0.45, fy + r * 0.18, 0, 0);
        ctx.fillStyle = i % 2 === 0 ? pickSkinTone(skin, '#ff6136', '#f2b84b', '#e34234') : '#ffcf56';
        ctx.fill();
      }

      ctx.strokeStyle = 'rgba(255, 207, 86, 0.78)';
      ctx.lineWidth = strokeW * 0.9;
      ctx.beginPath();
      ctx.arc(0, -r * 0.32, r * 0.36, 0, Math.PI * 2);
      ctx.stroke();

      drawFlowingRobes(ctx, r, time, visual, strokeW, skin, evo);

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.15, 0, Math.PI * 2);
      ctx.fillStyle = pickSkinTone(skin, '#ffd5b3', '#fff2ba', '#dde3eb');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, false, skin, evo);

      ctx.strokeStyle = GOLD_RIM;
      ctx.lineWidth = strokeW * 1.2;
      ctx.beginPath();
      ctx.moveTo(r * 0.5, r * 0.52);
      ctx.lineTo(r * 0.5, -r * 0.68);
      ctx.stroke();

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#fff4a8', true, false, skin);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#fff4a8', true, false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.58, r, '#ffcf56', evo);
      return true;
    }

    case 'gonggong': {
      // Broken Mount Buzhou pillar (不周山断柱) behind Gonggong
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(-r * 0.78, r * 0.45);
      ctx.lineTo(-r * 0.72, -r * 0.48);
      ctx.lineTo(-r * 0.54, -r * 0.36);
      ctx.lineTo(-r * 0.44, -r * 0.54);
      ctx.lineTo(-r * 0.36, r * 0.45);
      ctx.closePath();
      ctx.fillStyle = pickSkinTone(skin, '#243a4d', '#7a581d', '#242933');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.8, false, skin, evo);
      ctx.restore();

      // Black sea-dragon coiling around pillar & surging tidal wave
      ctx.beginPath();
      ctx.moveTo(-r * 0.84, r * 0.5);
      ctx.bezierCurveTo(-r * 0.58, r * 0.04 + floatWave, -r * 0.14, r * 0.18, r * 0.15, r * 0.34);
      ctx.bezierCurveTo(r * 0.52, -r * 0.02 - floatWave, r * 0.78, r * 0.28, r * 0.84, r * 0.5);
      ctx.closePath();
      ctx.fillStyle = hexToRgba(pickSkinTone(skin, '#3fa9f5', '#ffd466', '#4a5666'), 0.72);
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.8, true, skin, evo);

      drawFlowingRobes(ctx, r, time, visual, strokeW, skin, evo);

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = visual.primaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true, skin, evo);

      ctx.strokeStyle = pickSkinTone(skin, '#99ecff', '#fff4b8', '#e34234');
      ctx.lineWidth = strokeW * 1.3;
      ctx.beginPath();
      ctx.moveTo(-r * 0.12, -r * 0.46);
      ctx.quadraticCurveTo(-r * 0.34, -r * 0.74, -r * 0.2, -r * 0.84);
      ctx.moveTo(r * 0.12, -r * 0.46);
      ctx.quadraticCurveTo(r * 0.34, -r * 0.74, r * 0.2, -r * 0.84);
      ctx.stroke();

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#a6f4ff', true, false, skin);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.042, r * 0.032, '#a6f4ff', true, false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.54, r, '#7ee8ff', evo);
      return true;
    }

    case 'jumang': {
      // Spring Wood Deity riding twin spring dragons & holding blossoming mulberry branch
      drawTwinDragonsBase(ctx, r, time, pickSkinTone(skin, '#2aa876', '#eab949', '#2b303a'), pickSkinTone(skin, '#d4ffb8', '#fff5b8', '#e34234'), strokeW, skin, evo);
      const flap = Math.sin(time * 3.1) * r * 0.07;
      drawFeatheredWing(ctx, -r * 0.18, -r * 0.16, r * 0.8, -1, flap, visual.secondaryColor, visual.accentColor, strokeW, skin, evo);
      drawFeatheredWing(ctx, r * 0.18, -r * 0.16, r * 0.8, 1, flap, visual.primaryColor, GOLD_RIM, strokeW, skin, evo);

      ctx.save();
      ctx.strokeStyle = 'rgba(255, 224, 145, 0.78)';
      ctx.lineWidth = strokeW * 0.85;
      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.32, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      drawFlowingRobes(ctx, r, time, visual, strokeW, skin, evo);

      // Blossoming mulberry staff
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
        ctx.fillStyle = pickSkinTone(skin, '#7bf5a8', '#fff2a6', '#e34234');
        ctx.beginPath();
        ctx.arc(r * bx, r * by, r * 0.055, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = pickSkinTone(skin, '#f5ebd6', '#fff5c8', '#dde3eb');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true, skin, evo);

      ctx.strokeStyle = pickSkinTone(skin, '#7bf5a8', '#fff4b8', '#e34234');
      ctx.lineWidth = strokeW * 1.1;
      ctx.beginPath();
      ctx.moveTo(-r * 0.18, -r * 0.5);
      ctx.quadraticCurveTo(0, -r * 0.78, r * 0.18, -r * 0.5);
      ctx.stroke();

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.038, r * 0.028, '#3fb89a', true, false, skin);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.038, r * 0.028, '#3fb89a', true, false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.56, r, visual.accentColor, evo);
      return true;
    }

    case 'houtu': {
      // Earth-Mother Deity with heavy mountain-ridge square seal (重岳印) & lotus pedestal
      ctx.save();
      ctx.strokeStyle = 'rgba(255, 224, 145, 0.76)';
      ctx.lineWidth = strokeW * 0.9;
      ctx.strokeRect(-r * 0.34, -r * 0.68, r * 0.68, r * 0.6);
      // Mountain ridge engraving inside seal
      ctx.beginPath();
      ctx.moveTo(-r * 0.28, -r * 0.16);
      ctx.lineTo(-r * 0.12, -r * 0.36);
      ctx.lineTo(0, -r * 0.24);
      ctx.lineTo(r * 0.14, -r * 0.42);
      ctx.lineTo(r * 0.28, -r * 0.16);
      ctx.stroke();
      ctx.restore();

      drawFlowingRobes(ctx, r, time, visual, strokeW, skin, evo);
      drawLotusPedestal(ctx, r, r * 0.48, visual, strokeW, skin, evo);

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = pickSkinTone(skin, '#fff0db', '#fff5cc', '#e5eaf0');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true, skin, evo);

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.036, r * 0.028, visual.accentColor, false, false, skin);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.036, r * 0.028, visual.accentColor, false, false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.56, r, GOLD_RIM, evo);
      return true;
    }

    case 'xuanming': {
      // Nether Abyssal Frost God with dark armor & crescent ice scythe (冥渊黑甲幽冥冰镰)
      const flap = Math.sin(time * 3.2) * r * 0.07;
      drawFeatheredWing(ctx, -r * 0.16, -r * 0.14, r * 0.82, -1, flap, visual.secondaryColor, visual.accentColor, strokeW, skin, evo);
      drawFeatheredWing(ctx, r * 0.16, -r * 0.14, r * 0.82, 1, flap, visual.primaryColor, GOLD_RIM, strokeW, skin, evo);

      drawFlowingRobes(ctx, r, time, visual, strokeW, skin, evo);

      // Nether Ice Scythe (幽冥冰镰)
      ctx.save();
      ctx.translate(-r * 0.48, 0);
      ctx.rotate(state === 'attack' ? -0.3 : 0.12);
      ctx.strokeStyle = pickSkinTone(skin, '#a8e6ff', '#fff2a6', '#e34234');
      ctx.lineWidth = strokeW * 1.15;
      ctx.beginPath();
      ctx.moveTo(0, r * 0.52);
      ctx.lineTo(0, -r * 0.64);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, -r * 0.62);
      ctx.quadraticCurveTo(r * 0.44, -r * 0.72, r * 0.38, -r * 0.28);
      ctx.quadraticCurveTo(r * 0.22, -r * 0.48, 0, -r * 0.44);
      ctx.closePath();
      ctx.fillStyle = pickSkinTone(skin, '#7ee8ff', '#fff4b8', '#dce2ea');
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.7, true, skin, evo);
      ctx.restore();

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = visual.primaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true, skin, evo);

      // Frost crystal crown
      ctx.strokeStyle = visual.accentColor;
      ctx.lineWidth = strokeW * 1.1;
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

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.04, r * 0.03, '#a8e6ff', true, false, skin);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.04, r * 0.03, '#a8e6ff', true, false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.56, r, visual.accentColor, evo);
      return true;
    }

    case 'rushou': {
      // Autumn Metal God: twin golden serpents at ears (耳悬双蛇) + royal Yue battle-axe (持钺)
      const flap = Math.sin(time * 3.2) * r * 0.07;
      drawFeatheredWing(ctx, -r * 0.16, -r * 0.14, r * 0.82, -1, flap, visual.secondaryColor, visual.accentColor, strokeW, skin, evo);
      drawFeatheredWing(ctx, r * 0.16, -r * 0.14, r * 0.82, 1, flap, visual.primaryColor, GOLD_RIM, strokeW, skin, evo);

      drawFlowingRobes(ctx, r, time, visual, strokeW, skin, evo);

      // Ceremonial gilded Yue axe
      ctx.save();
      ctx.translate(r * 0.48, 0);
      ctx.rotate(state === 'attack' ? 0.32 : -0.1);
      ctx.strokeStyle = GOLD_RIM;
      ctx.lineWidth = strokeW * 1.2;
      ctx.beginPath();
      ctx.moveTo(0, r * 0.52);
      ctx.lineTo(0, -r * 0.62);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, -r * 0.56);
      ctx.quadraticCurveTo(r * 0.34, -r * 0.44, r * 0.28, -r * 0.22);
      ctx.lineTo(0, -r * 0.32);
      ctx.closePath();
      ctx.fillStyle = GOLD_RIM;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW * 0.7, true, skin, evo);
      ctx.restore();

      ctx.beginPath();
      ctx.arc(0, -r * 0.38, r * 0.155, 0, Math.PI * 2);
      ctx.fillStyle = visual.primaryColor;
      ctx.fill();
      strokeInkAndGold(ctx, strokeW, true, skin, evo);

      // Twin serpents hanging from Rushou's ears (耳悬双蛇)
      ctx.strokeStyle = GOLD_RIM;
      ctx.lineWidth = strokeW * 0.95;
      for (const dir of [-1, 1]) {
        ctx.beginPath();
        ctx.moveTo(dir * r * 0.16, -r * 0.38);
        ctx.bezierCurveTo(dir * r * 0.28, -r * 0.28, dir * r * 0.14, -r * 0.18, dir * r * 0.24, -r * 0.08);
        ctx.stroke();
      }

      drawEye(ctx, -r * 0.055, -r * 0.39, r * 0.04, r * 0.03, '#fff6cc', true, false, skin);
      drawEye(ctx, r * 0.055, -r * 0.39, r * 0.04, r * 0.03, '#fff6cc', true, false, skin);
      if (evo >= 1) drawEvolutionCrest(ctx, 0, -r * 0.56, r, visual.accentColor, evo);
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
    skin?: BeastSkin,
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

  // Stage 2 rune ring, Stage 3 rotating golden Bagua halo
  if (evolution >= 2 && state !== 'ko') {
    drawBaguaHalo(ctx, r, time, visual.auraColor, evolution, skin);
  }

  // Skin-specific ambient aura (Gilded foil shimmer / Sumi-e ink brush & cinnabar seal)
  if (skin === 'gilded' && state !== 'ko') {
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 232, 152, 0.78)';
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
    ctx.strokeStyle = 'rgba(244, 247, 251, 0.52)';
    ctx.lineWidth = Math.max(1.2, r * 0.028);
    ctx.beginPath();
    ctx.arc(0, 0, r * 1.02, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = 'rgba(227, 66, 52, 0.62)';
    ctx.lineWidth = Math.max(1, r * 0.022);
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

  if (state !== 'ko') {
    drawGroundAltar(ctx, r, time, evolution, visual, skin);
  }

  const handledDeity = templateId
    ? drawDeityMotif(ctx, r, time, evolution, visual, state, templateId, skin)
    : false;
  if (!handledDeity) {
    const drawer = MOTIF_DRAWERS[visual.motif] ?? drawDragonMotif;
    drawer(ctx, r, time, evolution, visual, state, templateId, skin);
  }

  ctx.restore();

  if (evolution >= 3 && state !== 'ko') {
    drawOrbitingFlames(ctx, r, time, visual, skin);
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

function drawPortraitFretwork(
  ctx: CanvasRenderingContext2D,
  size: number,
  rarity: Rarity,
  ringColor: string,
): void {
  const cx = size * 0.5;
  const cy = size * 0.5;
  const outerR = size * 0.465;
  const innerR = size * 0.43;
  const lw = Math.max(1.1, size * 0.014);

  ctx.save();
  ctx.strokeStyle = hexToRgba(ringColor, 0.58);
  ctx.lineWidth = lw;
  ctx.beginPath();
  ctx.arc(cx, cy, outerR, 0, Math.PI * 2);
  ctx.stroke();

  if (rarity !== 'R') {
    ctx.strokeStyle = hexToRgba(ringColor, 0.32);
    ctx.lineWidth = lw * 0.7;
    ctx.beginPath();
    ctx.arc(cx, cy, innerR, 0, Math.PI * 2);
    ctx.stroke();
  }

  // Rarity-scaled fretwork notches / imperial nodes (品阶专属回纹外圈)
  const segments = rarity === 'SP' ? 12 : rarity === 'UR' ? 8 : rarity === 'SSR' ? 6 : 4;
  if (rarity !== 'R') {
    ctx.strokeStyle = hexToRgba(GOLD_RIM, rarity === 'SP' || rarity === 'UR' ? 0.65 : 0.36);
    ctx.lineWidth = lw * 0.72;
    for (let i = 0; i < segments; i++) {
      const a = (i * Math.PI * 2) / segments;
      ctx.beginPath();
      ctx.arc(cx, cy, outerR, a - 0.08, a + 0.08);
      ctx.stroke();
      ctx.fillStyle = hexToRgba(ringColor, 0.85);
      ctx.beginPath();
      ctx.arc(cx + Math.cos(a) * outerR, cy + Math.sin(a) * outerR, lw * 0.9, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Four-corner micro-gleams (四角微光)
  const cornerOff = size * 0.085;
  for (const [gx, gy] of [
    [cornerOff, cornerOff],
    [size - cornerOff, cornerOff],
    [cornerOff, size - cornerOff],
    [size - cornerOff, size - cornerOff],
  ]) {
    const cg = ctx.createRadialGradient(gx, gy, 0, gx, gy, size * 0.09);
    cg.addColorStop(0, hexToRgba(ringColor, 0.45));
    cg.addColorStop(1, hexToRgba(ringColor, 0));
    ctx.fillStyle = cg;
    ctx.beginPath();
    ctx.arc(gx, gy, size * 0.09, 0, Math.PI * 2);
    ctx.fill();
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
    size * 0.72,
  );
  if (skin === 'gilded') {
    bg.addColorStop(0, 'rgba(255, 212, 102, 0.48)');
    bg.addColorStop(0.56, '#241a0d');
    bg.addColorStop(1, '#0d0904');
  } else if (skin === 'ink') {
    bg.addColorStop(0, 'rgba(220, 226, 234, 0.38)');
    bg.addColorStop(0.56, '#1a1d24');
    bg.addColorStop(1, '#090b0f');
  } else {
    bg.addColorStop(0, hexToRgba(effectiveVisual.auraColor, 0.42));
    bg.addColorStop(0.56, '#1b1511');
    bg.addColorStop(1, '#0b0908');
  }
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, size, size);

  // Distant Gongbi ink-wash layered mountains (远山叠嶂)
  ctx.fillStyle = skin === 'ink' ? 'rgba(30, 36, 46, 0.45)' : 'rgba(28, 21, 16, 0.55)';
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(0, size * 0.68);
  ctx.quadraticCurveTo(size * 0.22, size * 0.52, size * 0.48, size * 0.67);
  ctx.quadraticCurveTo(size * 0.75, size * 0.5, size, size * 0.68);
  ctx.lineTo(size, size);
  ctx.closePath();
  ctx.fill();

  ctx.fillStyle = skin === 'ink' ? 'rgba(15, 18, 24, 0.72)' : 'rgba(12, 9, 8, 0.65)';
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(0, size * 0.78);
  ctx.quadraticCurveTo(size * 0.28, size * 0.65, size * 0.55, size * 0.76);
  ctx.quadraticCurveTo(size * 0.8, size * 0.67, size, size * 0.79);
  ctx.lineTo(size, size);
  ctx.closePath();
  ctx.fill();

  // Auspicious cloud mist wisps behind beast
  drawCloudSwirl(ctx, size * 0.26, size * 0.34, size * 0.36, effectiveVisual.auraColor);
  drawCloudSwirl(ctx, size * 0.74, size * 0.68, size * 0.34, effectiveVisual.accentColor);

  const ringColor =
    skin === 'gilded'
      ? '#ffd466'
      : skin === 'ink'
        ? '#e34234'
        : RARITY_GLOW[template.rarity];
  drawPortraitFretwork(ctx, size, template.rarity, ringColor);

  drawBeast(ctx, template.visual, {
    x: size * 0.5,
    y: size * 0.53,
    size: size * 0.94,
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
