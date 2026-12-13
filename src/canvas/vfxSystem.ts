import type { BeastMotif, BeastVisualConfig, VfxStyle } from '../types/game';

interface Particle {
  x: number;
  y: number;
  prevX: number;
  prevY: number;
  vx: number;
  vy: number;
  size: number;
  alpha: number;
  life: number;
  maxLife: number;
  color: string;
  glowColor: string;
  kind: 'spark' | 'ink' | 'flame' | 'mote' | 'petal' | 'ring' | 'ash';
  gravity: number;
  drag: number;
  rotation: number;
  vRot: number;
  swayPhase: number;
  swayFreq: number;
}

interface SlashEffect {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  color: string;
  glow: string;
  life: number;
  maxLife: number;
  width: number;
}

interface SlashArc {
  x: number;
  y: number;
  angle: number;
  radius: number;
  arcSpan: number;
  thickness: number;
  color: string;
  glow: string;
  coreColor: string;
  isCrit: boolean;
  life: number;
  maxLife: number;
  flip: number;
}

interface Projectile {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  ctrlX: number;
  ctrlY: number;
  progress: number;
  duration: number;
  style: VfxStyle;
  isUlt: boolean;
  trail: { x: number; y: number }[];
  sparkAccum: number;
}

interface HitFlash {
  x: number;
  y: number;
  style: VfxStyle;
  isCrit: boolean;
  life: number;
  maxLife: number;
  rotation: number;
  maxRadius: number;
}

interface LightningBranch {
  points: { x: number; y: number }[];
  width: number;
}

interface LightningBolt {
  points: { x: number; y: number }[];
  branches: LightningBranch[];
  color: string;
  glow: string;
  life: number;
  maxLife: number;
  width: number;
}

interface FlamePillar {
  x: number;
  y: number;
  height: number;
  width: number;
  color: string;
  accent: string;
  glow: string;
  life: number;
  maxLife: number;
  seed: number;
}

interface TidalWave {
  x: number;
  y: number;
  vx: number;
  vy: number;
  angle: number;
  radius: number;
  color: string;
  life: number;
  maxLife: number;
  rippleTimer: number;
}

interface RuneCircle {
  x: number;
  y: number;
  radius: number;
  color: string;
  glow: string;
  life: number;
  maxLife: number;
  rotation: number;
  style: VfxStyle;
}

interface ShieldBubble {
  x: number;
  y: number;
  radius: number;
  color: string;
  life: number;
  maxLife: number;
}

export type FloatingTextKind =
  | 'damage'
  | 'crit'
  | 'advantage'
  | 'heal'
  | 'shield'
  | 'status'
  | 'dot';

export interface UltBannerOptions {
  isCombo?: boolean;
  portraitImg?: HTMLImageElement | null;
  partnerName?: string;
  partnerImg?: HTMLImageElement | null;
}

interface FloatingText {
  x: number;
  y: number;
  vy: number;
  text: string;
  kind: FloatingTextKind;
  life: number;
  maxLife: number;
  scale: number;
}

interface SpeedLine {
  yFrac: number;
  offsetFrac: number;
  lenFrac: number;
  speed: number;
  thickness: number;
  alpha: number;
}

interface UltBanner {
  beastName: string;
  skillName: string;
  style: VfxStyle;
  visual: BeastVisualConfig;
  life: number;
  maxLife: number;
  isCombo: boolean;
  portraitImg: HTMLImageElement | null;
  partnerName?: string;
  partnerImg: HTMLImageElement | null;
  speedLines: SpeedLine[];
}

const MAX_PARTICLES = 340;
const MAX_HIT_STOP_SEC = 0.075;

const STYLE_COLORS: Record<
  VfxStyle,
  { primary: string; secondary: string; glow: string; dark: string }
> = {
  fire: { primary: '#ff7038', secondary: '#ffd166', glow: '#ff4d2e', dark: '#541509' },
  water: { primary: '#3fa9f5', secondary: '#a5f3fc', glow: '#1d6fd8', dark: '#0b2b54' },
  thunder: { primary: '#a87dff', secondary: '#fff3a1', glow: '#7b4dff', dark: '#24134a' },
  wind: { primary: '#6ce3c4', secondary: '#e4fff7', glow: '#2eb895', dark: '#0e3b30' },
  ink: { primary: '#2b2420', secondary: '#e6c278', glow: '#0f0c0a', dark: '#14100e' },
  gold: { primary: '#f2b84b', secondary: '#fff3c4', glow: '#d98a1c', dark: '#4a2e08' },
  void: { primary: '#b366ff', secondary: '#f5b8ff', glow: '#6c24c9', dark: '#21093d' },
  jade: { primary: '#44d19f', secondary: '#d8fff0', glow: '#1d966d', dark: '#0a3627' },
};

function isImageReady(img: HTMLImageElement | null | undefined): img is HTMLImageElement {
  return Boolean(img && img.complete && img.naturalWidth > 0 && img.naturalHeight > 0);
}

function drawMotifSilhouette(
  ctx: CanvasRenderingContext2D,
  motif: BeastMotif,
  r: number,
  fill: string,
  stroke: string,
): void {
  ctx.save();
  ctx.fillStyle = fill;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.6;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.beginPath();

  switch (motif) {
    case 'dragon':
    case 'serpent': {
      ctx.moveTo(-r * 0.65, r * 0.45);
      ctx.bezierCurveTo(-r * 0.7, -r * 0.2, -r * 0.15, -r * 0.72, r * 0.3, -r * 0.52);
      ctx.lineTo(r * 0.68, -r * 0.72);
      ctx.lineTo(r * 0.48, -r * 0.25);
      ctx.bezierCurveTo(r * 0.75, r * 0.05, r * 0.2, r * 0.62, -r * 0.35, r * 0.55);
      ctx.closePath();
      break;
    }
    case 'bird': {
      ctx.moveTo(0, -r * 0.72);
      ctx.quadraticCurveTo(r * 0.45, -r * 0.35, r * 0.85, -r * 0.42);
      ctx.quadraticCurveTo(r * 0.45, r * 0.05, r * 0.2, r * 0.68);
      ctx.lineTo(0, r * 0.35);
      ctx.lineTo(-r * 0.2, r * 0.68);
      ctx.quadraticCurveTo(-r * 0.45, r * 0.05, -r * 0.85, -r * 0.42);
      ctx.quadraticCurveTo(-r * 0.45, -r * 0.35, 0, -r * 0.72);
      ctx.closePath();
      break;
    }
    case 'fox': {
      ctx.moveTo(-r * 0.45, -r * 0.68);
      ctx.lineTo(-r * 0.14, -r * 0.3);
      ctx.lineTo(r * 0.14, -r * 0.3);
      ctx.lineTo(r * 0.45, -r * 0.68);
      ctx.lineTo(r * 0.52, -r * 0.05);
      ctx.quadraticCurveTo(r * 0.8, r * 0.45, 0, r * 0.68);
      ctx.quadraticCurveTo(-r * 0.8, r * 0.45, -r * 0.52, -r * 0.05);
      ctx.closePath();
      break;
    }
    case 'tiger':
    case 'kirin': {
      ctx.moveTo(-r * 0.55, -r * 0.48);
      ctx.lineTo(-r * 0.25, -r * 0.68);
      ctx.lineTo(0, -r * 0.45);
      ctx.lineTo(r * 0.25, -r * 0.68);
      ctx.lineTo(r * 0.55, -r * 0.48);
      ctx.quadraticCurveTo(r * 0.68, r * 0.15, r * 0.32, r * 0.62);
      ctx.lineTo(-r * 0.32, r * 0.62);
      ctx.quadraticCurveTo(-r * 0.68, r * 0.15, -r * 0.55, -r * 0.48);
      ctx.closePath();
      break;
    }
    case 'whale':
    case 'turtle': {
      ctx.ellipse(0, r * 0.05, r * 0.72, r * 0.46, -0.18, 0, Math.PI * 2);
      break;
    }
    default: {
      // fiend / giant: horned mythic silhouette
      ctx.moveTo(-r * 0.56, -r * 0.7);
      ctx.quadraticCurveTo(-r * 0.24, -r * 0.38, 0, -r * 0.45);
      ctx.quadraticCurveTo(r * 0.24, -r * 0.38, r * 0.56, -r * 0.7);
      ctx.quadraticCurveTo(r * 0.68, -r * 0.08, r * 0.42, r * 0.62);
      ctx.lineTo(-r * 0.42, r * 0.62);
      ctx.quadraticCurveTo(-r * 0.68, -r * 0.08, -r * 0.56, -r * 0.7);
      ctx.closePath();
      break;
    }
  }
  ctx.fill();
  ctx.stroke();
  ctx.restore();
}

export class VfxSystem {
  private particles: Particle[] = [];
  private slashes: SlashEffect[] = [];
  private slashArcs: SlashArc[] = [];
  private projectiles: Projectile[] = [];
  private hitFlashes: HitFlash[] = [];
  private bolts: LightningBolt[] = [];
  private pillars: FlamePillar[] = [];
  private waves: TidalWave[] = [];
  private runes: RuneCircle[] = [];
  private shields: ShieldBubble[] = [];
  private texts: FloatingText[] = [];
  private ultBanner: UltBanner | null = null;
  private roundBanner: { round: number; life: number; maxLife: number } | null = null;
  private shakeTime = 0;
  private shakeMaxTime = 0.001;
  private shakeIntensity = 0;
  private hitStopTime = 0;
  private hitStopLastNow = 0;

  clear(): void {
    this.particles = [];
    this.slashes = [];
    this.slashArcs = [];
    this.projectiles = [];
    this.hitFlashes = [];
    this.bolts = [];
    this.pillars = [];
    this.waves = [];
    this.runes = [];
    this.shields = [];
    this.texts = [];
    this.ultBanner = null;
    this.roundBanner = null;
    this.shakeTime = 0;
    this.shakeIntensity = 0;
    this.hitStopTime = 0;
    this.hitStopLastNow = 0;
  }

  private pushParticle(p: Particle): void {
    if (this.particles.length >= MAX_PARTICLES) {
      this.particles.shift();
    }
    this.particles.push(p);
  }

  triggerHitStop(ms: number): void {
    const clampedSec = Math.min(MAX_HIT_STOP_SEC, Math.max(0, ms / 1000));
    if (clampedSec <= 0) return;
    this.hitStopTime = Math.min(MAX_HIT_STOP_SEC, Math.max(this.hitStopTime, clampedSec));
    this.hitStopLastNow = typeof performance !== 'undefined' ? performance.now() : 0;
  }

  getTimeScale(): number {
    return this.hitStopTime > 0 ? 0 : 1;
  }

  triggerShake(intensity: number, durationMs = 240): void {
    this.shakeIntensity = Math.max(this.shakeIntensity, intensity);
    this.shakeMaxTime = Math.max(0.05, durationMs / 1000);
    this.shakeTime = this.shakeMaxTime;
  }

  getShakeOffset(): { x: number; y: number } {
    if (this.shakeTime <= 0) return { x: 0, y: 0 };
    const ratio = this.shakeTime / this.shakeMaxTime;
    const amp = this.shakeIntensity * ratio;
    return {
      x: (Math.random() * 2 - 1) * amp,
      y: (Math.random() * 2 - 1) * amp,
    };
  }

  spawnBurst(x: number, y: number, style: VfxStyle, count = 22): void {
    const palette = STYLE_COLORS[style];
    this.runes.push({
      x,
      y,
      radius: 24,
      color: palette.secondary,
      glow: palette.glow,
      life: 0.36,
      maxLife: 0.36,
      rotation: Math.random() * Math.PI,
      style,
    });
    this.pushParticle({
      x,
      y,
      prevX: x,
      prevY: y,
      vx: 0,
      vy: 0,
      size: 12,
      alpha: 0.9,
      life: 0.28,
      maxLife: 0.28,
      color: palette.secondary,
      glowColor: palette.primary,
      kind: 'ring',
      gravity: 0,
      drag: 0,
      rotation: 0,
      vRot: 0,
      swayPhase: 0,
      swayFreq: 0,
    });
    for (let i = 0; i < count; i++) {
      const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.45;
      const speed = 70 + Math.random() * 195;
      const life = 0.38 + Math.random() * 0.34;
      this.pushParticle({
        x,
        y,
        prevX: x,
        prevY: y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        size: 2.5 + Math.random() * 4.2,
        alpha: 1,
        life,
        maxLife: life,
        color:
          i % 3 === 0 ? palette.primary : i % 3 === 1 ? palette.secondary : '#fff7dc',
        glowColor: palette.glow,
        kind: style === 'ink' ? 'ink' : 'spark',
        gravity: style === 'wind' || style === 'jade' ? 25 : 85,
        drag: 1.8,
        rotation: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 9,
        swayPhase: 0,
        swayFreq: 0,
      });
    }
  }

  spawnInkSplash(x: number, y: number, color = '#1e1916', count = 16): void {
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 45 + Math.random() * 155;
      const life = 0.42 + Math.random() * 0.36;
      const isGold = i % 4 === 0;
      this.pushParticle({
        x,
        y,
        prevX: x,
        prevY: y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 22,
        size: isGold ? 2.6 + Math.random() * 3.5 : 3.8 + Math.random() * 6.8,
        alpha: 0.94,
        life,
        maxLife: life,
        color: isGold ? '#f2c96d' : color,
        glowColor: isGold ? '#d98a1c' : '#090706',
        kind: 'ink',
        gravity: 165,
        drag: 1.6,
        rotation: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 6,
        swayPhase: 0,
        swayFreq: 0,
      });
    }
  }

  spawnFlamePillar(x: number, y: number, height = 110, style: VfxStyle = 'fire'): void {
    const palette = STYLE_COLORS[style];
    this.pillars.push({
      x,
      y,
      height,
      width: 38,
      color: palette.primary,
      accent: palette.secondary,
      glow: palette.glow,
      life: 0.56,
      maxLife: 0.56,
      seed: Math.random() * Math.PI * 2,
    });
    this.pushParticle({
      x,
      y: y + 6,
      prevX: x,
      prevY: y + 6,
      vx: 0,
      vy: 0,
      size: 16,
      alpha: 0.85,
      life: 0.34,
      maxLife: 0.34,
      color: palette.secondary,
      glowColor: palette.primary,
      kind: 'ring',
      gravity: 0,
      drag: 0,
      rotation: 0,
      vRot: 0,
      swayPhase: 0,
      swayFreq: 0,
    });
    for (let i = 0; i < 16; i++) {
      const life = 0.42 + Math.random() * 0.28;
      const sx = x + (Math.random() - 0.5) * 30;
      const sy = y + 10;
      this.pushParticle({
        x: sx,
        y: sy,
        prevX: sx,
        prevY: sy,
        vx: (Math.random() - 0.5) * 52,
        vy: -(95 + Math.random() * 145),
        size: 3 + Math.random() * 5,
        alpha: 1,
        life,
        maxLife: life,
        color: i % 2 === 0 ? palette.primary : palette.secondary,
        glowColor: palette.glow,
        kind: 'flame',
        gravity: -45,
        drag: 0.8,
        rotation: 0,
        vRot: 0,
        swayPhase: Math.random() * Math.PI * 2,
        swayFreq: 7 + Math.random() * 4,
      });
    }
  }

  spawnThunderArc(x1: number, y1: number, x2: number, y2: number, color = '#cbb2ff'): void {
    const segments = 9;
    const points: { x: number; y: number }[] = [{ x: x1, y: y1 }];
    const branches: LightningBranch[] = [];
    const dx = x2 - x1;
    const dy = y2 - y1;
    const dist = Math.max(1, Math.hypot(dx, dy));
    const nx = -dy / dist;
    const ny = dx / dist;

    for (let i = 1; i < segments; i++) {
      const t = i / segments;
      const jitter = (Math.random() - 0.5) * Math.min(44, Math.max(20, dist * 0.22));
      const px = x1 + dx * t + nx * jitter;
      const py = y1 + dy * t + ny * jitter;
      points.push({ x: px, y: py });

      if (i % 2 === 1 && branches.length < 3) {
        const bAngle = Math.atan2(dy, dx) + (Math.random() > 0.5 ? 0.55 : -0.55);
        const bLen = dist * (0.18 + Math.random() * 0.14);
        const midX = px + Math.cos(bAngle) * bLen * 0.5 + (Math.random() - 0.5) * 10;
        const midY = py + Math.sin(bAngle) * bLen * 0.5 + (Math.random() - 0.5) * 10;
        const endX = px + Math.cos(bAngle) * bLen;
        const endY = py + Math.sin(bAngle) * bLen;
        branches.push({
          points: [
            { x: px, y: py },
            { x: midX, y: midY },
            { x: endX, y: endY },
          ],
          width: 1.8,
        });
      }
    }
    points.push({ x: x2, y: y2 });

    this.bolts.push({
      points,
      branches,
      color,
      glow: '#7b4dff',
      life: 0.34,
      maxLife: 0.34,
      width: 3.4,
    });
    this.spawnBurst(x2, y2, 'thunder', 12);
  }

  spawnTidalWave(
    fromX: number,
    fromY: number,
    toX: number,
    toY: number,
    color = '#4ab4ff',
  ): void {
    const dx = toX - fromX;
    const dy = toY - fromY;
    const dist = Math.max(1, Math.hypot(dx, dy));
    const speed = 390;
    const life = Math.min(0.55, dist / speed + 0.14);
    this.waves.push({
      x: fromX,
      y: fromY,
      vx: (dx / dist) * speed,
      vy: (dy / dist) * speed,
      angle: Math.atan2(dy, dx),
      radius: 26,
      color,
      life,
      maxLife: life,
      rippleTimer: 0,
    });
    this.spawnBurst(toX, toY, 'water', 14);
  }

  spawnSlashTrail(
    x1: number,
    y1: number,
    x2: number,
    y2: number,
    style: VfxStyle,
    isCrit = false,
  ): void {
    const palette = STYLE_COLORS[style];
    this.slashes.push({
      x1,
      y1,
      x2,
      y2,
      color: palette.secondary,
      glow: palette.primary,
      life: 0.3,
      maxLife: 0.3,
      width: isCrit ? 6.5 : 4,
    });
  }

  spawnSlashArc(
    x: number,
    y: number,
    angle: number,
    style: VfxStyle,
    isCrit = false,
  ): void {
    const palette = STYLE_COLORS[style];
    const baseRadius = isCrit ? 52 : 40;
    const life = isCrit ? 0.34 : 0.27;
    this.slashArcs.push({
      x,
      y,
      angle,
      radius: baseRadius,
      arcSpan: Math.PI * (isCrit ? 0.96 : 0.82),
      thickness: isCrit ? 15 : 11,
      color: palette.primary,
      glow: palette.glow,
      coreColor: palette.secondary,
      isCrit,
      life,
      maxLife: life,
      flip: 1,
    });
    if (isCrit) {
      this.slashArcs.push({
        x: x + Math.cos(angle + Math.PI * 0.5) * 6,
        y: y + Math.sin(angle + Math.PI * 0.5) * 6,
        angle: angle + 0.32,
        radius: baseRadius * 0.84,
        arcSpan: Math.PI * 0.78,
        thickness: 9,
        color: '#ffd166',
        glow: palette.primary,
        coreColor: '#ffffff',
        isCrit: true,
        life: life * 0.9,
        maxLife: life * 0.9,
        flip: -1,
      });
    }

    // Ink-gold directional splash along the slash arc
    const splashCount = isCrit ? 14 : 8;
    for (let i = 0; i < splashCount; i++) {
      const tangent = angle + (Math.random() - 0.5) * 1.1;
      const speed = 75 + Math.random() * (isCrit ? 170 : 120);
      const pLife = 0.28 + Math.random() * 0.22;
      const isInk = i % 3 === 0;
      this.pushParticle({
        x: x + Math.cos(tangent) * 12,
        y: y + Math.sin(tangent) * 12,
        prevX: x,
        prevY: y,
        vx: Math.cos(tangent) * speed,
        vy: Math.sin(tangent) * speed,
        size: isInk ? 3.5 + Math.random() * 4 : 2 + Math.random() * 2.8,
        alpha: 0.95,
        life: pLife,
        maxLife: pLife,
        color: isInk ? '#18120f' : i % 2 === 0 ? '#ffe08a' : palette.secondary,
        glowColor: isInk ? '#080605' : palette.glow,
        kind: isInk ? 'ink' : 'spark',
        gravity: isInk ? 130 : 35,
        drag: 2.2,
        rotation: tangent,
        vRot: (Math.random() - 0.5) * 6,
        swayPhase: 0,
        swayFreq: 0,
      });
    }
  }

  spawnProjectile(
    x1: number,
    y1: number,
    x2: number,
    y2: number,
    style: VfxStyle,
    isUlt = false,
  ): void {
    const dx = x2 - x1;
    const dy = y2 - y1;
    const dist = Math.max(1, Math.hypot(dx, dy));
    const nx = -dy / dist;
    const ny = dx / dist;
    const arcLift = Math.min(48, dist * 0.18) * (dy >= 0 ? -1 : -0.7);
    this.projectiles.push({
      x1,
      y1,
      x2,
      y2,
      ctrlX: (x1 + x2) * 0.5 + nx * arcLift,
      ctrlY: (y1 + y2) * 0.5 + ny * arcLift - Math.min(26, dist * 0.1),
      progress: 0,
      duration: isUlt ? 0.25 : 0.19,
      style,
      isUlt,
      trail: [{ x: x1, y: y1 }],
      sparkAccum: 0,
    });
  }

  spawnHitFlash(x: number, y: number, style: VfxStyle, isCrit = false): void {
    const palette = STYLE_COLORS[style];
    const life = isCrit ? 0.34 : 0.24;
    this.hitFlashes.push({
      x,
      y,
      style,
      isCrit,
      life,
      maxLife: life,
      rotation: (Math.random() - 0.5) * 0.45,
      maxRadius: isCrit ? 58 : 38,
    });

    // Expanding concentric shockwave ring
    this.pushParticle({
      x,
      y,
      prevX: x,
      prevY: y,
      vx: 0,
      vy: 0,
      size: isCrit ? 16 : 11,
      alpha: 0.95,
      life: isCrit ? 0.32 : 0.24,
      maxLife: isCrit ? 0.32 : 0.24,
      color: isCrit ? '#ffe494' : palette.secondary,
      glowColor: palette.primary,
      kind: 'ring',
      gravity: 0,
      drag: 0,
      rotation: 0,
      vRot: 0,
      swayPhase: 0,
      swayFreq: 0,
    });

    if (isCrit) {
      this.pushParticle({
        x,
        y,
        prevX: x,
        prevY: y,
        vx: 0,
        vy: 0,
        size: 10,
        alpha: 0.9,
        life: 0.4,
        maxLife: 0.4,
        color: palette.primary,
        glowColor: palette.glow,
        kind: 'ring',
        gravity: 0,
        drag: 0,
        rotation: 0,
        vRot: 0,
        swayPhase: 0,
        swayFreq: 0,
      });
    }

    // Ink droplet splash + fast radial sparks
    const inkCount = isCrit ? 10 : 6;
    this.spawnInkSplash(x, y, '#17120f', inkCount);
    const sparkCount = isCrit ? 12 : 6;
    for (let i = 0; i < sparkCount; i++) {
      const a = Math.random() * Math.PI * 2;
      const spd = 95 + Math.random() * (isCrit ? 180 : 120);
      const sLife = 0.22 + Math.random() * 0.16;
      this.pushParticle({
        x,
        y,
        prevX: x,
        prevY: y,
        vx: Math.cos(a) * spd,
        vy: Math.sin(a) * spd,
        size: 2 + Math.random() * 2.5,
        alpha: 1,
        life: sLife,
        maxLife: sLife,
        color: i % 2 === 0 ? '#ffffff' : palette.secondary,
        glowColor: palette.primary,
        kind: 'spark',
        gravity: 40,
        drag: 2.5,
        rotation: a,
        vRot: 0,
        swayPhase: 0,
        swayFreq: 0,
      });
    }
  }

  spawnCelebrationPetals(width: number, height: number, victory: boolean): void {
    const count = victory ? 32 : 24;
    for (let i = 0; i < count; i++) {
      const x = Math.random() * width;
      const y = victory ? -12 - Math.random() * height * 0.35 : height * (0.25 + Math.random() * 0.75);
      const life = victory ? 1.8 + Math.random() * 1.4 : 1.5 + Math.random() * 1.2;
      if (victory) {
        this.pushParticle({
          x,
          y,
          prevX: x,
          prevY: y,
          vx: (Math.random() - 0.35) * 32,
          vy: 42 + Math.random() * 48,
          size: 4 + Math.random() * 4.5,
          alpha: 0.92,
          life,
          maxLife: life,
          color: i % 3 === 0 ? '#fff2b8' : i % 3 === 1 ? '#f2b84b' : '#ffd685',
          glowColor: '#d98a1c',
          kind: 'petal',
          gravity: 6,
          drag: 0.2,
          rotation: Math.random() * Math.PI * 2,
          vRot: (Math.random() - 0.5) * 3.5,
          swayPhase: Math.random() * Math.PI * 2,
          swayFreq: 2.8 + Math.random() * 2,
        });
      } else {
        this.pushParticle({
          x,
          y,
          prevX: x,
          prevY: y,
          vx: (Math.random() - 0.5) * 24,
          vy: -(16 + Math.random() * 26),
          size: 3.5 + Math.random() * 5.5,
          alpha: 0.68,
          life,
          maxLife: life,
          color: i % 4 === 0 ? '#6e7c8a' : '#26211e',
          glowColor: '#100d0b',
          kind: 'ash',
          gravity: -4,
          drag: 0.4,
          rotation: Math.random() * Math.PI * 2,
          vRot: (Math.random() - 0.5) * 1.8,
          swayPhase: Math.random() * Math.PI * 2,
          swayFreq: 1.6 + Math.random() * 1.4,
        });
      }
    }
  }

  spawnGoldenRunes(x: number, y: number, radius = 36, style: VfxStyle = 'gold'): void {
    const palette = STYLE_COLORS[style];
    this.runes.push({
      x,
      y,
      radius,
      color: palette.secondary,
      glow: palette.glow,
      life: 0.78,
      maxLife: 0.78,
      rotation: Math.random() * Math.PI,
      style,
    });
  }

  spawnHealMotes(x: number, y: number, count = 14): void {
    for (let i = 0; i < count; i++) {
      const px = x + (Math.random() - 0.5) * 44;
      const py = y + 18 + Math.random() * 14;
      const life = 0.65 + Math.random() * 0.35;
      this.pushParticle({
        x: px,
        y: py,
        prevX: px,
        prevY: py,
        vx: (Math.random() - 0.5) * 26,
        vy: -(52 + Math.random() * 68),
        size: 3 + Math.random() * 3.5,
        alpha: 0.95,
        life,
        maxLife: life,
        color: i % 2 === 0 ? '#6ce3c4' : '#d8fff0',
        glowColor: '#2eb895',
        kind: 'mote',
        gravity: -16,
        drag: 0.5,
        rotation: 0,
        vRot: 0,
        swayPhase: Math.random() * Math.PI * 2,
        swayFreq: 3.6,
      });
    }
  }

  spawnShieldBarrier(x: number, y: number, radius = 34, color = '#e6c278'): void {
    this.shields.push({
      x,
      y,
      radius,
      color,
      life: 0.68,
      maxLife: 0.68,
    });
  }

  spawnSkillVfx(
    style: VfxStyle,
    sourceX: number,
    sourceY: number,
    targetX: number,
    targetY: number,
    isUltimate: boolean,
  ): void {
    const burstCount = isUltimate ? 26 : 16;
    const attackAngle = Math.atan2(targetY - sourceY, targetX - sourceX);
    switch (style) {
      case 'fire':
        this.spawnFlamePillar(targetX, targetY, isUltimate ? 140 : 98, 'fire');
        this.spawnBurst(targetX, targetY, 'fire', burstCount);
        this.spawnHitFlash(targetX, targetY, 'fire', isUltimate);
        break;
      case 'water':
        this.spawnTidalWave(sourceX, sourceY, targetX, targetY, '#4cb8ff');
        this.spawnHitFlash(targetX, targetY, 'water', isUltimate);
        break;
      case 'thunder':
        this.spawnThunderArc(targetX, targetY - 148, targetX, targetY, '#e9d8ff');
        if (isUltimate) {
          this.spawnThunderArc(sourceX, sourceY, targetX, targetY, '#fff3a1');
        }
        this.spawnHitFlash(targetX, targetY, 'thunder', isUltimate);
        break;
      case 'wind':
        this.spawnSlashArc(targetX, targetY, attackAngle - 0.35, 'wind', isUltimate);
        this.spawnSlashTrail(targetX - 36, targetY - 28, targetX + 36, targetY + 28, 'wind', isUltimate);
        this.spawnBurst(targetX, targetY, 'wind', burstCount);
        break;
      case 'ink':
        this.spawnInkSplash(targetX, targetY, '#1c1613', burstCount);
        this.spawnSlashArc(targetX, targetY, attackAngle + 0.25, 'ink', isUltimate);
        this.spawnSlashTrail(targetX - 38, targetY + 22, targetX + 38, targetY - 22, 'ink', isUltimate);
        break;
      case 'gold':
        this.spawnGoldenRunes(targetX, targetY, isUltimate ? 50 : 36, 'gold');
        this.spawnBurst(targetX, targetY, 'gold', burstCount);
        this.spawnHitFlash(targetX, targetY, 'gold', isUltimate);
        break;
      case 'void':
        this.spawnGoldenRunes(targetX, targetY, isUltimate ? 48 : 34, 'void');
        this.spawnInkSplash(targetX, targetY, '#3a1a5e', burstCount);
        this.spawnHitFlash(targetX, targetY, 'void', isUltimate);
        break;
      case 'jade':
        this.spawnHealMotes(targetX, targetY, burstCount);
        this.spawnGoldenRunes(targetX, targetY, 34, 'jade');
        break;
    }
    if (isUltimate) {
      this.triggerShake(7.5, 260);
    }
  }

  spawnFloatingText(x: number, y: number, text: string, kind: FloatingTextKind): void {
    const nearbyCount = this.texts.filter(
      (t) => Math.abs(t.x - x) < 48 && Math.abs(t.y - y) < 36,
    ).length;
    const adjustedY = y - Math.min(4, nearbyCount) * 20;
    const life = kind === 'crit' ? 1.08 : 0.88;
    this.texts.push({
      x: x + (Math.random() - 0.5) * 18,
      y: adjustedY,
      vy: kind === 'crit' ? -56 : -40,
      text,
      kind,
      life,
      maxLife: life,
      scale: kind === 'crit' ? 1.28 : kind === 'advantage' ? 1.08 : 1,
    });
  }

  triggerRoundBanner(round: number): void {
    this.roundBanner = {
      round,
      life: 0.78,
      maxLife: 0.78,
    };
  }

  spawnKoScatter(x: number, y: number): void {
    this.spawnInkSplash(x, y, '#140f0c', 22);
    this.spawnHitFlash(x, y, 'ink', true);
    for (let i = 0; i < 18; i++) {
      const angle = (Math.PI * 2 * i) / 18 + (Math.random() - 0.5) * 0.35;
      const speed = 75 + Math.random() * 145;
      const life = 0.52 + Math.random() * 0.3;
      const isGold = i % 3 === 0;
      this.pushParticle({
        x,
        y,
        prevX: x,
        prevY: y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 25,
        size: 2.5 + Math.random() * 4.2,
        alpha: 0.95,
        life,
        maxLife: life,
        color: isGold ? '#e6c278' : '#1b1512',
        glowColor: isGold ? '#d98a1c' : '#090706',
        kind: isGold ? 'spark' : 'ink',
        gravity: 110,
        drag: 1.5,
        rotation: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 8,
        swayPhase: 0,
        swayFreq: 0,
      });
    }
    this.triggerShake(5.5, 200);
  }

  private buildSpeedLines(count: number): SpeedLine[] {
    const lines: SpeedLine[] = [];
    for (let i = 0; i < count; i++) {
      lines.push({
        yFrac: 0.04 + ((i * 0.087) % 0.92),
        offsetFrac: (i * 0.31) % 1,
        lenFrac: 0.22 + ((i * 0.17) % 0.45),
        speed: 1.8 + (i % 5) * 0.45,
        thickness: i % 3 === 0 ? 2.4 : 1.2,
        alpha: 0.22 + (i % 4) * 0.14,
      });
    }
    return lines;
  }

  triggerUltBanner(
    beastName: string,
    skillName: string,
    style: VfxStyle,
    visual: BeastVisualConfig,
    opts?: UltBannerOptions,
  ): void {
    const isCombo = Boolean(opts?.isCombo);
    const duration = isCombo ? 1.35 : 1.1;
    this.ultBanner = {
      beastName,
      skillName,
      style,
      visual,
      life: duration,
      maxLife: duration,
      isCombo,
      portraitImg: opts?.portraitImg ?? null,
      partnerName: opts?.partnerName,
      partnerImg: opts?.partnerImg ?? null,
      speedLines: this.buildSpeedLines(isCombo ? 18 : 14),
    };
  }

  triggerComboBanner(
    comboName: string,
    casterNames: string[],
    style: VfxStyle,
    opts?: Omit<UltBannerOptions, 'isCombo'>,
  ): void {
    const palette = STYLE_COLORS[style];
    this.ultBanner = {
      beastName: opts?.partnerName ? casterNames[0] ?? '' : casterNames.join(' × '),
      skillName: comboName,
      style,
      visual: {
        primaryColor: '#e6c278',
        secondaryColor: palette.glow,
        accentColor: '#fff5cc',
        auraColor: '#ffd466',
        motif: 'dragon',
      },
      life: 1.35,
      maxLife: 1.35,
      isCombo: true,
      portraitImg: opts?.portraitImg ?? null,
      partnerName: opts?.partnerName,
      partnerImg: opts?.partnerImg ?? null,
      speedLines: this.buildSpeedLines(18),
    };
  }

  spawnComboShockwave(cx: number, cy: number, style: VfxStyle): void {
    this.runes.push({
      x: cx,
      y: cy,
      radius: 56,
      color: '#ffe49c',
      glow: '#d98a1c',
      life: 0.76,
      maxLife: 0.76,
      rotation: 0,
      style: 'gold',
    });
    this.runes.push({
      x: cx,
      y: cy,
      radius: 96,
      color: STYLE_COLORS[style].secondary,
      glow: STYLE_COLORS[style].glow,
      life: 0.88,
      maxLife: 0.88,
      rotation: Math.PI / 6,
      style,
    });
    this.spawnHitFlash(cx, cy, style, true);
    this.spawnInkSplash(cx, cy, '#16110e', 24);
    this.spawnBurst(cx, cy, 'gold', 28);
    this.spawnBurst(cx, cy, style, 24);
    this.triggerShake(11, 360);
  }

  update(dt: number): void {
    if (this.hitStopTime > 0) {
      let step = dt;
      if (step <= 0 && typeof performance !== 'undefined') {
        const now = performance.now();
        if (this.hitStopLastNow > 0) {
          step = Math.min(0.05, Math.max(0, (now - this.hitStopLastNow) / 1000));
        }
        this.hitStopLastNow = now;
      } else if (typeof performance !== 'undefined') {
        this.hitStopLastNow = performance.now();
      }
      this.hitStopTime = Math.max(0, this.hitStopTime - step);
      return;
    }

    const safeDt = Math.max(0, Math.min(0.1, dt));
    if (safeDt <= 0) return;

    if (this.shakeTime > 0) {
      this.shakeTime = Math.max(0, this.shakeTime - safeDt);
    }

    // Update projectiles and trigger impact VFX on arrival
    for (const pr of this.projectiles) {
      pr.progress += safeDt / pr.duration;
      const t = Math.min(1, pr.progress);
      const omt = 1 - t;
      const px = omt * omt * pr.x1 + 2 * omt * t * pr.ctrlX + t * t * pr.x2;
      const py = omt * omt * pr.y1 + 2 * omt * t * pr.ctrlY + t * t * pr.y2;
      pr.trail.push({ x: px, y: py });
      if (pr.trail.length > 10) {
        pr.trail.shift();
      }
      pr.sparkAccum += safeDt;
      if (pr.sparkAccum >= 0.025) {
        pr.sparkAccum = 0;
        const pal = STYLE_COLORS[pr.style];
        const sLife = 0.22;
        this.pushParticle({
          x: px + (Math.random() - 0.5) * 6,
          y: py + (Math.random() - 0.5) * 6,
          prevX: px,
          prevY: py,
          vx: (Math.random() - 0.5) * 38,
          vy: (Math.random() - 0.5) * 38,
          size: pr.isUlt ? 3 : 2.2,
          alpha: 0.9,
          life: sLife,
          maxLife: sLife,
          color: pal.secondary,
          glowColor: pal.glow,
          kind: 'spark',
          gravity: 10,
          drag: 2.5,
          rotation: 0,
          vRot: 0,
          swayPhase: 0,
          swayFreq: 0,
        });
      }
      if (pr.progress >= 1) {
        this.spawnHitFlash(pr.x2, pr.y2, pr.style, pr.isUlt);
        this.spawnBurst(pr.x2, pr.y2, pr.style, pr.isUlt ? 22 : 12);
      }
    }
    this.projectiles = this.projectiles.filter((pr) => pr.progress < 1);

    for (const p of this.particles) {
      p.life -= safeDt;
      p.prevX = p.x;
      p.prevY = p.y;
      if (p.kind === 'ring') {
        p.size += (p.maxLife > 0.3 ? 135 : 105) * safeDt;
      } else {
        const dragFactor = Math.max(0, 1 - p.drag * safeDt);
        p.vx *= dragFactor;
        p.vy *= dragFactor;
        p.vy += p.gravity * safeDt;
        p.swayPhase += p.swayFreq * safeDt;
        const swayX =
          p.kind === 'petal' || p.kind === 'ash' || p.kind === 'mote'
            ? Math.sin(p.swayPhase) * (p.kind === 'petal' ? 28 : 16)
            : 0;
        p.x += (p.vx + swayX) * safeDt;
        p.y += p.vy * safeDt;
        p.rotation += p.vRot * safeDt;
      }
      p.alpha = Math.max(0, p.life / p.maxLife);
    }
    this.particles = this.particles.filter((p) => p.life > 0);

    for (const s of this.slashes) s.life -= safeDt;
    this.slashes = this.slashes.filter((s) => s.life > 0);

    for (const sa of this.slashArcs) sa.life -= safeDt;
    this.slashArcs = this.slashArcs.filter((sa) => sa.life > 0);

    for (const hf of this.hitFlashes) hf.life -= safeDt;
    this.hitFlashes = this.hitFlashes.filter((hf) => hf.life > 0);

    for (const b of this.bolts) b.life -= safeDt;
    this.bolts = this.bolts.filter((b) => b.life > 0);

    for (const f of this.pillars) f.life -= safeDt;
    this.pillars = this.pillars.filter((f) => f.life > 0);

    for (const w of this.waves) {
      w.life -= safeDt;
      w.x += w.vx * safeDt;
      w.y += w.vy * safeDt;
      w.radius += 34 * safeDt;
      w.rippleTimer += safeDt;
      if (w.rippleTimer >= 0.065) {
        w.rippleTimer = 0;
        this.pushParticle({
          x: w.x,
          y: w.y,
          prevX: w.x,
          prevY: w.y,
          vx: 0,
          vy: 0,
          size: w.radius * 0.45,
          alpha: 0.72,
          life: 0.28,
          maxLife: 0.28,
          color: '#a5f3fc',
          glowColor: w.color,
          kind: 'ring',
          gravity: 0,
          drag: 0,
          rotation: 0,
          vRot: 0,
          swayPhase: 0,
          swayFreq: 0,
        });
      }
    }
    this.waves = this.waves.filter((w) => w.life > 0);

    for (const r of this.runes) {
      r.life -= safeDt;
      r.rotation += safeDt * 2.1;
    }
    this.runes = this.runes.filter((r) => r.life > 0);

    for (const s of this.shields) s.life -= safeDt;
    this.shields = this.shields.filter((s) => s.life > 0);

    for (const t of this.texts) {
      t.life -= safeDt;
      t.y += t.vy * safeDt;
      t.vy *= Math.pow(0.94, safeDt * 60);
    }
    this.texts = this.texts.filter((t) => t.life > 0);

    if (this.ultBanner) {
      this.ultBanner.life -= safeDt;
      if (this.ultBanner.life <= 0) {
        this.ultBanner = null;
      }
    }

    if (this.roundBanner) {
      this.roundBanner.life -= safeDt;
      if (this.roundBanner.life <= 0) {
        this.roundBanner = null;
      }
    }
  }

  private renderRunes(ctx: CanvasRenderingContext2D): void {
    for (const r of this.runes) {
      const progress = 1 - r.life / r.maxLife;
      const alpha = progress < 0.15 ? progress / 0.15 : Math.max(0, r.life / r.maxLife);
      const scale = progress < 0.18 ? 0.65 + (progress / 0.18) * 0.35 : 1 + progress * 0.08;
      const rad = r.radius * scale;

      ctx.save();
      ctx.translate(r.x, r.y);
      ctx.globalAlpha = alpha * 0.86;

      // Soft elemental floor glow
      const halo = ctx.createRadialGradient(0, 0, rad * 0.1, 0, 0, rad * 1.15);
      halo.addColorStop(0, 'rgba(255, 245, 204, 0.18)');
      halo.addColorStop(0.6, 'rgba(230, 194, 120, 0.08)');
      halo.addColorStop(1, 'rgba(0, 0, 0, 0)');
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(0, 0, rad * 1.15, 0, Math.PI * 2);
      ctx.fill();

      // Outer Bagua ring + 8 trigram glyphs
      ctx.save();
      ctx.rotate(r.rotation);
      ctx.strokeStyle = r.color;
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.arc(0, 0, rad, 0, Math.PI * 2);
      ctx.stroke();

      ctx.lineWidth = 1.1;
      ctx.beginPath();
      ctx.arc(0, 0, rad * 0.84, 0, Math.PI * 2);
      ctx.stroke();

      // Eight Bagua trigrams (3 bars each)
      for (let i = 0; i < 8; i++) {
        ctx.save();
        ctx.rotate((i * Math.PI) / 4);
        for (let b = 0; b < 3; b++) {
          const yBar = -rad * (0.87 + b * 0.045);
          const broken = ((i >> b) & 1) === 1;
          ctx.beginPath();
          if (broken) {
            ctx.moveTo(-4.5, yBar);
            ctx.lineTo(-1.2, yBar);
            ctx.moveTo(1.2, yBar);
            ctx.lineTo(4.5, yBar);
          } else {
            ctx.moveTo(-4.5, yBar);
            ctx.lineTo(4.5, yBar);
          }
          ctx.stroke();
        }
        ctx.restore();
      }
      ctx.restore();

      // Counter-rotating inner hexagram / taiji seal
      ctx.save();
      ctx.rotate(-r.rotation * 1.35);
      ctx.strokeStyle = r.glow;
      ctx.lineWidth = 1.4;
      for (let tri = 0; tri < 2; tri++) {
        ctx.beginPath();
        for (let i = 0; i < 3; i++) {
          const a = (i * Math.PI * 2) / 3 + (tri * Math.PI) / 3;
          const px = Math.cos(a) * rad * 0.72;
          const py = Math.sin(a) * rad * 0.72;
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.closePath();
        ctx.stroke();
      }
      ctx.restore();

      ctx.restore();
    }
  }

  private renderFlamePillars(ctx: CanvasRenderingContext2D): void {
    for (const f of this.pillars) {
      const progress = 1 - f.life / f.maxLife;
      const alpha = Math.max(0, f.life / f.maxLife);
      const curl = Math.sin(progress * 18 + f.seed) * 7;
      const h = f.height * (progress < 0.2 ? 0.5 + (progress / 0.2) * 0.5 : 1);

      ctx.save();
      ctx.globalAlpha = alpha * 0.9;

      // Outer swirling flame plume
      const outerGrad = ctx.createLinearGradient(f.x, f.y + 14, f.x + curl, f.y - h);
      outerGrad.addColorStop(0, f.accent);
      outerGrad.addColorStop(0.45, f.color);
      outerGrad.addColorStop(0.85, f.glow);
      outerGrad.addColorStop(1, 'rgba(255, 70, 20, 0)');
      ctx.fillStyle = outerGrad;
      ctx.beginPath();
      ctx.moveTo(f.x - f.width * 0.65, f.y + 14);
      ctx.bezierCurveTo(
        f.x - f.width * 0.55,
        f.y - h * 0.32,
        f.x - f.width * 0.15 + curl,
        f.y - h * 0.72,
        f.x + curl * 0.7,
        f.y - h,
      );
      ctx.bezierCurveTo(
        f.x + f.width * 0.35 + curl,
        f.y - h * 0.68,
        f.x + f.width * 0.55,
        f.y - h * 0.28,
        f.x + f.width * 0.65,
        f.y + 14,
      );
      ctx.closePath();
      ctx.fill();

      // Inner bright incandescent core
      const coreGrad = ctx.createLinearGradient(f.x, f.y + 10, f.x, f.y - h * 0.72);
      coreGrad.addColorStop(0, '#fff7dc');
      coreGrad.addColorStop(0.55, f.accent);
      coreGrad.addColorStop(1, 'rgba(255, 220, 130, 0)');
      ctx.fillStyle = coreGrad;
      ctx.beginPath();
      ctx.moveTo(f.x - f.width * 0.3, f.y + 10);
      ctx.quadraticCurveTo(f.x - f.width * 0.14 - curl * 0.4, f.y - h * 0.45, f.x - curl * 0.3, f.y - h * 0.74);
      ctx.quadraticCurveTo(f.x + f.width * 0.18 - curl * 0.3, f.y - h * 0.45, f.x + f.width * 0.3, f.y + 10);
      ctx.closePath();
      ctx.fill();

      ctx.restore();
    }
  }

  private renderTidalWaves(ctx: CanvasRenderingContext2D): void {
    for (const w of this.waves) {
      const alpha = Math.max(0, w.life / w.maxLife);
      ctx.save();
      ctx.translate(w.x, w.y);
      ctx.rotate(w.angle);
      ctx.globalAlpha = alpha * 0.88;

      // Outer surging tide crest
      ctx.strokeStyle = w.color;
      ctx.lineWidth = 6;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.arc(0, 0, w.radius, -Math.PI * 0.48, Math.PI * 0.48);
      ctx.stroke();

      // Mid foam highlight
      ctx.strokeStyle = '#a5f3fc';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(-3, 0, w.radius * 0.84, -Math.PI * 0.4, Math.PI * 0.4);
      ctx.stroke();

      // Inner bright seafoam crest
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(-5, 0, w.radius * 0.68, -Math.PI * 0.32, Math.PI * 0.32);
      ctx.stroke();

      ctx.restore();
    }
  }

  private renderBolts(ctx: CanvasRenderingContext2D): void {
    const strokePolyline = (pts: { x: number; y: number }[]) => {
      ctx.beginPath();
      pts.forEach((pt, idx) => {
        if (idx === 0) ctx.moveTo(pt.x, pt.y);
        else ctx.lineTo(pt.x, pt.y);
      });
      ctx.stroke();
    };

    for (const b of this.bolts) {
      const alpha = Math.max(0, b.life / b.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';

      // Outer violet-thunder aura
      ctx.strokeStyle = b.glow;
      ctx.lineWidth = b.width * 2.6;
      strokePolyline(b.points);
      for (const br of b.branches) {
        ctx.lineWidth = br.width * 2.1;
        strokePolyline(br.points);
      }

      // Mid electric arc
      ctx.shadowColor = b.color;
      ctx.shadowBlur = 12;
      ctx.strokeStyle = b.color;
      ctx.lineWidth = b.width * 1.45;
      strokePolyline(b.points);
      for (const br of b.branches) {
        ctx.lineWidth = br.width * 1.25;
        strokePolyline(br.points);
      }

      // Crisp incandescent core
      ctx.shadowBlur = 0;
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = Math.max(1.2, b.width * 0.65);
      strokePolyline(b.points);
      for (const br of b.branches) {
        ctx.lineWidth = 1;
        strokePolyline(br.points);
      }

      ctx.restore();
    }
  }

  private renderSlashes(ctx: CanvasRenderingContext2D): void {
    for (const s of this.slashes) {
      const alpha = Math.max(0, s.life / s.maxLife);
      const midX = (s.x1 + s.x2) * 0.5 + 10;
      const midY = (s.y1 + s.y2) * 0.5 - 12;

      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.lineCap = 'round';

      ctx.shadowColor = s.glow;
      ctx.shadowBlur = 12;
      ctx.strokeStyle = s.color;
      ctx.lineWidth = s.width * alpha + 1.4;
      ctx.beginPath();
      ctx.moveTo(s.x1, s.y1);
      ctx.quadraticCurveTo(midX, midY, s.x2, s.y2);
      ctx.stroke();

      ctx.shadowBlur = 0;
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = Math.max(1, (s.width * alpha) * 0.45);
      ctx.beginPath();
      ctx.moveTo(s.x1, s.y1);
      ctx.quadraticCurveTo(midX, midY, s.x2, s.y2);
      ctx.stroke();
      ctx.restore();
    }

    // Dual-layer crescent sword-qi / claw-mark arcs
    for (const sa of this.slashArcs) {
      const progress = 1 - sa.life / sa.maxLife;
      const alpha = progress < 0.15 ? progress / 0.15 : Math.max(0, sa.life / sa.maxLife);
      const expand = 0.85 + progress * 0.34;
      const rOuter = sa.radius * expand;
      const rInner = Math.max(4, rOuter - sa.thickness * (0.4 + 0.6 * (1 - progress)));
      const halfSpan = sa.arcSpan * 0.5;

      ctx.save();
      ctx.translate(sa.x, sa.y);
      ctx.rotate(sa.angle);
      if (sa.flip < 0) ctx.scale(1, -1);
      ctx.globalAlpha = alpha;

      // Outer crescent blade body (two offset arcs forming razor tips)
      const grad = ctx.createRadialGradient(0, 0, rInner * 0.85, 0, 0, rOuter * 1.05);
      grad.addColorStop(0, sa.glow);
      grad.addColorStop(0.65, sa.color);
      grad.addColorStop(1, sa.coreColor);

      ctx.shadowColor = sa.glow;
      ctx.shadowBlur = sa.isCrit ? 16 : 10;
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(0, 0, rOuter, -halfSpan, halfSpan);
      ctx.arc(-sa.thickness * 0.42, 0, rInner, halfSpan, -halfSpan, true);
      ctx.closePath();
      ctx.fill();

      // Secondary inner razor edge
      ctx.shadowBlur = 0;
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = sa.isCrit ? 2.2 : 1.6;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.arc(1.5, 0, rOuter * 0.96, -halfSpan * 0.78, halfSpan * 0.78);
      ctx.stroke();

      ctx.restore();
    }
  }

  private renderProjectiles(ctx: CanvasRenderingContext2D): void {
    for (const pr of this.projectiles) {
      if (pr.trail.length === 0) continue;
      const pal = STYLE_COLORS[pr.style];
      const head = pr.trail[pr.trail.length - 1];

      ctx.save();
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      // Tapering ribbon tail
      for (let i = 1; i < pr.trail.length; i++) {
        const p0 = pr.trail[i - 1];
        const p1 = pr.trail[i];
        const ratio = i / pr.trail.length;
        ctx.globalAlpha = ratio * 0.78;
        ctx.strokeStyle = i > pr.trail.length - 3 ? pal.secondary : pal.primary;
        ctx.lineWidth = (pr.isUlt ? 10 : 6.5) * ratio;
        ctx.beginPath();
        ctx.moveTo(p0.x, p0.y);
        ctx.lineTo(p1.x, p1.y);
        ctx.stroke();
      }

      // Glowing spirit-orb head
      const headR = pr.isUlt ? 15 : 10;
      ctx.globalAlpha = 0.42;
      ctx.fillStyle = pal.glow;
      ctx.beginPath();
      ctx.arc(head.x, head.y, headR * 1.45, 0, Math.PI * 2);
      ctx.fill();

      ctx.globalAlpha = 0.92;
      ctx.fillStyle = pal.secondary;
      ctx.beginPath();
      ctx.arc(head.x, head.y, headR * 0.72, 0, Math.PI * 2);
      ctx.fill();

      ctx.globalAlpha = 1;
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.arc(head.x, head.y, headR * 0.36, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
    }
  }

  private renderHitFlashes(ctx: CanvasRenderingContext2D): void {
    for (const hf of this.hitFlashes) {
      const progress = 1 - hf.life / hf.maxLife;
      const alpha = Math.max(0, 1 - progress);
      const pal = STYLE_COLORS[hf.style];
      const starLen = hf.maxRadius * (0.45 + progress * 0.75);
      const starThick = (hf.isCrit ? 7.5 : 5) * (1 - progress * 0.65);

      ctx.save();
      ctx.translate(hf.x, hf.y);
      ctx.rotate(hf.rotation);

      // Core instant flash disc
      if (progress < 0.45) {
        const discAlpha = (1 - progress / 0.45) * 0.85;
        ctx.globalAlpha = discAlpha;
        const grad = ctx.createRadialGradient(0, 0, 2, 0, 0, hf.maxRadius * 0.7);
        grad.addColorStop(0, '#ffffff');
        grad.addColorStop(0.45, pal.secondary);
        grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(0, 0, hf.maxRadius * 0.7, 0, Math.PI * 2);
        ctx.fill();
      }

      // Cross star flare (4-point main + 4-point diagonal on crit)
      ctx.globalAlpha = alpha;
      const drawNeedle = (len: number, thick: number, fill: string) => {
        ctx.fillStyle = fill;
        ctx.beginPath();
        ctx.moveTo(0, -len);
        ctx.lineTo(thick, 0);
        ctx.lineTo(0, len);
        ctx.lineTo(-thick, 0);
        ctx.closePath();
        ctx.fill();

        ctx.beginPath();
        ctx.moveTo(-len * 0.9, 0);
        ctx.lineTo(0, thick);
        ctx.lineTo(len * 0.9, 0);
        ctx.lineTo(0, -thick);
        ctx.closePath();
        ctx.fill();
      };

      drawNeedle(starLen, starThick, pal.primary);
      drawNeedle(starLen * 0.72, starThick * 0.55, '#ffffff');

      if (hf.isCrit) {
        ctx.rotate(Math.PI / 4);
        drawNeedle(starLen * 0.62, starThick * 0.55, pal.secondary);
      }

      ctx.restore();
    }
  }

  private renderShields(ctx: CanvasRenderingContext2D): void {
    for (const sh of this.shields) {
      const progress = 1 - sh.life / sh.maxLife;
      const alpha = Math.max(0, sh.life / sh.maxLife);
      const rad = sh.radius * (progress < 0.15 ? 0.75 + (progress / 0.15) * 0.25 : 1);

      ctx.save();
      ctx.translate(sh.x, sh.y);
      ctx.globalAlpha = alpha * 0.78;

      const grad = ctx.createRadialGradient(0, 0, rad * 0.2, 0, 0, rad);
      grad.addColorStop(0, 'rgba(255, 244, 200, 0.04)');
      grad.addColorStop(0.75, 'rgba(230, 194, 120, 0.16)');
      grad.addColorStop(1, 'rgba(255, 232, 168, 0.34)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(0, 0, rad, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = sh.color;
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.arc(0, 0, rad, 0, Math.PI * 2);
      ctx.stroke();

      // Rotating hexagonal barrier lattice
      ctx.rotate(progress * 1.2);
      ctx.strokeStyle = 'rgba(255, 245, 214, 0.65)';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI) / 3;
        const px = Math.cos(a) * rad * 0.88;
        const py = Math.sin(a) * rad * 0.88;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.stroke();
      ctx.restore();
    }
  }

  private renderParticles(ctx: CanvasRenderingContext2D): void {
    for (const p of this.particles) {
      ctx.save();
      if (p.kind === 'ring') {
        ctx.globalAlpha = p.alpha * 0.85;
        ctx.strokeStyle = p.glowColor;
        ctx.lineWidth = 4 * p.alpha + 1;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.stroke();

        ctx.strokeStyle = p.color;
        ctx.lineWidth = 1.6 * p.alpha + 0.6;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size * 0.94, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
        continue;
      }

      if (p.kind === 'ink') {
        ctx.globalAlpha = p.alpha;
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rotation);
        ctx.fillStyle = p.color;
        ctx.beginPath();
        ctx.ellipse(0, 0, p.size, p.size * 0.68, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.beginPath();
        ctx.arc(p.size * 1.15, -p.size * 0.25, p.size * 0.28, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
        continue;
      }

      if (p.kind === 'petal') {
        const tilt = 0.45 + 0.55 * Math.abs(Math.cos(p.swayPhase));
        ctx.globalAlpha = p.alpha * 0.28;
        ctx.fillStyle = p.glowColor;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size * 1.5, 0, Math.PI * 2);
        ctx.fill();

        ctx.globalAlpha = p.alpha;
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rotation);
        ctx.scale(1, tilt);
        ctx.fillStyle = p.color;
        ctx.beginPath();
        ctx.moveTo(0, -p.size);
        ctx.quadraticCurveTo(p.size * 0.85, -p.size * 0.2, 0, p.size);
        ctx.quadraticCurveTo(-p.size * 0.85, -p.size * 0.2, 0, -p.size);
        ctx.fill();
        ctx.restore();
        continue;
      }

      if (p.kind === 'ash') {
        ctx.globalAlpha = p.alpha * 0.65;
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rotation);
        ctx.fillStyle = p.color;
        ctx.beginPath();
        ctx.ellipse(0, 0, p.size, p.size * 0.6, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
        continue;
      }

      // spark / flame / mote: motion trail + soft outer halo + bright core (60fps friendly)
      const dx = p.x - p.prevX;
      const dy = p.y - p.prevY;
      if (dx * dx + dy * dy > 4) {
        ctx.globalAlpha = p.alpha * 0.52;
        ctx.strokeStyle = p.color;
        ctx.lineWidth = Math.max(1, p.size * 0.85);
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(p.prevX - dx * 0.6, p.prevY - dy * 0.6);
        ctx.lineTo(p.x, p.y);
        ctx.stroke();
      }

      ctx.globalAlpha = p.alpha * 0.3;
      ctx.fillStyle = p.glowColor;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size * 1.85, 0, Math.PI * 2);
      ctx.fill();

      ctx.globalAlpha = p.alpha;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
      ctx.fill();

      ctx.globalAlpha = p.alpha * 0.85;
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size * 0.42, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
    }
  }

  private renderFloatingTexts(ctx: CanvasRenderingContext2D): void {
    for (const t of this.texts) {
      const progress = 1 - t.life / t.maxLife;
      const alpha = progress < 0.72 ? 1 : Math.max(0, (1 - progress) / 0.28);

      // Bouncy pop-in curve: 0.58 -> 1.32 overshoot -> 1.0 settle
      let pop = 1;
      if (progress < 0.08) {
        pop = 0.58 + (progress / 0.08) * 0.74;
      } else if (progress < 0.2) {
        pop = 1.32 - ((progress - 0.08) / 0.12) * 0.32;
      }

      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';
      const fontSize =
        t.kind === 'crit' ? 20 : t.kind === 'advantage' ? 16 : t.kind === 'dot' ? 14 : 14;
      ctx.font = `700 ${Math.round(fontSize * t.scale * pop)}px "Noto Serif SC", "Songti SC", serif`;
      ctx.textAlign = 'center';

      let fill = '#f6eedc';
      let glowColor = 'rgba(0, 0, 0, 0)';
      let glowBlur = 0;

      if (t.kind === 'crit') {
        fill = '#ffd45e';
        glowColor = '#e64234';
        glowBlur = 11;
      } else if (t.kind === 'advantage') {
        fill = '#ff8466';
        glowColor = '#c94038';
        glowBlur = 7;
      } else if (t.kind === 'heal') {
        fill = '#6ce3c4';
        glowColor = '#2eb895';
        glowBlur = 8;
      } else if (t.kind === 'shield') {
        fill = '#8cd3ff';
        glowColor = '#3fa9f5';
        glowBlur = 8;
      } else if (t.kind === 'dot') {
        fill = t.text.includes('灼烧') ? '#ff9457' : '#d28eff';
        glowColor = t.text.includes('灼烧') ? '#c94038' : '#8533d6';
        glowBlur = 8;
      } else if (t.kind === 'status') {
        fill = '#deb0ff';
        glowColor = '#7d38c9';
        glowBlur = 6;
      }

      // Subtle dark drop shadow + crisp ink outline for high readability
      ctx.strokeStyle = 'rgba(8, 5, 4, 0.78)';
      ctx.lineWidth = t.kind === 'crit' ? 5.6 : 4.4;
      ctx.strokeText(t.text, t.x, t.y + 1.5);

      ctx.strokeStyle = '#120c09';
      ctx.lineWidth = t.kind === 'crit' ? 3.8 : 3;
      ctx.strokeText(t.text, t.x, t.y);

      ctx.shadowColor = glowColor;
      ctx.shadowBlur = glowBlur;
      ctx.fillStyle = fill;
      ctx.fillText(t.text, t.x, t.y);
      ctx.restore();
    }
  }

  private renderBannerPortrait(
    ctx: CanvasRenderingContext2D,
    cx: number,
    cy: number,
    size: number,
    img: HTMLImageElement | null,
    motif: BeastMotif,
    palette: { primary: string; secondary: string; glow: string; dark: string },
  ): void {
    const half = size * 0.5;
    ctx.save();
    ctx.translate(cx, cy);

    // Slanted ink-scroll diamond/medallion frame
    ctx.beginPath();
    ctx.moveTo(-half + 8, -half);
    ctx.lineTo(half, -half);
    ctx.lineTo(half - 8, half);
    ctx.lineTo(-half, half);
    ctx.closePath();

    ctx.save();
    ctx.clip();
    const bgGrad = ctx.createRadialGradient(0, 0, 4, 0, 0, half * 1.15);
    bgGrad.addColorStop(0, palette.primary);
    bgGrad.addColorStop(0.65, palette.dark);
    bgGrad.addColorStop(1, '#0c0806');
    ctx.fillStyle = bgGrad;
    ctx.fillRect(-half, -half, size, size);

    if (isImageReady(img)) {
      const aspect = img.naturalWidth / img.naturalHeight;
      let drawW = size;
      let drawH = size;
      if (aspect > 1) {
        drawW = size * aspect;
      } else {
        drawH = size / aspect;
      }
      ctx.drawImage(img, -drawW * 0.5, -drawH * 0.5, drawW, drawH);
    } else {
      drawMotifSilhouette(
        ctx,
        motif,
        half * 0.85,
        'rgba(14, 10, 8, 0.82)',
        palette.secondary,
      );
    }
    ctx.restore();

    ctx.strokeStyle = '#ffe5a3';
    ctx.lineWidth = 1.8;
    ctx.stroke();
    ctx.restore();
  }

  private renderUltBanner(ctx: CanvasRenderingContext2D, width: number, height: number): void {
    const b = this.ultBanner;
    if (!b) return;

    const ratio = 1 - b.life / b.maxLife;
    const slideIn = Math.min(1, ratio / 0.14);
    const easeIn = 1 - Math.pow(1 - slideIn, 3);
    const fadeOut = ratio > 0.78 ? Math.max(0, (1 - ratio) / 0.22) : 1;
    const palette = STYLE_COLORS[b.style];
    const isCombo = b.isCombo;

    ctx.save();

    // 1. Full-screen elemental instant flash at start of ultimate
    if (ratio < 0.18) {
      const flashAlpha =
        ratio < 0.04 ? (ratio / 0.04) * 0.42 : Math.max(0, (1 - (ratio - 0.04) / 0.14) * 0.42);
      const flashGrad = ctx.createRadialGradient(
        width * 0.5,
        height * 0.42,
        16,
        width * 0.5,
        height * 0.42,
        Math.max(width, height) * 0.75,
      );
      flashGrad.addColorStop(0, palette.secondary);
      flashGrad.addColorStop(0.5, palette.primary);
      flashGrad.addColorStop(1, 'rgba(0, 0, 0, 0)');
      ctx.globalAlpha = flashAlpha;
      ctx.fillStyle = flashGrad;
      ctx.fillRect(0, 0, width, height);
    }

    ctx.globalAlpha = fadeOut;
    const barY = isCombo ? height * 0.15 : height * 0.19;
    const barH = isCombo ? 88 : 70;
    const offsetX = (1 - easeIn) * -width * 0.55;

    // 2. Dramatic ink-wash screen veil
    ctx.fillStyle = isCombo ? 'rgba(12, 8, 4, 0.48)' : 'rgba(8, 6, 5, 0.34)';
    ctx.fillRect(0, 0, width, height);

    // 3. Diagonal speed lines behind cut-in banner
    ctx.save();
    ctx.translate(width * 0.5, barY + barH * 0.5);
    ctx.rotate(-0.08);
    ctx.translate(-width * 0.5, -(barY + barH * 0.5));
    for (const ln of b.speedLines) {
      const xStart = ((ln.offsetFrac + ratio * ln.speed) % 1.4 - 0.2) * width;
      const yPos = barY - 24 + ln.yFrac * (barH + 48);
      ctx.globalAlpha = fadeOut * ln.alpha;
      ctx.strokeStyle = ln.thickness > 1.8 ? '#ffe8aa' : palette.secondary;
      ctx.lineWidth = ln.thickness;
      ctx.beginPath();
      ctx.moveTo(xStart, yPos);
      ctx.lineTo(xStart + ln.lenFrac * width, yPos);
      ctx.stroke();
    }
    ctx.restore();
    ctx.globalAlpha = fadeOut;

    if (isCombo) {
      // Golden seal ring behind dual-beast calligraphy cut-in
      ctx.save();
      ctx.translate(width * 0.5, barY + barH * 0.5);
      ctx.rotate(ratio * 1.4);
      ctx.strokeStyle = 'rgba(255, 224, 140, 0.42)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(0, 0, 74, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    // 4. Ink-wash cloud scroll backdrop strip
    const grad = ctx.createLinearGradient(0, barY, width, barY + barH);
    grad.addColorStop(0, 'rgba(14, 10, 8, 0.96)');
    grad.addColorStop(0.24, isCombo ? '#8f5f18' : palette.dark);
    grad.addColorStop(0.5, isCombo ? '#d99826' : palette.glow);
    grad.addColorStop(0.76, isCombo ? '#8f5f18' : b.visual.primaryColor);
    grad.addColorStop(1, 'rgba(14, 10, 8, 0.96)');
    ctx.fillStyle = grad;
    ctx.fillRect(offsetX, barY, width, barH);

    // Subtle ink-cloud scroll lobes along the banner interior
    ctx.save();
    ctx.beginPath();
    ctx.rect(offsetX, barY, width, barH);
    ctx.clip();
    ctx.fillStyle = 'rgba(10, 7, 5, 0.26)';
    for (let i = 0; i < 6; i++) {
      const cxCloud = offsetX + (width * (i + 0.5)) / 6;
      const cyCloud = i % 2 === 0 ? barY + 8 : barY + barH - 8;
      ctx.beginPath();
      ctx.arc(cxCloud, cyCloud, 34, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();

    // Double gilded borders
    ctx.strokeStyle = '#ffe5a3';
    ctx.lineWidth = isCombo ? 2.6 : 2;
    ctx.beginPath();
    ctx.moveTo(offsetX, barY);
    ctx.lineTo(offsetX + width, barY);
    ctx.moveTo(offsetX, barY + barH);
    ctx.lineTo(offsetX + width, barY + barH);
    ctx.stroke();

    ctx.strokeStyle = 'rgba(255, 229, 163, 0.45)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(offsetX, barY + 5);
    ctx.lineTo(offsetX + width, barY + 5);
    ctx.moveTo(offsetX, barY + barH - 5);
    ctx.lineTo(offsetX + width, barY + barH - 5);
    ctx.stroke();

    // 5. High-res portrait / mythic silhouette medallion(s)
    const portraitSize = isCombo ? 64 : 54;
    const leftPortraitX = offsetX + 44;
    const portraitY = barY + barH * 0.5;
    this.renderBannerPortrait(
      ctx,
      leftPortraitX,
      portraitY,
      portraitSize,
      b.portraitImg,
      b.visual.motif,
      palette,
    );

    if (isCombo && (b.partnerImg || b.partnerName)) {
      this.renderBannerPortrait(
        ctx,
        offsetX + width - 44,
        portraitY,
        portraitSize,
        b.partnerImg,
        b.visual.motif,
        palette,
      );
    }

    // 6. Cinnabar seal stamp (朱砂「奥义/合击」方印)
    const stampPop = ratio < 0.14 ? 1.35 - (ratio / 0.14) * 0.35 : 1;
    const stampX = offsetX + width - (isCombo && (b.partnerImg || b.partnerName) ? 104 : 38);
    const stampY = barY + barH * 0.5;
    ctx.save();
    ctx.translate(stampX, stampY);
    ctx.scale(stampPop, stampPop);
    ctx.rotate(-0.08);
    const sealSize = 30;
    ctx.fillStyle = '#c42e23';
    ctx.fillRect(-sealSize * 0.5, -sealSize * 0.5, sealSize, sealSize);
    ctx.strokeStyle = '#ffdfba';
    ctx.lineWidth = 1.2;
    ctx.strokeRect(-sealSize * 0.5 + 2.5, -sealSize * 0.5 + 2.5, sealSize - 5, sealSize - 5);
    ctx.fillStyle = '#fff5e4';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = '700 11px "Noto Serif SC", "Songti SC", serif';
    const sealText = isCombo ? '合击' : '奥义';
    ctx.fillText(sealText[0], 0, -6);
    ctx.fillText(sealText[1], 0, 6);
    ctx.restore();

    // 7. Gilded calligraphy skill name + subtitle
    const hasRightPortrait = isCombo && Boolean(b.partnerImg || b.partnerName);
    const leftEdge = offsetX + 82;
    const rightEdge = offsetX + width - (hasRightPortrait ? 126 : 60);
    const maxTextWidth = Math.max(120, rightEdge - leftEdge);
    const textCenterX = (leftEdge + rightEdge) * 0.5;
    const titleText = isCombo ? `「上古合击 · ${b.skillName}」` : `「必杀 · ${b.skillName}」`;
    const titleY = barY + (isCombo ? 38 : 31);

    ctx.textAlign = 'center';
    ctx.font = isCombo
      ? '700 21px "Noto Serif SC", "Songti SC", serif'
      : '700 19px "Noto Serif SC", "Songti SC", serif';
    ctx.lineWidth = 4;
    ctx.lineJoin = 'round';
    ctx.strokeStyle = '#140b06';
    ctx.strokeText(titleText, textCenterX, titleY, maxTextWidth);

    const textGrad = ctx.createLinearGradient(0, titleY - 18, 0, titleY + 4);
    textGrad.addColorStop(0, '#fffdf0');
    textGrad.addColorStop(0.55, '#ffe082');
    textGrad.addColorStop(1, '#e69f28');
    ctx.shadowColor = 'rgba(255, 200, 90, 0.55)';
    ctx.shadowBlur = 10;
    ctx.fillStyle = textGrad;
    ctx.fillText(titleText, textCenterX, titleY, maxTextWidth);

    ctx.shadowBlur = 0;
    const displayNames = b.partnerName ? `${b.beastName} × ${b.partnerName}` : b.beastName;
    ctx.fillStyle = '#ffe8b0';
    ctx.font = '600 12px "PingFang SC", "Microsoft YaHei", sans-serif';
    ctx.fillText(
      isCombo
        ? `— ${displayNames} · 双兽共鸣破苍穹 —`
        : `— ${displayNames} · 洪荒奥义降临 —`,
      textCenterX,
      barY + (isCombo ? 64 : 52),
      maxTextWidth,
    );
    ctx.restore();
  }

  private renderRoundBanner(ctx: CanvasRenderingContext2D, width: number, height: number): void {
    const rb = this.roundBanner;
    if (!rb || this.ultBanner) return;

    const ratio = 1 - rb.life / rb.maxLife;
    const alpha = ratio < 0.2 ? ratio / 0.2 : ratio > 0.72 ? Math.max(0, (1 - ratio) / 0.28) : 1;
    const slideX = ratio < 0.2 ? (1 - ratio / 0.2) * -36 : 0;

    ctx.save();
    ctx.globalAlpha = alpha;
    const scrollW = 166;
    const scrollH = 30;
    const sx = (width - scrollW) * 0.5 + slideX;
    const sy = height * 0.11;

    const sGrad = ctx.createLinearGradient(sx, sy, sx + scrollW, sy);
    sGrad.addColorStop(0, 'rgba(18, 14, 11, 0.15)');
    sGrad.addColorStop(0.2, 'rgba(22, 16, 12, 0.92)');
    sGrad.addColorStop(0.8, 'rgba(22, 16, 12, 0.92)');
    sGrad.addColorStop(1, 'rgba(18, 14, 11, 0.15)');
    ctx.fillStyle = sGrad;
    ctx.fillRect(sx, sy, scrollW, scrollH);

    ctx.strokeStyle = 'rgba(230, 194, 120, 0.65)';
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(sx + 12, sy);
    ctx.lineTo(sx + scrollW - 12, sy);
    ctx.moveTo(sx + 12, sy + scrollH);
    ctx.lineTo(sx + scrollW - 12, sy + scrollH);
    ctx.stroke();

    ctx.textAlign = 'center';
    ctx.fillStyle = '#ffe5a3';
    ctx.font = '700 14px "Noto Serif SC", "Songti SC", serif';
    ctx.fillText(`「第 ${rb.round} 回合」`, width * 0.5 + slideX, sy + 20);
    ctx.restore();
  }

  render(ctx: CanvasRenderingContext2D, width: number, height: number): void {
    this.renderRunes(ctx);
    this.renderFlamePillars(ctx);
    this.renderTidalWaves(ctx);
    this.renderBolts(ctx);
    this.renderProjectiles(ctx);
    this.renderSlashes(ctx);
    this.renderShields(ctx);
    this.renderParticles(ctx);
    this.renderHitFlashes(ctx);
    this.renderFloatingTexts(ctx);
    this.renderUltBanner(ctx, width, height);
    this.renderRoundBanner(ctx, width, height);
  }
}
