import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getBeastArtUrl, getSceneArtUrl } from '../assets/artManifest';
import { guofengAudio, playAudioForBattleEvent } from '../audio';
import { BEAST_MAP } from '../data';
import { analyzeBattle, generateBattleHighlights } from '../engine';
import {
  ArenaIcon,
  BattlePauseIcon,
  BattlePlayIcon,
  BattleSkipIcon,
  BattleSpeedIcon,
  CrownSealIcon,
  ShieldAuraIcon,
  SparkSealIcon,
  TrophyCupIcon,
} from '../components/icons';
import type {
  BattleBuff,
  BattleEvent,
  BattleSnapshot,
  BattleUnitState,
  Rarity,
  SkillEffectType,
  StageBackdrop,
  VfxStyle,
} from '../types/game';
import { drawBeast, renderBeastPortraitDataUrl } from './beastRenderer';
import { VfxSystem } from './vfxSystem';

// Module-level async image preload cache (safe in Node / headless environments)
const IMAGE_CACHE = new Map<string, HTMLImageElement>();

function isImageReady(img: HTMLImageElement | null | undefined): img is HTMLImageElement {
  return Boolean(img && img.complete && img.naturalWidth > 0 && img.naturalHeight > 0);
}

function getCachedImage(url: string | null | undefined): HTMLImageElement | null {
  if (!url || typeof Image === 'undefined') {
    return null;
  }
  let img = IMAGE_CACHE.get(url);
  if (!img) {
    img = new Image();
    img.decoding = 'async';
    img.src = url;
    IMAGE_CACHE.set(url, img);
  }
  return isImageReady(img) ? img : null;
}

function preloadImage(url: string | null | undefined): void {
  void getCachedImage(url);
}

export interface BattleCanvasProps {
  snapshot: BattleSnapshot;
  title: string;
  onComplete: (snapshot: BattleSnapshot) => void;
  onClose: () => void;
  artifactName?: string | null;
  relicCount?: number;
  sectTechBonusCount?: number;
  modeLabel?: string;
}

interface RenderUnit extends BattleUnitState {
  baseX: number;
  baseY: number;
  offsetX: number;
  offsetY: number;
  targetOffsetX: number;
  targetOffsetY: number;
  animState: 'idle' | 'attack' | 'hit' | 'ult' | 'ko';
  animTimer: number;
  hitFlashTimer: number;
}

interface BackdropPalette {
  skyTop: string;
  skyMid: string;
  skyBottom: string;
  celestialColor: string;
  celestialGlow: string;
  mountainFar: string;
  mountainMid: string;
  mountainNear: string;
  mistColor: string;
  moteColor: string;
  floorTop: string;
  floorBottom: string;
  isEclipse?: boolean;
}

const BACKDROP_PALETTES: Record<StageBackdrop, BackdropPalette> = {
  nanshan: {
    skyTop: '#0c1c1a',
    skyMid: '#183630',
    skyBottom: '#213c32',
    celestialColor: '#ffe7a8',
    celestialGlow: 'rgba(255, 224, 145, 0.35)',
    mountainFar: '#142a26',
    mountainMid: '#10221e',
    mountainNear: '#0b1714',
    mistColor: 'rgba(176, 232, 212, 0.12)',
    moteColor: '#7ae8c8',
    floorTop: '#162822',
    floorBottom: '#0a120f',
  },
  xishan: {
    skyTop: '#1d0d0c',
    skyMid: '#471f18',
    skyBottom: '#6a2d1b',
    celestialColor: '#ff9c54',
    celestialGlow: 'rgba(255, 118, 61, 0.4)',
    mountainFar: '#3a1a15',
    mountainMid: '#28110e',
    mountainNear: '#190b09',
    mistColor: 'rgba(255, 166, 107, 0.12)',
    moteColor: '#ffae63',
    floorTop: '#26130f',
    floorBottom: '#110907',
  },
  kunlun: {
    skyTop: '#0b1426',
    skyMid: '#172b47',
    skyBottom: '#203b59',
    celestialColor: '#eef8ff',
    celestialGlow: 'rgba(182, 226, 255, 0.42)',
    mountainFar: '#1c324e',
    mountainMid: '#132338',
    mountainNear: '#0c1726',
    mistColor: 'rgba(216, 240, 255, 0.14)',
    moteColor: '#b5e2ff',
    floorTop: '#142436',
    floorBottom: '#0a101a',
  },
  guixu: {
    skyTop: '#06121a',
    skyMid: '#0d2633',
    skyBottom: '#123845',
    celestialColor: '#a8f4ff',
    celestialGlow: 'rgba(90, 214, 245, 0.36)',
    mountainFar: '#0c2733',
    mountainMid: '#081b24',
    mountainNear: '#051218',
    mistColor: 'rgba(104, 224, 245, 0.13)',
    moteColor: '#66e3ff',
    floorTop: '#0b222c',
    floorBottom: '#050d12',
  },
  dahuang: {
    skyTop: '#120a0b',
    skyMid: '#261414',
    skyBottom: '#331d14',
    celestialColor: '#f2b84b',
    celestialGlow: 'rgba(235, 92, 62, 0.42)',
    mountainFar: '#241412',
    mountainMid: '#190e0d',
    mountainNear: '#100908',
    mistColor: 'rgba(230, 174, 96, 0.12)',
    moteColor: '#ffcf70',
    floorTop: '#1d120e',
    floorBottom: '#0b0807',
    isEclipse: true,
  },
};

const BUFF_LABELS: Partial<Record<SkillEffectType, string>> = {
  buff_atk: '攻↑',
  buff_def: '防↑',
  debuff_def: '破甲',
  burn: '灼烧',
  poison: '中毒',
  stun: '眩晕',
  shield: '护盾',
};

const RARITY_AURA: Record<
  Rarity,
  { color: string; glow: string; rings: number; ticks: number }
> = {
  R: { color: '#8ab8a8', glow: 'rgba(138, 184, 168, 0.24)', rings: 1, ticks: 0 },
  SR: { color: '#64c2ff', glow: 'rgba(100, 194, 255, 0.34)', rings: 1, ticks: 4 },
  SSR: { color: '#f2b84b', glow: 'rgba(242, 184, 75, 0.42)', rings: 2, ticks: 6 },
  UR: { color: '#d08aff', glow: 'rgba(208, 138, 255, 0.5)', rings: 2, ticks: 8 },
  SP: { color: '#ff784f', glow: 'rgba(255, 198, 96, 0.62)', rings: 3, ticks: 8 },
};

function getSlotCoords(
  side: 'ally' | 'enemy',
  slotIndex: number,
  width: number,
  height: number,
): { x: number; y: number } {
  const isFront = slotIndex <= 1;
  const xNorm =
    side === 'ally' ? (isFront ? 0.34 : 0.145) : isFront ? 0.66 : 0.855;

  let yNorm = 0.54;
  if (isFront) {
    yNorm = slotIndex === 0 ? 0.43 : 0.66;
  } else {
    const backIdx = (slotIndex - 2) % 3;
    yNorm = backIdx === 0 ? 0.33 : backIdx === 1 ? 0.54 : 0.75;
  }

  return {
    x: width * xNorm,
    y: height * yNorm,
  };
}

function drawBackdrop(
  ctx: CanvasRenderingContext2D,
  backdrop: StageBackdrop,
  w: number,
  h: number,
  time: number,
): void {
  const p = BACKDROP_PALETTES[backdrop] ?? BACKDROP_PALETTES.nanshan;
  const horizonY = h * 0.44;
  const sceneImg = getCachedImage(getSceneArtUrl(backdrop));

  if (sceneImg) {
    // High-res AI Guofeng scene scroll with cover scaling + dark ink-wash vignette for readability
    const scale = Math.max(w / sceneImg.naturalWidth, h / sceneImg.naturalHeight);
    const drawW = sceneImg.naturalWidth * scale;
    const drawH = sceneImg.naturalHeight * scale;
    const dx = (w - drawW) * 0.5;
    const dy = (h - drawH) * 0.36;
    ctx.drawImage(sceneImg, dx, dy, drawW, drawH);

    const veilGrad = ctx.createLinearGradient(0, 0, 0, h);
    veilGrad.addColorStop(0, 'rgba(8, 6, 5, 0.38)');
    veilGrad.addColorStop(0.42, 'rgba(10, 8, 6, 0.24)');
    veilGrad.addColorStop(0.75, 'rgba(10, 8, 6, 0.52)');
    veilGrad.addColorStop(1, 'rgba(7, 5, 4, 0.78)');
    ctx.fillStyle = veilGrad;
    ctx.fillRect(0, 0, w, h);
  } else {
    // Procedural fallback sky & ink-wash mountains while artwork loads
    const skyGrad = ctx.createLinearGradient(0, 0, 0, horizonY + 40);
    skyGrad.addColorStop(0, p.skyTop);
    skyGrad.addColorStop(0.6, p.skyMid);
    skyGrad.addColorStop(1, p.skyBottom);
    ctx.fillStyle = skyGrad;
    ctx.fillRect(0, 0, w, horizonY + 40);

    // Celestial moon / sun / eclipse
    const cx = w * 0.52;
    const cy = h * 0.17;
    const cr = Math.min(w, h) * 0.085;
    const celGlow = ctx.createRadialGradient(cx, cy, cr * 0.2, cx, cy, cr * 2.8);
    celGlow.addColorStop(0, p.celestialGlow);
    celGlow.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = celGlow;
    ctx.beginPath();
    ctx.arc(cx, cy, cr * 2.8, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = p.celestialColor;
    ctx.beginPath();
    ctx.arc(cx, cy, cr, 0, Math.PI * 2);
    ctx.fill();

    if (p.isEclipse) {
      ctx.fillStyle = p.skyTop;
      ctx.beginPath();
      ctx.arc(cx + cr * 0.12, cy - cr * 0.06, cr * 0.84, 0, Math.PI * 2);
      ctx.fill();
    }

    // Three layered ink-wash mountain ranges
    const drawMountainLayer = (
      baseY: number,
      amp: number,
      freq: number,
      phase: number,
      color: string,
    ) => {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(0, horizonY + 40);
      for (let x = 0; x <= w; x += 12) {
        const n =
          Math.sin(x * freq + phase) * amp +
          Math.cos(x * freq * 2.1 - phase) * (amp * 0.42);
        ctx.lineTo(x, baseY - Math.abs(n));
      }
      ctx.lineTo(w, horizonY + 40);
      ctx.closePath();
      ctx.fill();
    };

    drawMountainLayer(horizonY * 0.96, 48, 0.012, 0.4, p.mountainFar);
    drawMountainLayer(horizonY * 1.0, 38, 0.017, 1.8, p.mountainMid);
    drawMountainLayer(horizonY * 1.04, 24, 0.023, 3.1, p.mountainNear);

    // Arena floor
    const floorGrad = ctx.createLinearGradient(0, horizonY, 0, h);
    floorGrad.addColorStop(0, p.floorTop);
    floorGrad.addColorStop(1, p.floorBottom);
    ctx.fillStyle = floorGrad;
    ctx.fillRect(0, horizonY, w, h - horizonY);
  }

  // Drifting semi-transparent ink-wash clouds & spirit mist
  for (let i = 0; i < 6; i++) {
    const cloudX = ((time * (9 + i * 3.5) + i * 115) % (w + 180)) - 90;
    const cloudY = h * (0.12 + (i % 4) * 0.085);
    ctx.fillStyle = p.mistColor;
    ctx.beginPath();
    ctx.ellipse(cloudX, cloudY, 68 + i * 9, 14, 0, 0, Math.PI * 2);
    ctx.ellipse(cloudX + 26, cloudY - 6, 42, 11, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // Perspective golden Bagua formation ring on battleground floor
  ctx.save();
  ctx.translate(w * 0.5, h * 0.61);
  ctx.scale(1, 0.42);
  ctx.rotate(time * 0.14);
  const ringOuter = w * 0.36;

  ctx.strokeStyle = 'rgba(230, 194, 120, 0.28)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI) / 4 + Math.PI / 8;
    const px = Math.cos(a) * ringOuter;
    const py = Math.sin(a) * ringOuter;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.stroke();

  ctx.strokeStyle = 'rgba(230, 194, 120, 0.22)';
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.arc(0, 0, w * 0.29, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(0, 0, w * 0.17, 0, Math.PI * 2);
  ctx.stroke();

  // 8 trigrams on the arena floor ring
  for (let i = 0; i < 8; i++) {
    ctx.save();
    ctx.rotate((i * Math.PI) / 4);
    ctx.strokeStyle = 'rgba(255, 225, 156, 0.28)';
    ctx.lineWidth = 2;
    for (let bar = 0; bar < 3; bar++) {
      const by = -ringOuter * 0.92 + bar * 7;
      ctx.beginPath();
      ctx.moveTo(-12, by);
      ctx.lineTo(12, by);
      ctx.stroke();
    }
    ctx.restore();
  }
  ctx.restore();

  // Subtle ally vs enemy perspective ground halos
  const drawSideGroundGlow = (cx: number, color: string) => {
    ctx.save();
    ctx.translate(cx, h * 0.61);
    ctx.scale(1, 0.44);
    const g = ctx.createRadialGradient(0, 0, 8, 0, 0, w * 0.24);
    g.addColorStop(0, color);
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(0, 0, w * 0.24, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  };
  drawSideGroundGlow(w * 0.23, 'rgba(63, 184, 154, 0.12)');
  drawSideGroundGlow(w * 0.77, 'rgba(214, 69, 61, 0.12)');

  // Low horizon drifting spirit mist
  for (let m = 0; m < 3; m++) {
    const mx = ((time * (14 + m * 5) + m * 160) % (w + 220)) - 110;
    const my = horizonY + 14 + m * 22;
    ctx.fillStyle = p.mistColor;
    ctx.beginPath();
    ctx.ellipse(mx, my, 95, 14, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // Atmospheric ambient particles tailored to each StageBackdrop
  for (let i = 0; i < 20; i++) {
    const alpha = 0.24 + Math.sin(time * 2.5 + i * 1.1) * 0.16;
    ctx.globalAlpha = Math.max(0.06, alpha);

    if (backdrop === 'dahuang') {
      // Dahuang rising golden-crimson embers (大荒火星)
      const mx = ((i * 67 + Math.sin(time * 1.8 + i) * 18 + time * 8) % (w + 20)) - 10;
      const my = h * 0.92 - ((i * 53 + time * (26 + (i % 4) * 7)) % (h * 0.84));
      ctx.fillStyle = i % 2 === 0 ? '#ffcf56' : '#ff5e36';
      ctx.beginPath();
      ctx.arc(mx, my, 1.5 + (i % 3) * 0.7, 0, Math.PI * 2);
      ctx.fill();
    } else if (backdrop === 'xishan') {
      // Xishan windblown desert sand & sunset embers (西山落沙)
      const mx = ((i * 71 + time * (28 + (i % 4) * 8)) % (w + 24)) - 12;
      const my = (i * 47 + time * (14 + (i % 3) * 5) + Math.sin(time * 2 + i) * 10) % (h * 0.88);
      ctx.fillStyle = i % 3 === 0 ? '#ff9c54' : '#f2c98a';
      ctx.beginPath();
      ctx.ellipse(mx, my, 2.4, 1.1, 0.25, 0, Math.PI * 2);
      ctx.fill();
    } else if (backdrop === 'kunlun') {
      // Kunlun golden dust & celestial frost motes (昆仑金尘)
      const mx = ((i * 71 + Math.sin(time * 1.2 + i) * 20) % (w + 20)) - 10;
      const my = (i * 49 + time * (16 + (i % 3) * 6)) % h;
      ctx.fillStyle = i % 3 === 0 ? '#ffe19c' : '#e4f6ff';
      ctx.beginPath();
      ctx.arc(mx, my, 1.5 + (i % 3) * 0.8, 0, Math.PI * 2);
      ctx.fill();
    } else if (backdrop === 'guixu') {
      // Guixu rising abyssal star-foam bubbles (归墟星沫)
      const mx = ((i * 63 + Math.cos(time * 1.5 + i) * 14) % (w + 20)) - 10;
      const my = h * 0.94 - ((i * 57 + time * (18 + (i % 3) * 5)) % (h * 0.78));
      ctx.strokeStyle = i % 3 === 0 ? '#d8b4ff' : '#7ceeff';
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      ctx.arc(mx, my, 2 + (i % 3) * 0.8, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      // Nanshan cyan mist & drifting petals (南山青岚)
      const mx = ((i * 73 + time * (14 + (i % 4) * 5)) % (w + 20)) - 10;
      const my = (i * 59 + time * (10 + (i % 3) * 4)) % (h * 0.85);
      ctx.fillStyle = i % 3 === 0 ? '#ffb7c5' : p.moteColor;
      ctx.save();
      ctx.translate(mx, my);
      ctx.rotate(time + i);
      ctx.beginPath();
      ctx.ellipse(0, 0, 2.6, 1.4, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }
  ctx.globalAlpha = 1;
}

function drawMedallionPath(ctx: CanvasRenderingContext2D, r: number, octagonal: boolean): void {
  ctx.beginPath();
  if (octagonal) {
    const k = r * 1.04;
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4 + Math.PI / 8;
      const px = Math.cos(a) * k;
      const py = Math.sin(a) * k;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
  } else {
    ctx.arc(0, 0, r, 0, Math.PI * 2);
  }
}

function drawScrollPortraitMedallion(
  ctx: CanvasRenderingContext2D,
  unit: RenderUnit,
  portraitImg: HTMLImageElement,
  r: number,
  time: number,
): void {
  const evo = unit.evolution;
  const skin = unit.skin ?? 'classic';
  const rarityCfg = RARITY_AURA[unit.rarity] ?? RARITY_AURA.R;
  const frameColor =
    skin === 'gilded' ? '#ffd466' : skin === 'ink' ? '#d9483b' : rarityCfg.color;
  const isOctagonal = evo >= 2 || unit.rarity === 'UR' || unit.rarity === 'SP';

  // Evolution 1+: twin luminous spirit-wing arcs behind medallion
  if (evo >= 1 && unit.alive) {
    const wingFlap = Math.sin(time * 3.4 + unit.slotIndex) * 0.08;
    ctx.save();
    ctx.strokeStyle = frameColor;
    ctx.globalAlpha = 0.55 + evo * 0.1;
    ctx.lineWidth = 1.6 + evo * 0.35;
    for (const dir of [-1, 1]) {
      ctx.save();
      ctx.scale(dir, 1);
      ctx.rotate(wingFlap);
      ctx.beginPath();
      ctx.arc(r * 0.52, -r * 0.08, r * (0.85 + evo * 0.08), -0.95, 0.75);
      ctx.stroke();
      if (evo >= 2) {
        ctx.beginPath();
        ctx.arc(r * 0.65, -r * 0.14, r * 0.68, -0.75, 0.55);
        ctx.stroke();
      }
      ctx.restore();
    }
    ctx.restore();
  }

  // Evolution 2+: upper crown star-sparks & floating beads
  if (evo >= 2 && unit.alive) {
    const sparkCount = evo >= 3 ? 5 : 3;
    ctx.save();
    for (let i = 0; i < sparkCount; i++) {
      const a = -Math.PI * 0.8 + ((i + 0.5) / sparkCount) * Math.PI * 0.6;
      const orbitR = r * 1.24 + Math.sin(time * 3 + i) * 2;
      const sx = Math.cos(a) * orbitR;
      const sy = Math.sin(a) * orbitR;
      ctx.fillStyle = i % 2 === 0 ? '#fff5cc' : frameColor;
      ctx.beginPath();
      ctx.arc(sx, sy, evo >= 3 ? 2.4 : 1.9, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  // Dark-jade medallion backdrop & clipped HD portrait
  ctx.save();
  drawMedallionPath(ctx, r, isOctagonal);
  ctx.save();
  ctx.clip();

  const jadeBg = ctx.createRadialGradient(0, -r * 0.15, r * 0.1, 0, 0, r * 1.1);
  jadeBg.addColorStop(0, '#2a221c');
  jadeBg.addColorStop(1, '#090b0b');
  ctx.fillStyle = jadeBg;
  ctx.fillRect(-r * 1.2, -r * 1.2, r * 2.4, r * 2.4);

  // Horizontal mirror for enemy side so units face each other across the arena
  ctx.save();
  if (unit.side === 'enemy') {
    ctx.scale(-1, 1);
  }
  const aspect = portraitImg.naturalWidth / Math.max(1, portraitImg.naturalHeight);
  const targetSize = r * 2.15;
  const drawW = aspect >= 1 ? targetSize * aspect : targetSize;
  const drawH = aspect >= 1 ? targetSize : targetSize / aspect;
  ctx.drawImage(portraitImg, -drawW * 0.5, -drawH * 0.52, drawW, drawH);
  ctx.restore();

  // Skin visual filter overlays
  if (skin === 'gilded') {
    const goldGrad = ctx.createLinearGradient(-r, -r, r, r);
    goldGrad.addColorStop(0, 'rgba(255, 224, 122, 0.28)');
    goldGrad.addColorStop(0.5, 'rgba(217, 138, 28, 0.14)');
    goldGrad.addColorStop(1, 'rgba(255, 240, 180, 0.24)');
    ctx.fillStyle = goldGrad;
    ctx.fillRect(-r * 1.2, -r * 1.2, r * 2.4, r * 2.4);
  } else if (skin === 'ink') {
    ctx.fillStyle = 'rgba(18, 22, 30, 0.4)';
    ctx.fillRect(-r * 1.2, -r * 1.2, r * 2.4, r * 2.4);
  }

  // Soft edge vignette so portrait melts seamlessly into the dark-jade frame
  const vig = ctx.createRadialGradient(0, 0, r * 0.56, 0, 0, r * 1.05);
  vig.addColorStop(0, 'rgba(0, 0, 0, 0)');
  vig.addColorStop(0.78, 'rgba(8, 6, 5, 0.34)');
  vig.addColorStop(1, 'rgba(6, 5, 4, 0.78)');
  ctx.fillStyle = vig;
  ctx.fillRect(-r * 1.2, -r * 1.2, r * 2.4, r * 2.4);
  ctx.restore();

  // Outer dark-jade + gilded frame rim
  ctx.strokeStyle = '#120d0a';
  ctx.lineWidth = 3.2;
  drawMedallionPath(ctx, r + 0.5, isOctagonal);
  ctx.stroke();

  ctx.strokeStyle = frameColor;
  ctx.lineWidth = evo >= 3 ? 2.4 : 1.8;
  drawMedallionPath(ctx, r, isOctagonal);
  ctx.stroke();

  if (evo >= 3 || unit.rarity === 'SP') {
    ctx.strokeStyle = 'rgba(255, 245, 204, 0.72)';
    ctx.lineWidth = 1;
    drawMedallionPath(ctx, r + 3.5, isOctagonal);
    ctx.stroke();
  }
  ctx.restore();
}

function drawBattleScrollUnit(
  ctx: CanvasRenderingContext2D,
  unit: RenderUnit,
  ux: number,
  uy: number,
  unitSize: number,
  time: number,
): void {
  const portraitImg = getCachedImage(getBeastArtUrl(unit.templateId));
  const rarityCfg = RARITY_AURA[unit.rarity] ?? RARITY_AURA.R;
  const facing = unit.side === 'ally' ? 1 : -1;
  const radius = unitSize * 0.43;

  // 1. Perspective ground shadow + rarity-tiered rotating ancient rune ring
  const groundY = uy + unitSize * 0.37;
  ctx.save();
  ctx.translate(ux, groundY);
  ctx.scale(1, 0.36);

  const shadowGrad = ctx.createRadialGradient(0, 0, 4, 0, 0, radius * 1.18);
  shadowGrad.addColorStop(0, unit.alive ? 'rgba(6, 4, 3, 0.64)' : 'rgba(6, 4, 3, 0.34)');
  shadowGrad.addColorStop(1, 'rgba(6, 4, 3, 0)');
  ctx.fillStyle = shadowGrad;
  ctx.beginPath();
  ctx.arc(0, 0, radius * 1.18, 0, Math.PI * 2);
  ctx.fill();

  if (unit.alive) {
    ctx.rotate(time * (unit.rarity === 'SP' ? 1.1 : 0.65) * facing);
    ctx.strokeStyle = rarityCfg.color;
    ctx.globalAlpha = 0.52;
    ctx.lineWidth = unit.rarity === 'SP' || unit.rarity === 'UR' ? 2.2 : 1.5;
    ctx.beginPath();
    ctx.arc(0, 0, radius * 1.06, 0, Math.PI * 2);
    ctx.stroke();

    if (rarityCfg.rings >= 2) {
      ctx.globalAlpha = 0.38;
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      ctx.arc(0, 0, radius * 0.84, 0, Math.PI * 2);
      ctx.stroke();
    }

    if (rarityCfg.ticks > 0) {
      ctx.globalAlpha = 0.72;
      for (let i = 0; i < rarityCfg.ticks; i++) {
        const a = (i * Math.PI * 2) / rarityCfg.ticks;
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * radius * 0.9, Math.sin(a) * radius * 0.9);
        ctx.lineTo(Math.cos(a) * radius * 1.14, Math.sin(a) * radius * 1.14);
        ctx.stroke();
      }
    }

    if (unit.rage >= unit.maxRage) {
      const pulse = 0.5 + 0.5 * Math.sin(time * 6.5);
      ctx.globalAlpha = 0.45 + pulse * 0.4;
      ctx.strokeStyle = '#ffe5a3';
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      ctx.arc(0, 0, radius * (1.24 + pulse * 0.1), 0, Math.PI * 2);
      ctx.stroke();
    }
  }
  ctx.restore();

  // Compute combat motion transforms (idle breathing, attack lunge tilt, ult scale-up, hit shake, KO fade)
  const bob = unit.alive ? Math.sin(time * 2.8 + unit.slotIndex * 1.3) * 2.2 : 6;
  const hitShakeX = unit.hitFlashTimer > 0 && unit.alive ? Math.sin(time * 68) * 2.6 : 0;
  let scale = unit.alive ? 1 + Math.sin(time * 2.8 + unit.slotIndex * 1.3) * 0.014 : 0.92;
  let tilt = 0;
  if (unit.alive && unit.animState === 'ult') {
    scale = 1.16;
    tilt = facing * 0.05;
  } else if (unit.alive && unit.animState === 'attack') {
    scale = 1.06;
    tilt = facing * 0.08;
  } else if (unit.alive && unit.animState === 'hit') {
    scale = 0.95;
    tilt = -facing * 0.08;
  }

  // 2. Attack lunge directional motion afterimages
  if (
    unit.alive &&
    (unit.animState === 'attack' || unit.animState === 'ult') &&
    (Math.abs(unit.offsetX) > 4 || Math.abs(unit.offsetY) > 4)
  ) {
    for (let g = 3; g >= 1; g--) {
      const frac = g * 0.26;
      const gx = unit.baseX + unit.offsetX * (1 - frac);
      const gy = unit.baseY + unit.offsetY * (1 - frac) + bob;
      ctx.save();
      ctx.globalAlpha = g === 3 ? 0.12 : g === 2 ? 0.22 : 0.34;
      if (portraitImg) {
        ctx.translate(gx, gy);
        ctx.scale(scale * (1 - g * 0.03), scale * (1 - g * 0.03));
        drawScrollPortraitMedallion(ctx, unit, portraitImg, radius, time);
      } else {
        drawBeast(ctx, unit.visual, {
          x: gx,
          y: gy,
          size: unitSize,
          time,
          evolution: unit.evolution,
          rarity: unit.rarity,
          facing,
          state: unit.animState,
          hpRatio: unit.hp / Math.max(1, unit.maxHp),
          templateId: unit.templateId,
          skin: unit.skin,
        });
      }
      ctx.restore();
    }
  }

  // 3. Ultimate golden sunburst rays behind active caster
  if (unit.alive && unit.animState === 'ult') {
    ctx.save();
    ctx.translate(ux + hitShakeX, uy + bob);
    ctx.rotate(time * 1.9);
    const rayGrad = ctx.createRadialGradient(0, 0, radius * 0.4, 0, 0, radius * 1.9);
    rayGrad.addColorStop(0, 'rgba(255, 240, 175, 0.55)');
    rayGrad.addColorStop(1, 'rgba(255, 195, 70, 0)');
    ctx.fillStyle = rayGrad;
    for (let i = 0; i < 8; i++) {
      ctx.rotate(Math.PI / 4);
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(-radius * 0.22, -radius * 1.85);
      ctx.lineTo(radius * 0.22, -radius * 1.85);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  }

  // 4. Main unit body (HD Scroll Medallion or drawBeast fallback)
  ctx.save();
  if (!unit.alive) {
    ctx.globalAlpha = 0.28;
  }
  if (portraitImg) {
    ctx.save();
    ctx.translate(ux + hitShakeX, uy + bob);
    ctx.rotate(tilt);
    ctx.scale(scale, scale);
    drawScrollPortraitMedallion(ctx, unit, portraitImg, radius, time);
    ctx.restore();
  } else {
    drawBeast(ctx, unit.visual, {
      x: ux + hitShakeX,
      y: uy + bob,
      size: unitSize * scale,
      time,
      evolution: unit.evolution,
      rarity: unit.rarity,
      facing,
      state: unit.alive ? unit.animState : 'ko',
      hpRatio: unit.hp / Math.max(1, unit.maxHp),
      templateId: unit.templateId,
      skin: unit.skin,
    });
  }

  // KO shattered dark-ink crack overlay
  if (!unit.alive) {
    ctx.translate(ux + hitShakeX, uy + bob);
    ctx.globalAlpha = 0.65;
    ctx.strokeStyle = '#0d0907';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(-radius * 0.4, -radius * 0.5);
    ctx.lineTo(0, 0);
    ctx.lineTo(radius * 0.45, radius * 0.4);
    ctx.moveTo(radius * 0.3, -radius * 0.35);
    ctx.lineTo(-radius * 0.35, radius * 0.3);
    ctx.stroke();
  }
  ctx.restore();

  // 5. Platinum-gold hit flash pulse overlay
  if (unit.hitFlashTimer > 0 && unit.alive) {
    const flashRatio = Math.min(1, unit.hitFlashTimer / 0.14);
    ctx.save();
    ctx.translate(ux + hitShakeX, uy + bob);
    ctx.globalAlpha = flashRatio * 0.72;
    const hitGrad = ctx.createRadialGradient(0, 0, 2, 0, 0, radius * 1.25);
    hitGrad.addColorStop(0, '#ffffff');
    hitGrad.addColorStop(0.45, 'rgba(255, 228, 165, 0.78)');
    hitGrad.addColorStop(1, 'rgba(255, 112, 56, 0)');
    ctx.fillStyle = hitGrad;
    ctx.beginPath();
    ctx.arc(0, 0, radius * 1.25, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }
}

function drawUnitHud(
  ctx: CanvasRenderingContext2D,
  unit: RenderUnit,
  x: number,
  y: number,
  unitSize: number,
): void {
  if (!unit.alive) return;
  const barW = Math.max(46, Math.min(72, unitSize * 0.94));
  const hpH = 5;
  const rageH = 2.8;
  const topY = y - unitSize * 0.56;
  const rarityCfg = RARITY_AURA[unit.rarity] ?? RARITY_AURA.R;

  ctx.save();
  // Crisp name label + rarity dot
  ctx.font = '600 9.5px "PingFang SC", "Microsoft YaHei", sans-serif';
  ctx.textAlign = 'center';
  const textW = ctx.measureText(unit.name).width;
  const dotX = x - textW * 0.5 - 6;
  const dotY = topY - 7;
  ctx.fillStyle = rarityCfg.color;
  ctx.beginPath();
  ctx.arc(dotX, dotY, 2.5, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#0d0907';
  ctx.lineWidth = 1;
  ctx.stroke();

  ctx.lineWidth = 2.8;
  ctx.strokeStyle = '#0b0806';
  ctx.strokeText(unit.name, x + 2, topY - 4);
  ctx.fillStyle = unit.side === 'ally' ? '#f8f0df' : '#ffd2c9';
  ctx.fillText(unit.name, x + 2, topY - 4);

  // HP & Rage bar background
  const left = x - barW / 2;
  ctx.fillStyle = 'rgba(9, 7, 6, 0.9)';
  ctx.fillRect(left - 1, topY - 1, barW + 2, hpH + rageH + 3);
  ctx.strokeStyle = 'rgba(230, 194, 120, 0.35)';
  ctx.lineWidth = 0.8;
  ctx.strokeRect(left - 1, topY - 1, barW + 2, hpH + rageH + 3);

  const hpRatio = Math.max(0, Math.min(1, unit.hp / Math.max(1, unit.maxHp)));
  ctx.fillStyle = unit.side === 'ally' ? '#3fc49f' : '#e0483e';
  ctx.fillRect(left, topY, barW * hpRatio, hpH);

  // Shield overlay bar
  if (unit.shield > 0) {
    const shieldRatio = Math.min(1, unit.shield / Math.max(1, unit.maxHp));
    ctx.fillStyle = 'rgba(148, 220, 255, 0.9)';
    ctx.fillRect(left, topY, barW * shieldRatio, 2.4);
  }

  // Rage bar
  const rageRatio = Math.max(0, Math.min(1, unit.rage / Math.max(1, unit.maxRage)));
  ctx.fillStyle = unit.rage >= unit.maxRage ? '#ffe58f' : '#e6b85c';
  ctx.fillRect(left, topY + hpH + 1, barW * rageRatio, rageH);

  // Active buff badges placed cleanly below the ground ring so they never crowd neighbors
  if (unit.buffs.length > 0) {
    const shown = unit.buffs.slice(0, 3);
    const totalBuffW = shown.length * 20 - 2;
    const startX = x - totalBuffW * 0.5;
    const by = y + unitSize * 0.4;
    ctx.font = '600 8px "PingFang SC", sans-serif';
    shown.forEach((buff, idx) => {
      const label = BUFF_LABELS[buff.kind] ?? '灵';
      const bx = startX + idx * 20;
      const isDebuff =
        buff.kind === 'burn' ||
        buff.kind === 'poison' ||
        buff.kind === 'stun' ||
        buff.kind === 'debuff_def';
      ctx.fillStyle = isDebuff ? 'rgba(168, 42, 42, 0.9)' : 'rgba(30, 102, 82, 0.9)';
      ctx.fillRect(bx, by, 18, 10);
      ctx.fillStyle = '#fff5e0';
      ctx.textAlign = 'center';
      ctx.fillText(label, bx + 9, by + 8);
    });
  }
  ctx.restore();
}

function applyBuffUpdate(unit: RenderUnit, kind: SkillEffectType, value: number, turns: number): void {
  const existing = unit.buffs.find((b) => b.kind === kind);
  if (existing) {
    existing.value = value;
    existing.turns = turns;
  } else {
    const next: BattleBuff = { kind, value, turns };
    unit.buffs.push(next);
  }
}

export const BattleCanvas: React.FC<BattleCanvasProps> = ({
  snapshot,
  title,
  onComplete,
  onClose,
  artifactName,
  relicCount,
  sectTechBonusCount,
  modeLabel,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const vfxRef = useRef<VfxSystem>(new VfxSystem());

  const hasActiveCombos = (snapshot.activeCombos?.length ?? 0) > 0;
  const [speed, setSpeed] = useState<1 | 2 | 3>(1);
  const [paused, setPaused] = useState(false);
  const [currentRound, setCurrentRound] = useState(1);
  const [actionLog, setActionLog] = useState('灵兽列阵完毕，大战将启！');
  const [comboGauge, setComboGauge] = useState(() => (hasActiveCombos ? 40 : 0));
  const [finished, setFinished] = useState(false);
  const [showHighlights, setShowHighlights] = useState(false);
  const [analyticsTab, setAnalyticsTab] = useState<'damage' | 'tank' | 'support'>('damage');

  const speedRef = useRef(speed);
  speedRef.current = speed;
  const pausedRef = useRef(paused);
  pausedRef.current = paused;
  const finishedRef = useRef(finished);
  finishedRef.current = finished;
  const completedSentRef = useRef(false);
  const ultFlashRef = useRef(0);
  const zoomPulseRef = useRef(0);
  const lastActionStyleRef = useRef<VfxStyle>('gold');

  const unitsRef = useRef<Map<string, RenderUnit>>(new Map());
  const eventIndexRef = useRef(0);
  const eventTimerRef = useRef(0.35);
  const canvasSizeRef = useRef({ width: 430, height: 560 });
  const comboGaugeRef = useRef(hasActiveCombos ? 40 : 0);
  const comboReadyPlayedRef = useRef(false);

  const allyUids = useMemo(
    () => new Set(snapshot.initialAllies.map((u) => u.uid)),
    [snapshot.initialAllies],
  );
  const isBossBattle = useMemo(
    () =>
      Boolean(
        (title && /凶兽|妖王|妖尊|首领|boss/i.test(title)) ||
          (modeLabel && /凶兽|妖王|妖尊|首领|boss/i.test(modeLabel)) ||
          snapshot.initialEnemies.some((e) => e.rarity === 'SP'),
      ),
    [modeLabel, snapshot.initialEnemies, title],
  );

  const analytics = useMemo(() => analyzeBattle(snapshot), [snapshot]);
  const battleHighlights = useMemo(
    () => generateBattleHighlights(snapshot),
    [snapshot],
  );

  const allyAnalyticsRows = useMemo(() => {
    const getTabValue = (u: (typeof analytics.allies)[number]) => {
      if (analyticsTab === 'tank') return u.damageTaken;
      if (analyticsTab === 'support') return u.healingDone + u.shieldGranted;
      return u.damageDealt;
    };
    const sorted = [...analytics.allies].sort((a, b) => {
      const diff = getTabValue(b) - getTabValue(a);
      return diff !== 0 ? diff : b.mvpScore - a.mvpScore;
    });
    const maxTabValue = Math.max(1, ...sorted.map(getTabValue));
    const survivingAllies = sorted.filter((u) => u.survived).length;
    const rows = sorted.map((u) => {
      const initial = snapshot.initialAllies.find((a) => a.uid === u.uid);
      const aiUrl = getBeastArtUrl(u.templateId);
      const tpl = BEAST_MAP[u.templateId];
      const avatarUrl =
        aiUrl ??
        (tpl && initial && typeof document !== 'undefined'
          ? renderBeastPortraitDataUrl(
              tpl,
              initial.evolution,
              64,
              initial.skin ?? 'classic',
            )
          : '');
      return {
        ...u,
        tabValue: getTabValue(u),
        avatarUrl,
      };
    });
    return {
      rows,
      maxTabValue,
      survivingAllies,
    };
  }, [analytics.allies, analyticsTab, snapshot.initialAllies]);

  const initUnits = useCallback(() => {
    preloadImage(getSceneArtUrl(snapshot.backdrop));
    const map = new Map<string, RenderUnit>();
    const { width, height } = canvasSizeRef.current;
    const allUnits = [...snapshot.initialAllies, ...snapshot.initialEnemies];
    for (const u of allUnits) {
      preloadImage(getBeastArtUrl(u.templateId));
      const coords = getSlotCoords(u.side, u.slotIndex, width, height);
      map.set(u.uid, {
        ...u,
        buffs: u.buffs.map((b) => ({ ...b })),
        baseX: coords.x,
        baseY: coords.y,
        offsetX: 0,
        offsetY: 0,
        targetOffsetX: 0,
        targetOffsetY: 0,
        animState: u.alive ? 'idle' : 'ko',
        animTimer: 0,
        hitFlashTimer: 0,
      });
    }
    unitsRef.current = map;
    eventIndexRef.current = 0;
    eventTimerRef.current = 0.35;
    vfxRef.current.clear();
    const initialGauge = hasActiveCombos ? 40 : 0;
    comboGaugeRef.current = initialGauge;
    comboReadyPlayedRef.current = false;
    setComboGauge(initialGauge);
  }, [hasActiveCombos, snapshot]);

  const advanceComboGauge = useCallback(
    (delta: number, fastForward: boolean) => {
      if (!hasActiveCombos) return;
      const prev = comboGaugeRef.current;
      const next = Math.min(100, prev + delta);
      comboGaugeRef.current = next;
      setComboGauge(next);
      if (
        !fastForward &&
        prev < 100 &&
        next >= 100 &&
        !comboReadyPlayedRef.current
      ) {
        comboReadyPlayedRef.current = true;
        try {
          guofengAudio.playComboChargeReady();
        } catch {
          // Safe no-op in headless/test environment
        }
      }
    },
    [hasActiveCombos],
  );

  const processEvent = useCallback(
    (ev: BattleEvent, fastForward: boolean): number => {
      const units = unitsRef.current;
      const vfx = vfxRef.current;

      if (!fastForward) {
        playAudioForBattleEvent(ev, {
          allyUids,
          isBoss: isBossBattle,
          speedMult: speedRef.current,
        });
      }

      switch (ev.type) {
        case 'round_start': {
          setCurrentRound(ev.round);
          if (!fastForward) {
            vfx.triggerRoundBanner(ev.round);
            setActionLog(`第 ${ev.round} 回合 · 灵气交锋`);
          }
          // Decrement buff durations visually at start of round
          for (const u of units.values()) {
            u.buffs = u.buffs
              .map((b) => ({ ...b, turns: b.turns - 1 }))
              .filter((b) => b.turns > 0);
          }
          return 0.25;
        }
        case 'action': {
          const actor = units.get(ev.actorUid);
          if (actor) {
            actor.rage = ev.isUltimate ? 0 : Math.min(actor.maxRage, actor.rage + 35);
            if (actor.side === 'ally') {
              advanceComboGauge(20, fastForward);
            }
            if (!fastForward) {
              const firstTarget = ev.targetUids.length > 0 ? units.get(ev.targetUids[0]) : undefined;
              const dir = actor.side === 'ally' ? 1 : -1;
              actor.targetOffsetX = firstTarget
                ? (firstTarget.baseX - actor.baseX) * 0.34
                : dir * 36;
              actor.targetOffsetY = firstTarget
                ? (firstTarget.baseY - actor.baseY) * 0.28
                : 0;
              actor.animState = ev.isUltimate ? 'ult' : 'attack';
              actor.animTimer = ev.isUltimate ? 0.55 : 0.35;
              lastActionStyleRef.current = ev.vfxStyle;

              if (ev.isUltimate) {
                ultFlashRef.current = 0.28;
                vfx.triggerHitStop(55);
                vfx.triggerUltBanner(actor.name, ev.skillName, ev.vfxStyle, actor.visual, {
                  isCombo: false,
                  portraitImg: getCachedImage(getBeastArtUrl(actor.templateId)),
                });
              }

              const isMeleeAttack =
                actor.role === 'tank' ||
                actor.role === 'warrior' ||
                actor.role === 'assassin' ||
                ev.vfxStyle === 'wind' ||
                ev.vfxStyle === 'ink';

              for (const tUid of ev.targetUids) {
                const tgt = units.get(tUid);
                if (tgt) {
                  if (isMeleeAttack) {
                    const slashAngle = Math.atan2(tgt.baseY - actor.baseY, tgt.baseX - actor.baseX);
                    vfx.spawnSlashArc(tgt.baseX, tgt.baseY, slashAngle, ev.vfxStyle, ev.isUltimate);
                  } else {
                    vfx.spawnProjectile(
                      actor.baseX,
                      actor.baseY - 12,
                      tgt.baseX,
                      tgt.baseY - 6,
                      ev.vfxStyle,
                      ev.isUltimate,
                    );
                  }
                  vfx.spawnSkillVfx(
                    ev.vfxStyle,
                    actor.baseX,
                    actor.baseY,
                    tgt.baseX,
                    tgt.baseY,
                    ev.isUltimate,
                  );
                }
              }
              setActionLog(
                `${actor.name} 施展${ev.isUltimate ? '奥义' : ''}「${ev.skillName}」`,
              );
            }
          }
          return ev.isUltimate ? 0.55 : 0.32;
        }
        case 'damage': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.hp = ev.targetHpAfter;
            target.shield = ev.targetShieldAfter;
            if (target.side === 'ally') {
              advanceComboGauge(10, fastForward);
            }
            if (!fastForward) {
              target.animState = 'hit';
              target.animTimer = 0.26;
              target.hitFlashTimer = ev.isCrit ? 0.16 : 0.11;
              target.offsetX += target.side === 'ally' ? -10 : 10;
              vfx.spawnHitFlash(target.baseX, target.baseY - 6, lastActionStyleRef.current, ev.isCrit);
              const prefix = ev.isCrit ? '暴击 ' : ev.isAdvantage ? '克制 ' : '';
              const kind = ev.isCrit ? 'crit' : ev.isAdvantage ? 'advantage' : 'damage';
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 24,
                `${prefix}-${ev.amount.toLocaleString('zh-CN')}`,
                kind,
              );
              if (ev.isCrit) {
                vfx.triggerShake(6.5, 200);
                vfx.triggerHitStop(45);
              }
            }
          }
          return 0.14;
        }
        case 'heal': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.hp = ev.targetHpAfter;
            if (!fastForward) {
              vfx.spawnHealMotes(target.baseX, target.baseY, 10);
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 26,
                `+${ev.amount.toLocaleString('zh-CN')}`,
                'heal',
              );
            }
          }
          return 0.14;
        }
        case 'shield': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.shield = ev.targetShieldAfter;
            if (!fastForward) {
              vfx.spawnShieldBarrier(target.baseX, target.baseY, 32);
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 26,
                `护盾 +${ev.amount.toLocaleString('zh-CN')}`,
                'shield',
              );
            }
          }
          return 0.12;
        }
        case 'status': {
          const target = units.get(ev.targetUid);
          if (target) {
            applyBuffUpdate(target, ev.kind, ev.value, ev.turns);
            if (!fastForward) {
              const label = BUFF_LABELS[ev.kind] ?? ev.kind;
              vfx.spawnFloatingText(target.baseX, target.baseY - 34, label, 'status');
            }
          }
          return 0.1;
        }
        case 'dot_tick': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.hp = ev.targetHpAfter;
            if (!fastForward) {
              vfx.spawnBurst(
                target.baseX,
                target.baseY,
                ev.kind === 'burn' ? 'fire' : 'void',
                8,
              );
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 22,
                `${ev.kind === 'burn' ? '灼烧' : '毒伤'} -${ev.amount}`,
                'dot',
              );
            }
          }
          return 0.14;
        }
        case 'unit_ko': {
          const target = units.get(ev.unitUid);
          if (target) {
            target.alive = false;
            target.hp = 0;
            target.animState = 'ko';
            if (!fastForward) {
              vfx.spawnKoScatter(target.baseX, target.baseY);
              setActionLog(`${target.name} 力竭退场！`);
            }
          }
          return 0.25;
        }
        case 'combo_ult': {
          comboGaugeRef.current = 0;
          comboReadyPlayedRef.current = false;
          setComboGauge(0);
          if (!fastForward) {
            const { width, height } = canvasSizeRef.current;
            const cx = width * 0.5;
            const cy = height * 0.55;
            for (const cUid of ev.casterUids) {
              const caster = units.get(cUid);
              if (caster) {
                caster.animState = 'ult';
                caster.animTimer = 0.72;
                caster.targetOffsetX = (cx - caster.baseX) * 0.25;
                caster.targetOffsetY = (cy - caster.baseY) * 0.22;
              }
            }
            const firstCaster = ev.casterUids[0] ? units.get(ev.casterUids[0]) : undefined;
            const secondCaster = ev.casterUids[1] ? units.get(ev.casterUids[1]) : undefined;
            const portraitImg = firstCaster
              ? getCachedImage(getBeastArtUrl(firstCaster.templateId))
              : null;
            const partnerImg = secondCaster
              ? getCachedImage(getBeastArtUrl(secondCaster.templateId))
              : null;

            ultFlashRef.current = 0.42;
            zoomPulseRef.current = 0.28;
            lastActionStyleRef.current = ev.vfxStyle;
            vfx.triggerHitStop(70);
            vfx.triggerUltBanner(
              firstCaster?.name ?? ev.casterNames[0] ?? '神兽',
              ev.comboName,
              ev.vfxStyle,
              firstCaster?.visual ?? {
                primaryColor: '#e6c278',
                secondaryColor: '#f2a93b',
                accentColor: '#fff5cc',
                auraColor: '#ffd466',
                motif: 'dragon',
              },
              {
                isCombo: true,
                portraitImg,
                partnerName: secondCaster?.name ?? ev.casterNames[1],
                partnerImg,
              },
            );
            vfx.spawnComboShockwave(cx, cy, ev.vfxStyle);
            for (const tUid of ev.targetUids) {
              const tgt = units.get(tUid);
              if (tgt) {
                vfx.spawnProjectile(cx, cy, tgt.baseX, tgt.baseY - 6, ev.vfxStyle, true);
                vfx.spawnSkillVfx(ev.vfxStyle, cx, cy, tgt.baseX, tgt.baseY, true);
              }
            }
            setActionLog(
              `上古合击「${ev.comboName}」(${ev.casterNames.join('·')}) 破空降临！`,
            );
          }
          return 0.85;
        }
        case 'battle_end': {
          setFinished(true);
          finishedRef.current = true;
          const { width, height } = canvasSizeRef.current;
          vfx.spawnCelebrationPetals(width, height, ev.winner === 'ally');
          setActionLog(ev.winner === 'ally' ? '大胜而归，凯旋山海！' : '惜败退场，重整旗鼓！');
          return 0.4;
        }
      }
    },
    [advanceComboGauge, allyUids, isBossBattle],
  );

  const handleSkip = useCallback(() => {
    if (finishedRef.current) return;
    vfxRef.current.clear();
    while (eventIndexRef.current < snapshot.events.length) {
      const ev = snapshot.events[eventIndexRef.current++];
      processEvent(ev, true);
    }
    if (!finishedRef.current) {
      setFinished(true);
      finishedRef.current = true;
      const { width, height } = canvasSizeRef.current;
      vfxRef.current.spawnCelebrationPetals(width, height, snapshot.winner === 'ally');
    }
    try {
      guofengAudio.setBattleTension(0);
      if (snapshot.winner === 'ally') guofengAudio.playVictory();
      else guofengAudio.playDefeat();
    } catch {
      // Safe no-op
    }
  }, [processEvent, snapshot.events, snapshot.winner]);

  const handleReplay = useCallback(() => {
    try {
      guofengAudio.setBattleTension(0);
    } catch {
      // Safe no-op
    }
    setFinished(false);
    finishedRef.current = false;
    setShowHighlights(false);
    setAnalyticsTab('damage');
    setPaused(false);
    pausedRef.current = false;
    setCurrentRound(1);
    setActionLog('灵兽列阵完毕，大战将启！');
    initUnits();
  }, [initUnits]);

  const handleFinishConfirm = useCallback(() => {
    try {
      guofengAudio.setBattleTension(0);
    } catch {
      // Safe no-op
    }
    if (!completedSentRef.current) {
      completedSentRef.current = true;
      onComplete(snapshot);
    }
    onClose();
  }, [onClose, onComplete, snapshot]);

  useEffect(() => {
    return () => {
      try {
        guofengAudio.setBattleTension(0);
      } catch {
        // Safe no-op
      }
    };
  }, []);

  useEffect(() => {
    initUnits();
  }, [initUnits]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const width = Math.max(300, Math.round(rect.width || 430));
      const height = Math.max(360, Math.round(rect.height || 560));
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvasSizeRef.current = { width, height };

      for (const u of unitsRef.current.values()) {
        const coords = getSlotCoords(u.side, u.slotIndex, width, height);
        u.baseX = coords.x;
        u.baseY = coords.y;
      }
    };

    resize();
    window.addEventListener('resize', resize);

    let rafId = 0;
    let lastTs = performance.now();
    let elapsedTime = 0;

    const tick = (now: number) => {
      const rawDt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;

      const vfx = vfxRef.current;
      const timeScale = pausedRef.current ? 0 : vfx.getTimeScale();
      const dt = pausedRef.current ? 0 : rawDt * speedRef.current * timeScale;
      elapsedTime += pausedRef.current ? rawDt * 0.25 : rawDt * (timeScale === 0 ? 0.15 : 1);

      // Advance battle events
      if (!pausedRef.current && !finishedRef.current) {
        eventTimerRef.current -= dt;
        while (eventTimerRef.current <= 0 && !finishedRef.current) {
          if (eventIndexRef.current >= snapshot.events.length) {
            setFinished(true);
            finishedRef.current = true;
            const { width, height } = canvasSizeRef.current;
            vfx.spawnCelebrationPetals(width, height, snapshot.winner === 'ally');
            break;
          }
          const nextEv = snapshot.events[eventIndexRef.current++];
          const delay = processEvent(nextEv, false);
          eventTimerRef.current += delay;
        }
      }

      // Update unit lunge, hit-flash & state timers
      for (const u of unitsRef.current.values()) {
        if (u.hitFlashTimer > 0 && !pausedRef.current) {
          u.hitFlashTimer = Math.max(0, u.hitFlashTimer - rawDt * speedRef.current);
        }
        if (u.animTimer > 0 && !pausedRef.current) {
          u.animTimer -= dt;
          if (u.animTimer <= 0) {
            u.targetOffsetX = 0;
            u.targetOffsetY = 0;
            u.animState = u.alive ? 'idle' : 'ko';
          }
        }
        const lerpRate = Math.min(1, rawDt * 12 * speedRef.current * (timeScale === 0 ? 0.2 : 1));
        u.offsetX += (u.targetOffsetX - u.offsetX) * lerpRate;
        u.offsetY += (u.targetOffsetY - u.offsetY) * lerpRate;
      }

      if (!pausedRef.current) {
        vfx.update(dt);
      }

      // Render frame
      const ctx = canvas.getContext('2d');
      if (ctx) {
        const { width, height } = canvasSizeRef.current;
        const dpr = canvas.width / Math.max(1, width);
        ctx.save();
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';
        ctx.scale(dpr, dpr);

        const shake = vfxRef.current.getShakeOffset();
        if (zoomPulseRef.current > 0) {
          zoomPulseRef.current = Math.max(0, zoomPulseRef.current - rawDt);
          const zoomAmt = 1 + (zoomPulseRef.current / 0.28) * 0.045;
          ctx.translate(width * 0.5, height * 0.5);
          ctx.scale(zoomAmt, zoomAmt);
          ctx.translate(-width * 0.5, -height * 0.5);
        }
        ctx.translate(shake.x, shake.y);

        drawBackdrop(ctx, snapshot.backdrop, width, height, elapsedTime);

        const unitSize = Math.min(width * 0.18, height * 0.156);
        const sortedUnits = Array.from(unitsRef.current.values()).sort(
          (a, b) => a.baseY - b.baseY,
        );

        for (const u of sortedUnits) {
          const ux = u.baseX + u.offsetX;
          const uy = u.baseY + u.offsetY;
          drawBattleScrollUnit(ctx, u, ux, uy, unitSize, elapsedTime);
          drawUnitHud(ctx, u, ux, uy, unitSize);
        }

        vfxRef.current.render(ctx, width, height);

        if (ultFlashRef.current > 0) {
          ultFlashRef.current = Math.max(0, ultFlashRef.current - rawDt);
          const flashAlpha = (ultFlashRef.current / 0.28) * 0.26;
          const flashGrad = ctx.createRadialGradient(
            width * 0.5,
            height * 0.45,
            width * 0.1,
            width * 0.5,
            height * 0.5,
            width * 0.85,
          );
          flashGrad.addColorStop(0, `rgba(255, 242, 188, ${flashAlpha})`);
          flashGrad.addColorStop(1, `rgba(242, 169, 59, ${flashAlpha * 0.45})`);
          ctx.fillStyle = flashGrad;
          ctx.fillRect(0, 0, width, height);
        }

        ctx.restore();
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
    };
  }, [processEvent, snapshot]);

  const isVictory = snapshot.winner === 'ally';

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        background: '#090706',
        overflow: 'hidden',
      }}
    >
      {/* Top Battle HUD */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '8px',
          padding: '10px 12px',
          background: 'linear-gradient(180deg, rgba(18,14,11,0.96), rgba(12,9,7,0.88))',
          borderBottom: '1px solid rgba(230, 194, 120, 0.35)',
          zIndex: 5,
        }}
      >
        <div style={{ minWidth: 0 }}>
          <div
            style={{
              fontFamily: 'var(--font-serif)',
              fontSize: '14px',
              fontWeight: 700,
              color: '#ffe19c',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {title}
          </div>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '6px',
              fontSize: '11px',
              color: '#c9bba2',
              marginTop: '3px',
            }}
          >
            <span>
              第 {currentRound} / {snapshot.totalRounds} 回合
            </span>
            {artifactName && (
              <span
                data-testid="battle-hud-artifact"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(230, 194, 120, 0.16)',
                  border: '1px solid rgba(230, 194, 120, 0.48)',
                  color: '#ffe19c',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                法宝 · {artifactName}
              </span>
            )}
            {typeof relicCount === 'number' && relicCount > 0 && (
              <span
                data-testid="battle-hud-relics"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(63, 184, 154, 0.16)',
                  border: '1px solid rgba(63, 184, 154, 0.48)',
                  color: '#6ce3c4',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                秘境遗物 ×{relicCount}
              </span>
            )}
            {modeLabel && (
              <span
                data-testid="battle-hud-mode"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(201, 64, 56, 0.2)',
                  border: '1px solid rgba(239, 92, 82, 0.5)',
                  color: '#ffb4aa',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                {modeLabel}
              </span>
            )}
            {typeof sectTechBonusCount === 'number' && sectTechBonusCount > 0 && (
              <span
                data-testid="battle-hud-sect"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(158, 108, 230, 0.18)',
                  border: '1px solid rgba(185, 117, 245, 0.48)',
                  color: '#e0c0ff',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                仙盟加持 +{sectTechBonusCount}
              </span>
            )}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
          <button
            type="button"
            data-testid="btn-battle-speed"
            onClick={() => setSpeed((s) => (s === 1 ? 2 : s === 2 ? 3 : 1))}
            style={{
              padding: '5px 9px',
              borderRadius: '6px',
              border: '1px solid rgba(230, 194, 120, 0.45)',
              background: 'rgba(38, 29, 22, 0.92)',
              color: '#ffe19c',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '3px',
              fontSize: '12px',
              fontWeight: 700,
            }}
          >
            <BattleSpeedIcon size={13} color="#ffe19c" />
            <span>{speed}x</span>
          </button>

          <button
            type="button"
            data-testid="btn-battle-pause"
            onClick={() => setPaused((p) => !p)}
            aria-label={paused ? '继续' : '暂停'}
            style={{
              padding: '5px 8px',
              borderRadius: '6px',
              border: '1px solid rgba(230, 194, 120, 0.45)',
              background: 'rgba(38, 29, 22, 0.92)',
              color: '#f6eedc',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '3px',
              fontSize: '12px',
            }}
          >
            {paused ? <BattlePlayIcon size={13} /> : <BattlePauseIcon size={13} />}
          </button>

          <button
            type="button"
            data-testid="btn-battle-skip"
            onClick={handleSkip}
            style={{
              padding: '5px 9px',
              borderRadius: '6px',
              border: '1px solid rgba(239, 92, 82, 0.55)',
              background: 'rgba(130, 34, 28, 0.72)',
              color: '#fff2e6',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '4px',
              fontSize: '12px',
              fontWeight: 600,
            }}
          >
            <BattleSkipIcon size={13} color="#fff2e6" />
            <span>跳过</span>
          </button>
        </div>
      </div>

      {/* 60fps Canvas Arena */}
      <div style={{ position: 'relative', flex: 1, minHeight: 0 }}>
        <canvas
          ref={canvasRef}
          data-testid="battle-canvas"
          style={{
            display: 'block',
            width: '100%',
            height: '100%',
          }}
        />

        {/* Bottom Live Combat Ticker & Combo Gauge */}
        <div
          style={{
            position: 'absolute',
            left: '12px',
            right: '12px',
            bottom: '12px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            pointerEvents: 'none',
          }}
        >
          {hasActiveCombos && (
            <div
              data-testid="battle-combo-gauge"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                padding: '4px 10px',
                borderRadius: '999px',
                background: 'rgba(18, 13, 10, 0.88)',
                border: '1px solid rgba(230, 194, 120, 0.35)',
              }}
            >
              <span
                style={{
                  fontSize: '10px',
                  fontWeight: 700,
                  color: '#ffe19c',
                  whiteSpace: 'nowrap',
                }}
              >
                合击灵力
              </span>
              <div
                style={{
                  flex: 1,
                  height: '6px',
                  borderRadius: '999px',
                  background: 'rgba(255, 255, 255, 0.1)',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    width: `${comboGauge}%`,
                    height: '100%',
                    borderRadius: '999px',
                    background: 'linear-gradient(90deg, #c9882c, #ffe19c)',
                    transition: 'width 0.2s ease',
                  }}
                />
              </div>
              <span
                style={{
                  fontSize: '10px',
                  fontWeight: 700,
                  color: '#f6eedc',
                  minWidth: '30px',
                  textAlign: 'right',
                }}
              >
                {comboGauge}%
              </span>
            </div>
          )}

          <div
            style={{
              padding: '7px 12px',
              borderRadius: '999px',
              background: 'rgba(14, 11, 9, 0.84)',
              border: '1px solid rgba(230, 194, 120, 0.28)',
              color: '#f6eedc',
              fontSize: '12px',
              textAlign: 'center',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {actionLog}
          </div>
        </div>
      </div>

      {/* Ornate Victory / Defeat Result Modal */}
      {finished && (
        <div
          data-testid="battle-result-modal"
          style={{
            position: 'absolute',
            inset: 0,
            zIndex: 20,
            background: 'rgba(7, 5, 4, 0.82)',
            backdropFilter: 'blur(6px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '16px',
          }}
        >
          <div
            style={{
              width: '100%',
              maxWidth: '370px',
              maxHeight: '90%',
              overflowY: 'auto',
              borderRadius: '14px',
              background:
                'linear-gradient(165deg, rgba(36, 27, 21, 0.98), rgba(16, 12, 10, 0.99))',
              border: `1.5px solid ${isVictory ? '#e6c278' : '#c94038'}`,
              boxShadow: isVictory
                ? '0 0 32px rgba(230, 194, 120, 0.28)'
                : '0 0 28px rgba(201, 64, 56, 0.25)',
              padding: '18px 16px',
              display: 'flex',
              flexDirection: 'column',
              gap: '12px',
            }}
          >
            <div style={{ textAlign: 'center' }}>
              <div
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  width: '54px',
                  height: '54px',
                  borderRadius: '999px',
                  background: isVictory
                    ? 'radial-gradient(circle, rgba(255, 224, 140, 0.42), rgba(230, 194, 120, 0.08))'
                    : 'radial-gradient(circle, rgba(235, 86, 72, 0.38), rgba(201, 64, 56, 0.08))',
                  border: `1.5px solid ${isVictory ? '#ffe19c' : '#e0564a'}`,
                  boxShadow: isVictory
                    ? '0 0 22px rgba(242, 184, 75, 0.45), inset 0 0 10px rgba(255, 232, 168, 0.3)'
                    : '0 0 22px rgba(201, 64, 56, 0.45), inset 0 0 10px rgba(239, 92, 82, 0.25)',
                  color: isVictory ? '#ffe19c' : '#ef5c52',
                  marginBottom: '6px',
                }}
              >
                {isVictory ? <TrophyCupIcon size={26} /> : <ArenaIcon size={26} />}
              </div>
              <h2
                style={{
                  fontFamily: 'var(--font-serif)',
                  fontSize: '22px',
                  color: isVictory ? '#ffe19c' : '#ef5c52',
                  letterSpacing: '0.12em',
                }}
              >
                {isVictory ? '大胜而归' : '惜败退场'}
              </h2>
              <div style={{ fontSize: '12px', color: '#c9bba2', marginTop: '4px' }}>
                {title}
              </div>
            </div>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
                gap: '8px',
              }}
            >
              <div
                style={{
                  background: 'rgba(20, 16, 13, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.22)',
                  borderRadius: '8px',
                  padding: '8px 6px',
                  textAlign: 'center',
                }}
              >
                <div style={{ fontSize: '10px', color: '#8a7c66' }}>激战回合</div>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#f6eedc' }}>
                  {snapshot.totalRounds}
                </div>
              </div>
              <div
                style={{
                  background: 'rgba(20, 16, 13, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.22)',
                  borderRadius: '8px',
                  padding: '8px 6px',
                  textAlign: 'center',
                }}
              >
                <div style={{ fontSize: '10px', color: '#8a7c66' }}>我方总伤</div>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#ffe19c' }}>
                  {snapshot.totalDamageDealt.toLocaleString('zh-CN')}
                </div>
              </div>
              <div
                style={{
                  background: 'rgba(20, 16, 13, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.22)',
                  borderRadius: '8px',
                  padding: '8px 6px',
                  textAlign: 'center',
                }}
              >
                <div style={{ fontSize: '10px', color: '#8a7c66' }}>存活异兽</div>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#6ce3c4' }}>
                  {allyAnalyticsRows.survivingAllies}/{snapshot.initialAllies.length}
                </div>
              </div>
            </div>

            {/* Unit Combat Contribution Breakdown with 3-Tab Analytics & Turning Point */}
            <div
              data-testid="battle-analytics-panel"
              style={{
                background: 'rgba(14, 11, 9, 0.78)',
                border: '1px solid rgba(230, 194, 120, 0.2)',
                borderRadius: '10px',
                padding: '10px',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px',
                minWidth: 0,
              }}
            >
              <div
                style={{
                  fontSize: '11px',
                  color: '#ffe19c',
                  fontWeight: 700,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: '6px',
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
                  <SparkSealIcon size={13} color="#e6c278" />
                  <span>战报多维统计</span>
                </span>
                <span
                  style={{
                    fontSize: '10px',
                    padding: '1px 6px',
                    borderRadius: '999px',
                    background: 'rgba(230, 194, 120, 0.14)',
                    border: '1px solid rgba(230, 194, 120, 0.3)',
                    color: '#e6c278',
                    fontWeight: 600,
                  }}
                >
                  转折第 {analytics.turningPointRound} 回合
                </span>
              </div>

              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: '6px',
                  fontSize: '10px',
                  color: '#c9bba2',
                }}
              >
                <span>暴击 {analytics.totalCrits}</span>
                <span>· 奥义 {analytics.totalUlts}</span>
                <span>· 合击 {analytics.comboTriggers}</span>
                {analytics.totalHealing > 0 && (
                  <span style={{ color: '#6ce3c4' }}>
                    · 总疗 {analytics.totalHealing.toLocaleString('zh-CN')}
                  </span>
                )}
                {analytics.totalShields > 0 && (
                  <span style={{ color: '#8ad4ff' }}>
                    · 总盾 {analytics.totalShields.toLocaleString('zh-CN')}
                  </span>
                )}
              </div>

              <div
                className="analytics-tab-row"
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
                  gap: '4px',
                  padding: '3px',
                  borderRadius: '8px',
                  background: 'rgba(9, 7, 6, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.18)',
                }}
              >
                {(
                  [
                    { id: 'damage', label: '输出' },
                    { id: 'tank', label: '承伤' },
                    { id: 'support', label: '疗盾' },
                  ] as const
                ).map((tab) => {
                  const active = analyticsTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      data-testid={`btn-analytics-${tab.id}`}
                      onClick={() => {
                        try {
                          guofengAudio.playClick();
                        } catch {
                          // Safe no-op
                        }
                        setAnalyticsTab(tab.id);
                      }}
                      style={{
                        padding: '4px 6px',
                        borderRadius: '6px',
                        fontSize: '11px',
                        fontWeight: active ? 700 : 600,
                        color: active ? '#181109' : '#c9bba2',
                        background: active
                          ? 'linear-gradient(90deg, #c9882c, #ffe19c)'
                          : 'transparent',
                        transition: 'all 0.15s ease',
                      }}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              {allyAnalyticsRows.rows.slice(0, 5).map((row) => {
                const isMvp = row.uid === analytics.mvpAllyUid && row.mvpScore > 0;
                const pct =
                  row.tabValue > 0
                    ? Math.max(6, Math.round((row.tabValue / allyAnalyticsRows.maxTabValue) * 100))
                    : 0;

                const metricLabel =
                  analyticsTab === 'tank'
                    ? `承伤 ${row.damageTaken.toLocaleString('zh-CN')}`
                    : analyticsTab === 'support'
                      ? `疗 ${row.healingDone.toLocaleString('zh-CN')} · 盾 ${row.shieldGranted.toLocaleString('zh-CN')}`
                      : `伤 ${row.damageDealt.toLocaleString('zh-CN')}`;

                const barBackground =
                  analyticsTab === 'tank'
                    ? 'linear-gradient(90deg, #b8443a, #ff9966)'
                    : analyticsTab === 'support'
                      ? 'linear-gradient(90deg, #3fb89a, #8ad4ff)'
                      : isMvp
                        ? 'linear-gradient(90deg, #e6c278, #ffcf56)'
                        : 'linear-gradient(90deg, #c9882c, #e6c278)';

                return (
                  <div
                    key={row.uid}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '8px',
                      minWidth: 0,
                    }}
                  >
                    {row.avatarUrl && (
                      <img
                        src={row.avatarUrl}
                        alt={row.name}
                        style={{
                          width: '28px',
                          height: '28px',
                          borderRadius: '999px',
                          objectFit: 'cover',
                          flexShrink: 0,
                          border: isMvp
                            ? '1.5px solid #ffd466'
                            : '1px solid rgba(230, 194, 120, 0.4)',
                          boxShadow: isMvp ? '0 0 8px rgba(242, 184, 75, 0.45)' : undefined,
                          background: '#120d0a',
                        }}
                      />
                    )}
                    <div
                      style={{
                        flex: 1,
                        minWidth: 0,
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '3px',
                      }}
                    >
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: '6px',
                          fontSize: '12px',
                          color: '#f6eedc',
                        }}
                      >
                        <span
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '5px',
                            fontWeight: 600,
                            minWidth: 0,
                          }}
                        >
                          {isMvp && (
                            <span
                              style={{
                                padding: '1px 5px',
                                borderRadius: '4px',
                                background: 'linear-gradient(90deg, #e6c278, #f2a93b)',
                                color: '#1b1208',
                                fontSize: '9px',
                                fontWeight: 800,
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '2px',
                                flexShrink: 0,
                              }}
                            >
                              <CrownSealIcon size={10} color="#1b1208" />
                              <span>MVP</span>
                            </span>
                          )}
                          <span
                            style={{
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                              whiteSpace: 'nowrap',
                            }}
                          >
                            {row.name}
                          </span>
                        </span>
                        <span
                          style={{
                            color: '#c9bba2',
                            fontSize: '10px',
                            flexShrink: 0,
                            whiteSpace: 'nowrap',
                          }}
                        >
                          {metricLabel}
                        </span>
                      </div>
                      <div
                        style={{
                          height: '6px',
                          borderRadius: '999px',
                          background: 'rgba(255, 255, 255, 0.08)',
                          overflow: 'hidden',
                        }}
                      >
                        {pct > 0 && (
                          <div
                            style={{
                              width: `${pct}%`,
                              height: '100%',
                              borderRadius: '999px',
                              background: barBackground,
                            }}
                          />
                        )}
                      </div>
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          fontSize: '9.5px',
                          color: '#8a7c66',
                        }}
                      >
                        <span>
                          暴击 {row.critsLanded} · 奥义 {row.ultCasts} · 击杀 {row.kills}
                        </span>
                        <span>{row.survived ? `余血 ${row.hpRemainingPct}%` : '已阵亡'}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Collapsible 战况简报 (generateBattleHighlights) */}
            {battleHighlights.length > 0 && (
              <div
                style={{
                  background: 'rgba(14, 11, 9, 0.65)',
                  border: '1px solid rgba(230, 194, 120, 0.16)',
                  borderRadius: '8px',
                  padding: '7px 10px',
                }}
              >
                <button
                  type="button"
                  data-testid="btn-battle-highlights"
                  onClick={() => setShowHighlights((prev) => !prev)}
                  style={{
                    width: '100%',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    fontSize: '11px',
                    fontWeight: 700,
                    color: '#e6c278',
                  }}
                >
                  <span>战况简报 ({battleHighlights.length})</span>
                  <span>{showHighlights ? '收起 ▲' : '展开 ▼'}</span>
                </button>
                {showHighlights && (
                  <div
                    style={{
                      marginTop: '6px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '4px',
                      maxHeight: '110px',
                      overflowY: 'auto',
                      fontSize: '11px',
                      color: '#c9bba2',
                    }}
                  >
                    {battleHighlights.map((line, idx) => (
                      <div key={idx}>• {line}</div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div style={{ display: 'flex', gap: '8px', minWidth: 0 }}>
              <button
                type="button"
                data-testid="btn-battle-replay"
                onClick={handleReplay}
                style={{
                  padding: '11px 12px',
                  borderRadius: '10px',
                  border: '1px solid rgba(230, 194, 120, 0.45)',
                  background: 'rgba(38, 29, 22, 0.92)',
                  color: '#ffe19c',
                  fontFamily: 'var(--font-serif)',
                  fontSize: '13px',
                  fontWeight: 700,
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '4px',
                  flexShrink: 0,
                }}
              >
                <BattlePlayIcon size={13} />
                <span>重播本战</span>
              </button>

              <button
                type="button"
                data-testid="btn-battle-continue"
                onClick={handleFinishConfirm}
                style={{
                  flex: 1,
                  minWidth: 0,
                  padding: '11px 14px',
                  borderRadius: '10px',
                  background: isVictory
                    ? 'linear-gradient(90deg, #b8883b, #e6c278, #b8883b)'
                    : 'linear-gradient(90deg, #8f2d27, #c94038)',
                  color: isVictory ? '#181109' : '#fff6eb',
                  fontFamily: 'var(--font-serif)',
                  fontSize: '15px',
                  fontWeight: 700,
                  letterSpacing: '0.1em',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '6px',
                }}
              >
                <ShieldAuraIcon size={15} />
                <span>{isVictory ? '凯旋领赏' : '重整旗鼓'}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
