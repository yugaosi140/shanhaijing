import type { BeastVisualConfig, VfxStyle } from '../types/game';

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  alpha: number;
  life: number;
  maxLife: number;
  color: string;
  kind: 'spark' | 'ink' | 'flame' | 'mote' | 'petal' | 'ring';
  gravity: number;
  rotation: number;
  vRot: number;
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

interface LightningBolt {
  points: { x: number; y: number }[];
  color: string;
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
  life: number;
  maxLife: number;
}

interface TidalWave {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  color: string;
  life: number;
  maxLife: number;
}

interface RuneCircle {
  x: number;
  y: number;
  radius: number;
  color: string;
  life: number;
  maxLife: number;
  rotation: number;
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

interface UltBanner {
  beastName: string;
  skillName: string;
  style: VfxStyle;
  visual: BeastVisualConfig;
  life: number;
  maxLife: number;
  isCombo?: boolean;
}

const STYLE_COLORS: Record<VfxStyle, { primary: string; secondary: string; glow: string }> = {
  fire: { primary: '#ff7038', secondary: '#ffd166', glow: '#ff4d2e' },
  water: { primary: '#3fa9f5', secondary: '#a5f3fc', glow: '#1d6fd8' },
  thunder: { primary: '#a87dff', secondary: '#fff3a1', glow: '#7b4dff' },
  wind: { primary: '#6ce3c4', secondary: '#e4fff7', glow: '#2eb895' },
  ink: { primary: '#2b2420', secondary: '#e6c278', glow: '#0f0c0a' },
  gold: { primary: '#f2b84b', secondary: '#fff3c4', glow: '#d98a1c' },
  void: { primary: '#b366ff', secondary: '#f5b8ff', glow: '#6c24c9' },
  jade: { primary: '#44d19f', secondary: '#d8fff0', glow: '#1d966d' },
};

export class VfxSystem {
  private particles: Particle[] = [];
  private slashes: SlashEffect[] = [];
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

  clear(): void {
    this.particles = [];
    this.slashes = [];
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
      life: 0.34,
      maxLife: 0.34,
      rotation: Math.random() * Math.PI,
    });
    for (let i = 0; i < count; i++) {
      const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.45;
      const speed = 65 + Math.random() * 175;
      this.particles.push({
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        size: 2.8 + Math.random() * 4.5,
        alpha: 1,
        life: 0.42 + Math.random() * 0.34,
        maxLife: 0.76,
        color:
          i % 3 === 0 ? palette.primary : i % 3 === 1 ? palette.secondary : '#fff5d4',
        kind: style === 'ink' ? 'ink' : 'spark',
        gravity: 85,
        rotation: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 9,
      });
    }
  }

  spawnInkSplash(x: number, y: number, color = '#1e1916', count = 16): void {
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 40 + Math.random() * 140;
      this.particles.push({
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 20,
        size: 4 + Math.random() * 7,
        alpha: 0.92,
        life: 0.45 + Math.random() * 0.35,
        maxLife: 0.8,
        color: i % 4 === 0 ? '#e6c278' : color,
        kind: 'ink',
        gravity: 160,
        rotation: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 5,
      });
    }
  }

  spawnFlamePillar(x: number, y: number, height = 110, style: VfxStyle = 'fire'): void {
    const palette = STYLE_COLORS[style];
    this.pillars.push({
      x,
      y,
      height,
      width: 34,
      color: palette.primary,
      accent: palette.secondary,
      life: 0.52,
      maxLife: 0.52,
    });
    for (let i = 0; i < 14; i++) {
      this.particles.push({
        x: x + (Math.random() - 0.5) * 28,
        y: y + 10,
        vx: (Math.random() - 0.5) * 45,
        vy: -(85 + Math.random() * 130),
        size: 3 + Math.random() * 5,
        alpha: 1,
        life: 0.45 + Math.random() * 0.25,
        maxLife: 0.7,
        color: i % 2 === 0 ? palette.primary : palette.secondary,
        kind: 'flame',
        gravity: -40,
        rotation: 0,
        vRot: 0,
      });
    }
  }

  spawnThunderArc(x1: number, y1: number, x2: number, y2: number, color = '#cbb2ff'): void {
    const segments = 7;
    const points: { x: number; y: number }[] = [{ x: x1, y: y1 }];
    for (let i = 1; i < segments; i++) {
      const t = i / segments;
      const jx = (Math.random() - 0.5) * 34;
      const jy = (Math.random() - 0.5) * 26;
      points.push({
        x: x1 + (x2 - x1) * t + jx,
        y: y1 + (y2 - y1) * t + jy,
      });
    }
    points.push({ x: x2, y: y2 });
    this.bolts.push({
      points,
      color,
      life: 0.32,
      maxLife: 0.32,
      width: 3.2,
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
    const speed = 380;
    this.waves.push({
      x: fromX,
      y: fromY,
      vx: (dx / dist) * speed,
      vy: (dy / dist) * speed,
      radius: 26,
      color,
      life: Math.min(0.55, dist / speed + 0.12),
      maxLife: Math.min(0.55, dist / speed + 0.12),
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
      life: 0.28,
      maxLife: 0.28,
      width: isCrit ? 6 : 3.8,
    });
  }

  spawnGoldenRunes(x: number, y: number, radius = 36, style: VfxStyle = 'gold'): void {
    const palette = STYLE_COLORS[style];
    this.runes.push({
      x,
      y,
      radius,
      color: palette.secondary,
      life: 0.72,
      maxLife: 0.72,
      rotation: Math.random() * Math.PI,
    });
  }

  spawnHealMotes(x: number, y: number, count = 14): void {
    for (let i = 0; i < count; i++) {
      this.particles.push({
        x: x + (Math.random() - 0.5) * 44,
        y: y + 18 + Math.random() * 14,
        vx: (Math.random() - 0.5) * 24,
        vy: -(48 + Math.random() * 68),
        size: 3 + Math.random() * 3.5,
        alpha: 0.95,
        life: 0.65 + Math.random() * 0.3,
        maxLife: 0.95,
        color: i % 2 === 0 ? '#6ce3c4' : '#d8fff0',
        kind: 'mote',
        gravity: -15,
        rotation: 0,
        vRot: 0,
      });
    }
  }

  spawnShieldBarrier(x: number, y: number, radius = 34, color = '#e6c278'): void {
    this.shields.push({
      x,
      y,
      radius,
      color,
      life: 0.65,
      maxLife: 0.65,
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
    const burstCount = isUltimate ? 24 : 14;
    switch (style) {
      case 'fire':
        this.spawnFlamePillar(targetX, targetY, isUltimate ? 135 : 95, 'fire');
        this.spawnBurst(targetX, targetY, 'fire', burstCount);
        break;
      case 'water':
        this.spawnTidalWave(sourceX, sourceY, targetX, targetY, '#4cb8ff');
        break;
      case 'thunder':
        this.spawnThunderArc(targetX, targetY - 140, targetX, targetY, '#e9d8ff');
        if (isUltimate) {
          this.spawnThunderArc(sourceX, sourceY, targetX, targetY, '#fff3a1');
        }
        break;
      case 'wind':
        this.spawnSlashTrail(targetX - 36, targetY - 28, targetX + 36, targetY + 28, 'wind', isUltimate);
        this.spawnSlashTrail(targetX + 32, targetY - 24, targetX - 32, targetY + 24, 'wind', isUltimate);
        this.spawnBurst(targetX, targetY, 'wind', burstCount);
        break;
      case 'ink':
        this.spawnInkSplash(targetX, targetY, '#1c1613', burstCount);
        this.spawnSlashTrail(targetX - 38, targetY + 22, targetX + 38, targetY - 22, 'ink', isUltimate);
        break;
      case 'gold':
        this.spawnGoldenRunes(targetX, targetY, isUltimate ? 48 : 34, 'gold');
        this.spawnBurst(targetX, targetY, 'gold', burstCount);
        break;
      case 'void':
        this.spawnGoldenRunes(targetX, targetY, isUltimate ? 46 : 32, 'void');
        this.spawnInkSplash(targetX, targetY, '#3a1a5e', burstCount);
        break;
      case 'jade':
        this.spawnHealMotes(targetX, targetY, burstCount);
        this.spawnGoldenRunes(targetX, targetY, 32, 'jade');
        break;
    }
    if (isUltimate) {
      this.triggerShake(7, 260);
    }
  }

  spawnFloatingText(x: number, y: number, text: string, kind: FloatingTextKind): void {
    const nearbyCount = this.texts.filter(
      (t) => Math.abs(t.x - x) < 48 && Math.abs(t.y - y) < 36,
    ).length;
    const adjustedY = y - Math.min(4, nearbyCount) * 20;
    this.texts.push({
      x: x + (Math.random() - 0.5) * 18,
      y: adjustedY,
      vy: kind === 'crit' ? -52 : -38,
      text,
      kind,
      life: kind === 'crit' ? 1.05 : 0.85,
      maxLife: kind === 'crit' ? 1.05 : 0.85,
      scale: kind === 'crit' ? 1.25 : 1,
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
    for (let i = 0; i < 16; i++) {
      const angle = (Math.PI * 2 * i) / 16 + (Math.random() - 0.5) * 0.35;
      const speed = 70 + Math.random() * 140;
      this.particles.push({
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 25,
        size: 2.5 + Math.random() * 4.2,
        alpha: 0.95,
        life: 0.52 + Math.random() * 0.3,
        maxLife: 0.82,
        color: i % 3 === 0 ? '#e6c278' : '#1b1512',
        kind: i % 3 === 0 ? 'spark' : 'ink',
        gravity: 110,
        rotation: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 8,
      });
    }
    this.triggerShake(5.5, 200);
  }

  triggerUltBanner(
    beastName: string,
    skillName: string,
    style: VfxStyle,
    visual: BeastVisualConfig,
  ): void {
    this.ultBanner = {
      beastName,
      skillName,
      style,
      visual,
      life: 1.05,
      maxLife: 1.05,
      isCombo: false,
    };
  }

  triggerComboBanner(comboName: string, casterNames: string[], style: VfxStyle): void {
    const palette = STYLE_COLORS[style];
    this.ultBanner = {
      beastName: casterNames.join(' × '),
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
    };
  }

  spawnComboShockwave(cx: number, cy: number, style: VfxStyle): void {
    this.runes.push({
      x: cx,
      y: cy,
      radius: 54,
      color: '#ffe49c',
      life: 0.72,
      maxLife: 0.72,
      rotation: 0,
    });
    this.runes.push({
      x: cx,
      y: cy,
      radius: 92,
      color: STYLE_COLORS[style].secondary,
      life: 0.85,
      maxLife: 0.85,
      rotation: Math.PI / 6,
    });
    this.spawnInkSplash(cx, cy, '#16110e', 24);
    this.spawnBurst(cx, cy, 'gold', 28);
    this.spawnBurst(cx, cy, style, 24);
    this.triggerShake(11, 360);
  }

  update(dt: number): void {
    if (this.shakeTime > 0) {
      this.shakeTime = Math.max(0, this.shakeTime - dt);
    }

    for (const p of this.particles) {
      p.life -= dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.vy += p.gravity * dt;
      p.rotation += p.vRot * dt;
      p.alpha = Math.max(0, p.life / p.maxLife);
    }
    this.particles = this.particles.filter((p) => p.life > 0);

    for (const s of this.slashes) s.life -= dt;
    this.slashes = this.slashes.filter((s) => s.life > 0);

    for (const b of this.bolts) b.life -= dt;
    this.bolts = this.bolts.filter((b) => b.life > 0);

    for (const f of this.pillars) f.life -= dt;
    this.pillars = this.pillars.filter((f) => f.life > 0);

    for (const w of this.waves) {
      w.life -= dt;
      w.x += w.vx * dt;
      w.y += w.vy * dt;
      w.radius += 28 * dt;
    }
    this.waves = this.waves.filter((w) => w.life > 0);

    for (const r of this.runes) {
      r.life -= dt;
      r.rotation += dt * 2.2;
    }
    this.runes = this.runes.filter((r) => r.life > 0);

    for (const s of this.shields) s.life -= dt;
    this.shields = this.shields.filter((s) => s.life > 0);

    for (const t of this.texts) {
      t.life -= dt;
      t.y += t.vy * dt;
      t.vy *= 0.95;
    }
    this.texts = this.texts.filter((t) => t.life > 0);

    if (this.ultBanner) {
      this.ultBanner.life -= dt;
      if (this.ultBanner.life <= 0) {
        this.ultBanner = null;
      }
    }

    if (this.roundBanner) {
      this.roundBanner.life -= dt;
      if (this.roundBanner.life <= 0) {
        this.roundBanner = null;
      }
    }
  }

  render(ctx: CanvasRenderingContext2D, width: number, height: number): void {
    // 1. Rune circles
    for (const r of this.runes) {
      const alpha = Math.max(0, r.life / r.maxLife);
      ctx.save();
      ctx.translate(r.x, r.y);
      ctx.rotate(r.rotation);
      ctx.globalAlpha = alpha * 0.85;
      ctx.strokeStyle = r.color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(0, 0, r.radius, 0, Math.PI * 2);
      ctx.stroke();

      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI) / 3;
        const px = Math.cos(a) * r.radius * 0.82;
        const py = Math.sin(a) * r.radius * 0.82;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.stroke();
      ctx.restore();
    }

    // 2. Flame pillars
    for (const f of this.pillars) {
      const alpha = Math.max(0, f.life / f.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha * 0.88;
      const grad = ctx.createLinearGradient(f.x, f.y + 12, f.x, f.y - f.height);
      grad.addColorStop(0, f.accent);
      grad.addColorStop(0.55, f.color);
      grad.addColorStop(1, 'rgba(255, 80, 30, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.moveTo(f.x - f.width * 0.6, f.y + 12);
      ctx.quadraticCurveTo(f.x - f.width * 0.25, f.y - f.height * 0.6, f.x, f.y - f.height);
      ctx.quadraticCurveTo(f.x + f.width * 0.25, f.y - f.height * 0.6, f.x + f.width * 0.6, f.y + 12);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }

    // 3. Tidal waves
    for (const w of this.waves) {
      const alpha = Math.max(0, w.life / w.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha * 0.85;
      ctx.strokeStyle = w.color;
      ctx.lineWidth = 5;
      ctx.beginPath();
      ctx.arc(w.x, w.y, w.radius, -Math.PI * 0.45, Math.PI * 0.45);
      ctx.stroke();
      ctx.strokeStyle = '#d8f6ff';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(w.x, w.y, w.radius * 0.78, -Math.PI * 0.38, Math.PI * 0.38);
      ctx.stroke();
      ctx.restore();
    }

    // 4. Lightning bolts
    for (const b of this.bolts) {
      const alpha = Math.max(0, b.life / b.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.shadowColor = b.color;
      ctx.shadowBlur = 14;
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = b.width;
      ctx.lineJoin = 'round';
      ctx.beginPath();
      b.points.forEach((pt, idx) => {
        if (idx === 0) ctx.moveTo(pt.x, pt.y);
        else ctx.lineTo(pt.x, pt.y);
      });
      ctx.stroke();
      ctx.restore();
    }

    // 5. Slash trails
    for (const s of this.slashes) {
      const alpha = Math.max(0, s.life / s.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.shadowColor = s.glow;
      ctx.shadowBlur = 12;
      ctx.strokeStyle = s.color;
      ctx.lineWidth = s.width * alpha + 1;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(s.x1, s.y1);
      ctx.quadraticCurveTo(
        (s.x1 + s.x2) * 0.5 + 10,
        (s.y1 + s.y2) * 0.5 - 12,
        s.x2,
        s.y2,
      );
      ctx.stroke();
      ctx.restore();
    }

    // 6. Shield barriers
    for (const sh of this.shields) {
      const alpha = Math.max(0, sh.life / sh.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha * 0.72;
      ctx.strokeStyle = sh.color;
      ctx.lineWidth = 2.4;
      ctx.fillStyle = 'rgba(230, 194, 120, 0.14)';
      ctx.beginPath();
      ctx.arc(sh.x, sh.y, sh.radius, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }

    // 7. Particles
    for (const p of this.particles) {
      ctx.save();
      ctx.globalAlpha = p.alpha;
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rotation);
      ctx.fillStyle = p.color;
      if (p.kind === 'ink') {
        ctx.beginPath();
        ctx.ellipse(0, 0, p.size, p.size * 0.72, 0, 0, Math.PI * 2);
        ctx.fill();
      } else {
        ctx.shadowColor = p.color;
        ctx.shadowBlur = 8;
        ctx.beginPath();
        ctx.arc(0, 0, p.size, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    // 8. Floating combat texts (crisp ink outline, crit pop & elemental glows)
    for (const t of this.texts) {
      const progress = 1 - t.life / t.maxLife;
      const alpha = progress < 0.72 ? 1 : Math.max(0, (1 - progress) / 0.28);
      const pop = progress < 0.14 ? 1 + (0.14 - progress) * 1.4 : 1;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.lineJoin = 'round';
      const fontSize =
        t.kind === 'crit' ? 19 : t.kind === 'advantage' ? 16 : t.kind === 'dot' ? 14 : 14;
      ctx.font = `700 ${Math.round(fontSize * t.scale * pop)}px "Noto Serif SC", "Songti SC", serif`;
      ctx.textAlign = 'center';
      ctx.lineWidth = t.kind === 'crit' ? 4 : 3.2;
      ctx.strokeStyle = '#0d0907';

      let fill = '#f6eedc';
      let glowColor = 'rgba(0, 0, 0, 0)';
      let glowBlur = 0;

      if (t.kind === 'crit') {
        fill = '#ffcf56';
        glowColor = '#e64234';
        glowBlur = 10;
      } else if (t.kind === 'advantage') {
        fill = '#ff7d61';
        glowColor = '#c94038';
        glowBlur = 6;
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
        fill = '#d9a8ff';
        glowColor = '#7d38c9';
        glowBlur = 6;
      }

      ctx.strokeText(t.text, t.x, t.y);
      ctx.shadowColor = glowColor;
      ctx.shadowBlur = glowBlur;
      ctx.fillStyle = fill;
      ctx.fillText(t.text, t.x, t.y);
      ctx.restore();
    }

    // 9. Full-width ultimate / combo skill cut-in banner
    if (this.ultBanner) {
      const b = this.ultBanner;
      const ratio = 1 - b.life / b.maxLife;
      const slideIn = Math.min(1, ratio / 0.15);
      const fadeOut = ratio > 0.78 ? Math.max(0, (1 - ratio) / 0.22) : 1;
      const palette = STYLE_COLORS[b.style];
      const isCombo = Boolean(b.isCombo);

      ctx.save();
      ctx.globalAlpha = fadeOut;
      const barY = isCombo ? height * 0.16 : height * 0.2;
      const barH = isCombo ? 84 : 66;
      const offsetX = (1 - slideIn) * -width * 0.55;

      // Subtle screen-wide dramatic veil
      ctx.fillStyle = isCombo ? 'rgba(12, 8, 4, 0.42)' : 'rgba(8, 6, 5, 0.28)';
      ctx.fillRect(0, 0, width, height);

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

      // Ink-wash diagonal banner strip
      const grad = ctx.createLinearGradient(0, barY, width, barY + barH);
      grad.addColorStop(0, 'rgba(14, 10, 8, 0.96)');
      grad.addColorStop(0.25, isCombo ? '#b87f24' : b.visual.secondaryColor);
      grad.addColorStop(0.5, isCombo ? '#e6a832' : palette.glow);
      grad.addColorStop(0.75, isCombo ? '#b87f24' : b.visual.primaryColor);
      grad.addColorStop(1, 'rgba(14, 10, 8, 0.96)');
      ctx.fillStyle = grad;
      ctx.fillRect(offsetX, barY, width, barH);

      // Double golden border lines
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

      ctx.textAlign = 'center';
      ctx.fillStyle = '#fff9e6';
      ctx.font = isCombo
        ? '700 21px "Noto Serif SC", "Songti SC", serif'
        : '700 19px "Noto Serif SC", "Songti SC", serif';
      ctx.shadowColor = '#000000';
      ctx.shadowBlur = 12;
      ctx.fillText(
        isCombo ? `「上古合击 · ${b.skillName}」` : `「必杀 · ${b.skillName}」`,
        width * 0.5 + offsetX * 0.35,
        barY + (isCombo ? 36 : 30),
      );

      ctx.fillStyle = '#ffe4a0';
      ctx.font = '600 12px "PingFang SC", "Microsoft YaHei", sans-serif';
      ctx.fillText(
        isCombo
          ? `— ${b.beastName} · 双兽共鸣破苍穹 —`
          : `— ${b.beastName} · 洪荒奥义降临 —`,
        width * 0.5 + offsetX * 0.35,
        barY + (isCombo ? 62 : 50),
      );
      ctx.restore();
    }

    // 10. Crisp Round Ink Scroll Ribbon (回合水墨卷轴横幅)
    if (this.roundBanner && !this.ultBanner) {
      const rb = this.roundBanner;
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
  }
}
